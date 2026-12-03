"""Synthetic raster and mocked Earth Engine/Drive recovery contracts."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from geoheat.acquisition import drive_exports, recovery
from geoheat.acquisition.pixel_audit import audit_pixels
from geoheat.errors import EarthEngineError, ScientificValidationError


def test_resume_lost_submission_response_and_retry_only_failure(tmp_path: Path) -> None:
    image = SimpleNamespace(serialize=lambda: "{}")
    first = recovery.plan_export(image, "run", 2026, "lst", ["lst_k"])
    second = recovery.plan_export(image, "run", 2026, "count", ["valid_observation_count"])
    path = tmp_path / "manifest.json"
    recovery.save_json(
        path,
        {
            "exports": [first, second],
            "extent": {"bounds": [0, 0, 100, 100]},
            "grid": {"crs": "EPSG:32643", "transform": [100, 0, 0, 0, -100, 0]},
            "drive_folder": "duplicates",
            "nodata": -9999,
        },
    )
    calls: list[str] = []
    states: dict[str, str] = {}

    def export(request: str, config: Any) -> dict[str, str]:
        calls.append(request)
        if len(calls) == 1:
            raise TimeoutError
        states.setdefault(request, "READY")
        return {"name": f"projects/example/operations/{request}"}

    ee = SimpleNamespace(
        Geometry=SimpleNamespace(Rectangle=lambda *a, **k: None),
        Image=lambda value: value,
        deserializer=SimpleNamespace(decode=lambda value: value),
        batch=SimpleNamespace(
            Export=SimpleNamespace(
                image=SimpleNamespace(
                    toDrive=lambda **kw: SimpleNamespace(config=kw),
                )
            )
        ),
        data=SimpleNamespace(
            exportImage=export,
            listOperations=lambda: [],
            getTaskStatus=lambda task: [{"id": task, "state": states[task]}],
        ),
    )
    with pytest.raises(EarthEngineError, match="outcome unknown"):
        recovery.submit(path, ee)
    run = recovery.submit(path, ee)
    assert calls[:2] == [first["request_id"]] * 2
    assert len(calls) == 3
    completed, failed = [entry["task_id"] for entry in run["exports"]]
    states.update({completed: "COMPLETED", failed: "FAILED"})
    run = recovery.submit(path, ee, retry_failed={failed})
    assert len(calls) == 4
    assert run["exports"][0]["task_id"] == completed
    assert run["exports"][1]["history"][0]["task_id"] == failed
    assert run["exports"][1]["filename"] != second["filename"]


def test_duplicate_folders_and_legacy_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    files = {
        "dir1": {"id": "dir1", "mimeType": drive_exports.FOLDER},
        "dir2": {"id": "dir2", "mimeType": drive_exports.FOLDER},
        "f1": {"id": "f1", "name": "same.tif", "mimeType": "image/tiff", "sha256Checksum": "one"},
        "f2": {"id": "f2", "name": "same.tif", "mimeType": "image/tiff", "sha256Checksum": "two"},
    }

    class Drive:
        def files(self) -> Any:
            return self

        def get(self, *, fileId: str, **kwargs: Any) -> Any:
            return SimpleNamespace(execute=lambda: files[fileId])

    def candidates(api: Any, name: str, parent: str | None = None) -> Any:
        return {"dir1": [files["f1"]], "dir2": [files["f2"]], None: [files["f1"], files["f2"]]}[
            parent
        ]

    monkeypatch.setattr(drive_exports, "_candidates", candidates)
    item = {
        "task_id": "legacy",
        "filename": "same.tif",
        "destination_uris": [
            "https://drive.google.com/drive/folders/dir1",
            "https://drive.google.com/drive/folders/dir2",
        ],
    }
    with pytest.raises(ScientificValidationError, match="Cannot uniquely identify"):
        drive_exports.resolve(Drive(), item, {})
    assert drive_exports.resolve(Drive(), item, {"sha256": "two"})[0]["id"] == "f2"
    item["destination_uris"] = ["https://drive.google.com/file/d/f1/view"]
    assert drive_exports.resolve(Drive(), item, {})[0]["id"] == "f1"


def _raster(path: Path, bands: dict[str, list[float]]) -> None:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=3,
        height=1,
        count=len(bands),
        dtype="float32",
        crs="EPSG:32643",
        nodata=-9999,
        transform=from_origin(761400, 1455400, 100, 100),
    ) as dst:
        for index, (name, values) in enumerate(bands.items(), 1):
            dst.write(np.array([values], dtype="float32"), index)
            dst.set_band_description(index, name)


def _fixtures(directory: Path, years: list[int], *, bad_common: bool = False) -> Path:
    n = -9999
    exports = []
    for year in years:
        first = year == years[0]
        count = [4, 3, n] if first else [5, 2, n]
        primary = [300, 305 if first else n, n]
        common_both = len(years) > 1 and not bad_common
        common = [300, n if common_both else primary[1], n]
        for layer, bands in {
            "lst": {
                "lst_k": primary,
                "lst_c": [x - 273.15 if x != n else n for x in primary],
                "lst_k_sensitivity": [300, 305, n],
                "lst_k_common": common,
            },
            "count": {"valid_observation_count": count},
            "uncertainty": {"st_qa_k": [2, 3 if first else n, n]},
            "quality": {
                "valid_primary": [1, int(first), n],
                "common_valid_primary": [1, int(common[1] != n), n],
            },
        }.items():
            filename = f"{year}_{layer}.tif"
            _raster(directory / filename, bands)
            exports.append(
                {
                    "year": year,
                    "layer": layer,
                    "filename": filename,
                    "bands": list(bands),
                    "task_id": filename,
                    "status": "COMPLETED",
                }
            )
    manifest = directory / "manifest.json"
    recovery.save_json(
        manifest,
        {
            "dataset": "synthetic",
            "data_kind": "synthetic",
            "years": years,
            "exports": exports,
            "nodata": n,
            "options": {"primary_min_observations": 3, "sensitivity_min_observations": 2},
            "grid": {"crs": "EPSG:32643", "transform": [100, 0, 0, 0, -100, 0]},
            "extent": {"bounds": [761400, 1455300, 761700, 1455400]},
        },
    )
    (directory / "annual_quality.csv").write_text(
        "year,selected_scene_count\n" + "".join(f"{year},5\n" for year in years)
    )
    return manifest


def test_nine_single_year_checks(tmp_path: Path) -> None:
    manifest = _fixtures(tmp_path, [2026])
    result = audit_pixels(manifest, tmp_path)
    assert result["all_passed"]
    annual = result["years"]["2026"]
    assert len(annual["checks"]) == 9
    assert annual["count_distribution"] == {"3": 1, "4": 1}
    assert annual["primary_lst_c"]["median"] == pytest.approx(29.35, abs=1e-5)
    assert annual["primary_coverage_pct"] == 100


def test_multiyear_intersection_checks(tmp_path: Path) -> None:
    manifest = _fixtures(tmp_path, [2025, 2026])
    assert audit_pixels(manifest, tmp_path)["all_passed"]
    manifest = _fixtures(tmp_path, [2025, 2026], bad_common=True)
    checks = audit_pixels(manifest, tmp_path)["years"]["2025"]["checks"]
    assert not checks["multi_year_common_mask"]
    assert not checks["multi_year_common_lst"]


def test_consolidation_is_repeatable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = _fixtures(tmp_path, [2026])
    run = json.loads(manifest.read_text())
    item = run["exports"][0]
    run["exports"] = [item]
    recovery.save_json(manifest, run)
    source = tmp_path / item["filename"]
    monkeypatch.setattr(
        drive_exports, "resolve", lambda *_: ({"id": "remote", "parents": ["duplicate"]}, "fixture")
    )
    monkeypatch.setattr(
        drive_exports, "_download", lambda api, file_id, out: out.write_bytes(source.read_bytes())
    )
    output = tmp_path / "consolidated"
    first = drive_exports.consolidate(manifest, None, output)
    assert first[0]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert drive_exports.consolidate(manifest, None, output) == first
    assert source.is_file()


def test_scientific_pngs_and_tile_free_overlay(tmp_path: Path) -> None:
    pytest.importorskip("matplotlib")
    pytest.importorskip("folium")
    from geoheat.acquisition.raster_export import interactive_map
    from geoheat.acquisition.scientific_maps import save_maps

    manifest = _fixtures(tmp_path, [2026])
    run = json.loads(manifest.read_text())
    output = save_maps(run, tmp_path, tmp_path / "maps")
    assert len(output) == 4
    for path in output:
        with path.open("rb") as png:
            assert png.read(8) == b"\x89PNG\r\n\x1a\n"
            assert png.seek(16) == 16
            assert int.from_bytes(png.read(4), "big") == 2550
    image = interactive_map(tmp_path / "2026_lst.tif").get_root().render()
    assert "imageOverlay" in image
    assert "tile.openstreetmap.org" not in image


def test_monitor_recovers_operation_and_persists_drive_destination(tmp_path: Path) -> None:
    image = SimpleNamespace(serialize=lambda: "{}")
    item = recovery.plan_export(image, "test", 2026, "lst", ["lst_k"])
    item["status"] = "SUBMITTING"
    path = tmp_path / "manifest.json"
    recovery.save_json(path, {"exports": [item]})
    uri = "https://drive.google.com/file/d/source-id/view"
    ee = SimpleNamespace(
        data=SimpleNamespace(
            listOperations=lambda: [
                {
                    "name": "projects/example/operations/task-id",
                    "metadata": {"description": Path(item["filename"]).stem},
                },
            ],
            getTaskStatus=lambda task: [
                {"id": task, "state": "COMPLETED", "destination_uris": [uri]}
            ],
        )
    )
    run = recovery.monitor(path, ee)
    assert run["exports"][0]["task_id"] == "task-id"
    assert run["exports"][0]["status"] == "COMPLETED"
    assert json.loads(path.read_text())["exports"][0]["destination_uris"] == [uri]
