"""Exercise real-report integrity, synthetic rasters and mocked service failures."""

import hashlib
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from geoheat.acquisition.boundaries import topology
from geoheat.acquisition.evidence import validate_preliminary
from geoheat.acquisition.landsat import Grid
from geoheat.acquisition.raster_export import snapped_extent, validate_downloads, validate_export
from geoheat.acquisition.requests import read_earth_engine
from geoheat.errors import EarthEngineError, ScientificValidationError


def test_committed_csv_integrity(config_dir: Path, tmp_path: Path) -> None:
    source = config_dir.parent / "reports/preliminary_audit"
    audit = validate_preliminary(source)
    assert audit["thermal_scenes"] == 62
    assert list(audit["cloud_counts"].values()) == [32, 41, 47, 54]
    assert audit["years_with_thermal"] == audit["years_with_full_one"] == 11
    assert audit["years_at_least_95_pct_three"] == 10
    assert audit["minimum_year"] == 2021
    assert audit["minimum_three_pct"].startswith("94.97187")
    assert audit["annual_mean_lst_c"]["2024"].startswith("42.33389")
    assert audit["annual_mean_lst_c"]["2023"].startswith("36.55857")
    for name, result in audit["files"].items():
        assert (
            result["provenance"]["sha256"]
            == hashlib.sha256((source / name).read_bytes()).hexdigest()
        )
    shutil.copytree(source, tmp_path, dirs_exist_ok=True)
    path = tmp_path / "landsat8_2026_observation_coverage.csv"
    path.write_text(path.read_text().replace("1,100.0", "1,98.0"))
    with pytest.raises(ScientificValidationError, match="2026 coverage differs"):
        validate_preliminary(tmp_path)


def test_boundary_overlap_duplicates_and_enclosed_gap() -> None:
    first = box(0, 0, 10, 10).difference(box(1, 1, 2, 2))
    second = box(5, 0, 15, 10)
    wards = gpd.GeoDataFrame(geometry=[first, second, second], crs=32643)
    assessment = topology(wards)
    assert assessment["duplicate_geometry_pairs"] == 1
    assert assessment["overlap_area_with_multiplicity_m2"] == 150
    assert assessment["enclosed_void_area_m2"] == 1


def test_raster_download_contract(tmp_path: Path) -> None:
    grid = Grid("EPSG:32643", 100, 0, 0)
    extent = snapped_extent((700010, 1400010, 700180, 1400170), grid)
    assert extent.bounds == [700000, 1400000, 700200, 1400200]
    path = tmp_path / "synthetic.tif"
    values = np.array([[300, -9999], [280, 320]], dtype="float32")
    celsius = np.where(values == -9999, -9999, values - 273.15)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        crs=grid.crs,
        count=2,
        dtype="float32",
        nodata=-9999,
        transform=from_origin(extent.left, extent.top, 100, 100),
    ) as out:
        out.write(np.stack([values, celsius]))
        out.set_band_description(1, "lst_k")
        out.set_band_description(2, "lst_c")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "grid": {"crs": grid.crs, "transform": grid.transform},
                "extent": {"bounds": extent.bounds},
                "nodata": -9999,
                "dataset": "synthetic-test",
                "exports": [
                    {"filename": path.name, "bands": ["lst_k", "lst_c"], "task_id": "fixture"}
                ],
            }
        )
    )
    result = validate_downloads(manifest, tmp_path)
    assert result[0]["provenance"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ScientificValidationError, match="Unexpected grid"):
        validate_export(path, grid, extent, ["lst_k", "lst_c"], -1)


def test_retry_quota_and_authentication() -> None:
    class QuotaError(Exception):
        resp = SimpleNamespace(status=429)

    pauses = []
    remaining = iter([None, None, "read result"])

    def transient() -> str:
        value = next(remaining)
        if value is None:
            raise QuotaError("private diagnostics")
        return value

    assert read_earth_engine(transient, "pilot", pause=pauses.append) == "read result"
    assert pauses == [1, 2]

    def quota() -> None:
        raise QuotaError("private diagnostics")

    with pytest.raises(EarthEngineError, match="quota or rate limit after three attempts"):
        read_earth_engine(quota, "pilot", pause=lambda _: None)

    def auth() -> None:
        raise RuntimeError("Invalid credentials secret fixture")

    with pytest.raises(EarthEngineError, match="authenticate") as failure:
        read_earth_engine(auth, "pilot", pause=lambda _: pytest.fail("unexpected retry"))
    assert "secret fixture" not in str(failure.value)
