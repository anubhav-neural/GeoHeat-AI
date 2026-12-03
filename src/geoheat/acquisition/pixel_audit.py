"""Numerical and cross-product checks for consolidated Landsat GeoTIFFs."""

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray

from geoheat.acquisition.raster_export import validate_downloads
from geoheat.errors import ScientificValidationError

Mask = NDArray[np.bool_]


def _statistics(values: np.ma.MaskedArray[Any, Any]) -> dict[str, float | int | None]:
    data = values.compressed().astype(np.float64)
    result: dict[str, float | int | None] = dict.fromkeys(
        ("min", "max", "mean", "median", "stddev", "p05", "p95")
    )
    if data.size:
        p05, p95 = np.percentile(data, [5, 95])
        result.update(
            min=float(data.min()),
            max=float(data.max()),
            mean=float(data.mean()),
            median=float(np.median(data)),
            stddev=float(data.std()),
            p05=float(p05),
            p95=float(p95),
        )
    return {"valid_pixels": data.size, **result}


def _valid(data: np.ma.MaskedArray[Any, Any]) -> Mask:
    return ~np.ma.getmaskarray(data)


def _same(left: Any, right: Any, mask: Mask) -> bool:
    return bool(np.allclose(left.data[mask], right.data[mask], rtol=0, atol=5e-5))


def audit_pixels(manifest: Path, directory: Path) -> dict[str, Any]:
    """Check split exports against actual selected-scene counts and the persisted options."""
    run = json.loads(manifest.read_text(encoding="utf-8"))
    validated = validate_downloads(manifest, directory)
    with (manifest.parent / "annual_quality.csv").open(encoding="utf-8", newline="") as stream:
        scene_counts = {
            int(row["year"]): int(row["selected_scene_count"]) for row in csv.DictReader(stream)
        }
    years = run["years"]
    if not years or len(set(years)) != len(years):
        raise ScientificValidationError("Expected distinct exported years")
    entries = {(item["year"], item["layer"]): item for item in run["exports"]}
    if len(entries) != len(run["exports"]) or set(entries) != {
        (year, layer) for year in years for layer in ("lst", "count", "uncertainty", "quality")
    }:
        raise ScientificValidationError("Pixel validation requires four split layers per year")

    def band(year: int, layer: str, name: str) -> np.ma.MaskedArray[Any, Any]:
        item = entries[year, layer]
        with rasterio.open(directory / item["filename"]) as source:
            return np.ma.asarray(source.read(item["bands"].index(name) + 1, masked=True))

    options = run["options"]
    primary_min = options["primary_min_observations"]
    sensitivity_min = options["sensitivity_min_observations"]
    intersection = None
    for year in years:
        count = band(year, "count", "valid_observation_count")
        eligible = _valid(count) & (count.data >= primary_min)
        intersection = eligible if intersection is None else intersection & eligible
    assert intersection is not None

    annual: dict[str, dict[str, Any]] = {}
    for year in years:
        count = band(year, "count", "valid_observation_count")
        kelvin, celsius, sensitivity, common = (
            band(year, "lst", name)
            for name in ("lst_k", "lst_c", "lst_k_sensitivity", "lst_k_common")
        )
        uncertainty = band(year, "uncertainty", "st_qa_k")
        quality = band(year, "quality", "valid_primary")
        common_mask = band(year, "quality", "common_valid_primary")
        footprint = _valid(count)
        primary_expected = footprint & (count.data >= primary_min)
        sensitivity_expected = footprint & (count.data >= sensitivity_min)
        primary_valid, sensitivity_valid = _valid(kelvin), _valid(sensitivity)
        measured_counts = count.compressed()
        candidate_count = scene_counts[year]
        period = "single_year" if len(years) == 1 else "multi_year"
        checks = {
            "kelvin_celsius": np.array_equal(primary_valid, _valid(celsius))
            and bool(
                np.allclose(kelvin.compressed() - 273.15, celsius.compressed(), rtol=0, atol=5e-5)
            ),
            "primary_threshold": np.array_equal(primary_expected, primary_valid),
            "sensitivity_threshold": np.array_equal(sensitivity_expected, sensitivity_valid),
            "quality_mask": np.array_equal(_valid(quality), footprint)
            and np.array_equal(quality.data[footprint] == 1, primary_valid[footprint]),
            "uncertainty_mask": np.array_equal(_valid(uncertainty), primary_valid),
            "positive_uncertainty": bool(np.all(uncertainty.compressed() > 0)),
            "valid_observation_counts": bool(
                candidate_count >= 0
                and np.isfinite(measured_counts).all()
                and np.all((measured_counts >= 0) & (measured_counts <= candidate_count))
                and np.all(measured_counts == np.floor(measured_counts))
            ),
            f"{period}_common_mask": np.array_equal(_valid(common_mask), footprint)
            and np.array_equal(_valid(common_mask) & (common_mask.data == 1), intersection),
            f"{period}_common_lst": np.array_equal(_valid(common), intersection)
            and bool(np.all(primary_valid[intersection]))
            and _same(common, kelvin, intersection),
        }
        values, frequencies = np.unique(measured_counts, return_counts=True)
        count_size = int(footprint.sum())
        annual[str(year)] = {
            "checks": checks,
            "candidate_scenes": candidate_count,
            "primary_lst_c": _statistics(celsius),
            "sensitivity_lst_c": _statistics(
                np.ma.asarray(sensitivity.astype(np.float64) - 273.15)
            ),
            "thermal_uncertainty_k": _statistics(uncertainty),
            "observation_count": _statistics(count),
            "count_distribution": {
                str(int(n)): int(f) for n, f in zip(values, frequencies, strict=True)
            },
            "primary_coverage_pct": 100 * int(primary_valid.sum()) / count_size
            if count_size
            else None,
            "sensitivity_coverage_pct": (
                100 * int(sensitivity_valid.sum()) / count_size if count_size else None
            ),
        }
    return {
        "years": annual,
        "all_passed": all(all(y["checks"].values()) for y in annual.values()),
        "validated_exports": validated,
    }
