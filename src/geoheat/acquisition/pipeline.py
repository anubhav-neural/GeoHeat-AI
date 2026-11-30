"""Run the Phase 2 Landsat audit and optionally submit annual GeoTIFF exports."""

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any

from geoheat.acquisition.boundaries import (
    PACKAGE,
    VINTAGE,
    comparison_geometry,
    validate_boundaries,
)
from geoheat.acquisition.earth_engine import initialize, sdk
from geoheat.acquisition.landsat import LANDSAT8, Grid, LandsatOptions, load_options
from geoheat.acquisition.landsat_ee import (
    NODATA,
    annual_product,
    common_valid_image,
    export_image,
    start_drive_export,
)
from geoheat.acquisition.supporting import availability
from geoheat.config import load_settings
from geoheat.errors import GeoHeatError, ScientificValidationError
from geoheat.provenance import DatasetProvenance


def _region(options: LandsatOptions, manifest: Path | None) -> tuple[Any, dict[str, Any]]:
    ee = sdk()
    if manifest is None:
        circle = options.comparison_region
        point = ee.Geometry.Point([circle.longitude, circle.latitude])
        return point.buffer(circle.radius_m, 1), {
            "scope": "preliminary circular region",
            **circle.model_dump(),
        }
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    provenance = DatasetProvenance.model_validate(metadata["validated_provenance"])
    if (
        metadata.get("vintage") != VINTAGE
        or not metadata.get("vintage_evidence")
        or not metadata.get("publisher")
        or not metadata.get("license")
        or provenance.dataset_id != PACKAGE
        or provenance.dataset_version != str(VINTAGE)
        or provenance.data_kind != "real"
    ):
        raise ScientificValidationError("Expected licensed 2015 BBMP provenance")
    path = manifest.with_name("validated-wards.geojson")
    recorded = DatasetProvenance.from_file(
        path,
        dataset_id=PACKAGE,
        dataset_version=str(VINTAGE),
        data_kind="real",
        source=manifest.name,
        recorded_at=datetime.now(UTC),
    )
    if recorded.sha256 != provenance.sha256:
        raise ScientificValidationError("Validated ward geometry differs from its manifest hash")
    wards = validate_boundaries(path, metadata["ward_id"], metadata["feature_count"])
    geometry = ee.Geometry(comparison_geometry(wards), proj="EPSG:4326", geodesic=False)
    return geometry, {"scope": "2015 BBMP administrative boundary", "boundary": metadata}


def summarize_audit(audit: dict[str, Any]) -> dict[str, Any]:
    """Derive coverage and acquisition-date metrics, retaining original counts and dates."""
    counts = audit["coverage_counts"]
    total = counts.get("pixels_total", 0)
    if not total or total < 1:
        raise ScientificValidationError("The regional grid has no valid analysis pixel centers")
    if audit["selected_scene_count"] != len(audit["scenes"]):
        raise ScientificValidationError("Selected-scene count differs from the per-scene audit")
    scenes = [
        {**scene, "local_valid_pct": 100 * scene["valid_pixels"] / total}
        for scene in audit["scenes"]
    ]
    days = [scene["season_day"] for scene in scenes]
    return {
        **audit,
        "scenes": scenes,
        "coverage_pct": {
            name.removeprefix("pixels_"): 100 * value / total
            for name, value in counts.items()
            if name != "pixels_total"
        },
        "acquisition_timing": {
            "earliest_season_day": min(days, default=None),
            "median_season_day": median(days) if days else None,
            "latest_season_day": max(days, default=None),
        },
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--authenticate", action="store_true")
    parser.add_argument("--config-dir", type=Path, default=Path("configs"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--code-revision")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--preliminary-circle", action="store_true")
    scope.add_argument("--boundary-manifest", type=Path)
    parser.add_argument("--drive-folder", help="Submit one Drive export per year when provided")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config_dir)
        options = load_options(args.config_dir / "landsat_pipeline.yaml")
        grid = Grid.from_settings(settings, options)
        if args.output_dir.exists():
            raise ScientificValidationError("Choose a new output directory for this run")
        initialize(args.project, authenticate=args.authenticate)
        region, region_info = _region(options, args.boundary_manifest)
        args.output_dir.mkdir(parents=True)
        years = range(settings.study_area.start_year, settings.study_area.end_year + 1)
        products = [annual_product(settings, options, region, grid, year) for year in years]
        medians = []
        for product in products:
            print(f"Auditing {product.year}", flush=True)
            annual = summarize_audit(product.audit.getInfo())
            medians.append(annual["acquisition_timing"]["median_season_day"])
            supporting = availability(settings, region, product.year).getInfo()
            _write(
                args.output_dir / f"{product.year}.json",
                {"landsat8": annual, "supporting": supporting},
            )
        common = common_valid_image(products, options.primary_min_observations, region)
        common_stats = common.reduceRegion(
            reducer=sdk().Reducer.sum().unweighted(),
            geometry=region,
            crs=grid.crs,
            crsTransform=grid.transform,
            maxPixels=20_000_000,
        ).getInfo()
        valid_medians = [day for day in medians if day is not None]
        observed_at = datetime.now(UTC)
        records = [
            {
                "file": f"{year}.json",
                "provenance": DatasetProvenance.from_file(
                    args.output_dir / f"{year}.json",
                    dataset_id=LANDSAT8,
                    dataset_version="Collection 2 Tier 1 Level 2",
                    data_kind="real",
                    source="Google Earth Engine annual audit",
                    recorded_at=observed_at,
                ).model_dump(mode="json"),
            }
            for year in years
        ]
        manifest = {
            **region_info,
            "dataset": LANDSAT8,
            "data_kind": "real",
            "code_revision": args.code_revision,
            "recorded_at": observed_at.isoformat(),
            "grid": {"crs": grid.crs, "transform": grid.transform, "resampling": "nearest"},
            "nodata": NODATA,
            "options": options.model_dump(mode="json"),
            "study": settings.study_area.model_dump(),
            "annual_audits": records,
            "common_valid_primary_pixels": common_stats,
            "range_of_annual_median_season_days": (
                max(valid_medians) - min(valid_medians) if valid_medians else None
            ),
            "exports": [],
        }
        manifest_path = args.output_dir / "manifest.json"
        _write(manifest_path, manifest)
        if args.drive_folder:
            for product in products:
                image = export_image(product, options, common, region)
                task = start_drive_export(image, product.year, region, grid, args.drive_folder)
                manifest["exports"].append(
                    {"year": product.year, "task_id": task.id, "status": "submitted"}
                )
                _write(manifest_path, manifest)
    except (OSError, ValueError, KeyError, TypeError, GeoHeatError) as error:
        parser.exit(1, f"{error}\n")


def _write(path: Path, record: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


if __name__ == "__main__":
    main()
