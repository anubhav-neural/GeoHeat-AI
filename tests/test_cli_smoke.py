import importlib
import json
import pkgutil
import subprocess
import sys
from pathlib import Path

import geoheat


def test_package_imports() -> None:
    for module in pkgutil.walk_packages(geoheat.__path__, prefix="geoheat."):
        importlib.import_module(module.name)


def test_validate_command_and_json_log(config_dir: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "geoheat", "--config-dir", str(config_dir), "validate-config"],
        check=True,
        capture_output=True,
        text=True,
    )
    event = json.loads(result.stderr)
    assert event["level"] == "INFO"
    assert "Bengaluru" in event["message"]
    assert event["time"].endswith("+00:00")


def test_invalid_config_exit(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "geoheat", "--config-dir", str(tmp_path), "validate-config"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert json.loads(result.stderr)["level"] == "ERROR"


def test_synthetic_smoke_and_tracking(config_dir: Path, tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "geoheat",
            "--config-dir",
            str(config_dir),
            "smoke",
            "--runs-dir",
            str(tmp_path),
            "--code-revision",
            "fixture-revision",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Synthetic smoke checks passed" in result.stderr
    (record,) = tmp_path.glob("*.json")
    run = json.loads(record.read_text(encoding="utf-8"))
    assert run["checks"] == {
        "raster_round_trip": True,
        "vector_reprojection": True,
        "synthetic_regression": True,
    }
    assert run["seed"] == 42
    assert run["run_id"] == record.stem
    assert run["code_revision"] == "fixture-revision"
    assert run["data_kinds"] == ["synthetic"]
    assert len(run["inputs"][0]["sha256"]) == 64
    assert run["settings"]["study_area"]["analytical_resolution_m"] == 100
    assert "scikit-learn" in run["packages"]
