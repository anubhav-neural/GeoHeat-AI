"""Mocked runner checks with synthetic backend response values."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from geoheat.acquisition import pipeline
from geoheat.errors import EarthEngineError


def test_mock_runner_records_real_mode_metadata(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_annual(*args: object) -> SimpleNamespace:
        year = args[-1]
        result = {
            "year": year,
            "selected_scene_count": 1,
            "coverage_counts": {"pixels_total": 10, "pixels_at_least_one": 9},
            "scenes": [{"valid_pixels": 9, "season_day": 4}],
        }
        count = SimpleNamespace(size=lambda: SimpleNamespace(getInfo=lambda: 1))
        return SimpleNamespace(
            year=year,
            audit=SimpleNamespace(getInfo=lambda: result),
            scenes=SimpleNamespace(limit=lambda _: count),
        )

    reducer = SimpleNamespace(sum=lambda: SimpleNamespace(unweighted=lambda: "synthetic"))
    common = SimpleNamespace(reduceRegion=lambda **_: SimpleNamespace(getInfo=lambda: {"mask": 0}))
    monkeypatch.setattr(pipeline, "initialize", lambda *_a, **_k: None)
    geometry = {
        "type": "Polygon",
        "coordinates": [[[77.59, 12.97], [77.60, 12.97], [77.60, 12.98], [77.59, 12.97]]],
    }
    region = SimpleNamespace(getInfo=lambda: geometry)
    monkeypatch.setattr(pipeline, "_region", lambda *_: (region, {"scope": "mocked circle"}))
    monkeypatch.setattr(pipeline, "annual_product", fake_annual)
    monkeypatch.setattr(
        pipeline, "availability", lambda *_a, **_k: SimpleNamespace(getInfo=lambda: {})
    )
    monkeypatch.setattr(pipeline, "common_valid_image", lambda *_: common)
    monkeypatch.setattr(
        pipeline,
        "sdk",
        lambda: SimpleNamespace(
            Reducer=reducer,
            Geometry=SimpleNamespace(Rectangle=lambda *_a, **_k: region),
            data=SimpleNamespace(setDeadline=lambda _: None, setMaxRetries=lambda _: None),
        ),
    )
    image = SimpleNamespace(serialize=lambda: '{"test": true}')
    monkeypatch.setattr(pipeline, "export_image", lambda *_: image)

    def fake_submit(manifest: Path, client: object) -> None:
        run = json.loads(manifest.read_text())
        for index, entry in enumerate(run["exports"]):
            assert entry["status"] == "PLANNED" and entry["request_id"]
            entry.update(status="SUBMITTED", task_id=f"fake-{index}")
        pipeline.save_json(manifest, run)

    monkeypatch.setattr(pipeline, "submit", fake_submit)

    output = tmp_path / "result"
    pipeline.main(
        [
            "--project",
            "fixture",
            "--config-dir",
            str(config_dir),
            "--preliminary-circle",
            "--output-dir",
            str(output),
            "--drive-folder",
            "fixture-drive",
        ]
    )
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["scope"] == "mocked circle"
    assert len(manifest["annual_audits"]) == len(manifest["exports"]) == 11
    provenance = manifest["annual_audits"][0]["provenance"]
    assert provenance["sha256"] == hashlib.sha256((output / "2016.json").read_bytes()).hexdigest()
    assert all(export["status"] == "SUBMITTED" for export in manifest["exports"])


def test_authentication_error_creates_no_output(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(project: str, *, authenticate: bool) -> None:
        raise EarthEngineError("Fixture project access failed")

    monkeypatch.setattr(pipeline, "initialize", fail)
    output = tmp_path / "result"
    with pytest.raises(SystemExit) as error:
        pipeline.main(
            [
                "--project",
                "fixture",
                "--config-dir",
                str(config_dir),
                "--preliminary-circle",
                "--output-dir",
                str(output),
            ]
        )
    assert error.value.code == 1
    assert not output.exists()
