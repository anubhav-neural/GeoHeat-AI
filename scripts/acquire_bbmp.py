"""Inspect the BBMP CKAN record or download and validate one confirmed 2015 resource."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from geoheat.acquisition.boundaries import (
    CATALOG,
    PACKAGE,
    VINTAGE,
    catalog_metadata,
    comparison_geometry,
    download_resource,
    topology,
    validate_boundaries,
)
from geoheat.errors import ScientificValidationError
from geoheat.provenance import DatasetProvenance


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resource-id")
    parser.add_argument("--filename", help="Original filename with .geojson, .gpkg or .zip suffix")
    parser.add_argument("--ward-id")
    parser.add_argument("--expected-count", type=int)
    parser.add_argument("--vintage-evidence", help="Catalog or publisher citation identifying 2015")
    parser.add_argument("--output-dir", type=Path, default=Path("data/bbmp-2015"))
    args = parser.parse_args()
    try:
        metadata = catalog_metadata()
        if not args.resource_id:
            print(json.dumps(metadata, indent=2))
            return
        if not all((args.filename, args.ward_id, args.expected_count, args.vintage_evidence)):
            raise ScientificValidationError(
                "Provide filename, ward ID field, confirmed feature count and 2015 vintage evidence"
            )
        filename = Path(args.filename)
        if (
            filename.name != args.filename
            or filename.suffix.lower()
            not in {
                ".geojson",
                ".gpkg",
                ".zip",
            }
            or filename.name == "validated-wards.geojson"
        ):
            raise ScientificValidationError("Use a distinct plain .geojson, .gpkg or .zip filename")
        license_name = metadata.get("license_title") or metadata.get("license_id")
        publisher = metadata.get("author") or (metadata.get("organization") or {}).get("title")
        if (
            not license_name
            or not publisher
            or str(license_name).lower() in {"notspecified", "other"}
        ):
            raise ScientificValidationError(
                "Catalog does not identify a usable license and publisher"
            )
        args.output_dir.mkdir(parents=True, exist_ok=False)
        source_path = args.output_dir / filename
        source_url = download_resource(metadata, args.resource_id, source_path)
        wards = validate_boundaries(source_path, args.ward_id, args.expected_count)
        assessment = topology(wards)
        if assessment["duplicate_geometry_pairs"]:
            raise ScientificValidationError("Boundary source contains duplicate ward geometries")
        city = {
            "type": "Feature",
            "properties": {"vintage": VINTAGE},
            "geometry": comparison_geometry(wards),
        }
        (args.output_dir / "city-boundary.geojson").write_text(
            json.dumps(city, allow_nan=False) + "\n", encoding="utf-8"
        )
        validated = args.output_dir / "validated-wards.geojson"
        wards[[args.ward_id, wards.geometry.name]].to_crs(4326).to_file(validated, driver="GeoJSON")
        record = DatasetProvenance.from_file(
            source_path,
            dataset_id=PACKAGE,
            dataset_version=str(VINTAGE),
            data_kind="real",
            source=source_url,
            recorded_at=datetime.now(UTC),
        )
        canonical = DatasetProvenance.from_file(
            validated,
            dataset_id=PACKAGE,
            dataset_version=str(VINTAGE),
            data_kind="real",
            source=source_path.name,
            recorded_at=datetime.now(UTC),
        )
        manifest = {
            "catalog": f"{CATALOG}/dataset/{PACKAGE}",
            "license": license_name,
            "license_url": metadata.get("license_url"),
            "publisher": publisher,
            "vintage": VINTAGE,
            "vintage_evidence": args.vintage_evidence,
            "resource_id": args.resource_id,
            "ward_id": args.ward_id,
            "feature_count": len(wards),
            "topology": assessment,
            "source_crs": wards.crs.to_string(),
            "validated_crs": "EPSG:4326",
            "source_provenance": record.model_dump(mode="json"),
            "validated_provenance": canonical.model_dump(mode="json"),
            "city_provenance": DatasetProvenance.from_file(
                args.output_dir / "city-boundary.geojson",
                dataset_id=PACKAGE,
                dataset_version=str(VINTAGE),
                data_kind="real",
                source=validated.name,
                recorded_at=datetime.now(UTC),
            ).model_dump(mode="json"),
        }
        (args.output_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        print(validated)
    except (OSError, ValueError, ScientificValidationError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
