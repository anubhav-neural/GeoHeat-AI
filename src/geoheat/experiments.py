"""Capture experiment configuration, inputs and reproducibility metadata locally."""

import json
import os
import platform
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from geoheat.config import Settings
from geoheat.errors import ScientificValidationError
from geoheat.provenance import DatasetProvenance


def record_run(
    directory: Path,
    *,
    name: str,
    seed: int,
    settings: Settings,
    inputs: Sequence[DatasetProvenance],
    checks: Mapping[str, bool],
    code_revision: str | None = None,
) -> Path:
    """Publish one complete JSON record under a unique run ID."""
    if not inputs or seed not in settings.experiments.seeds:
        raise ScientificValidationError("A run needs labeled inputs and a configured seed")
    run_id = uuid4().hex
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{run_id}.json"
    payload = {
        "schema_version": 1,
        "run_id": run_id,
        "name": name,
        "recorded_at": datetime.now(UTC).isoformat(),
        "code_revision": code_revision,
        "seed": seed,
        "data_kinds": sorted({item.data_kind for item in inputs}),
        "settings": settings.model_dump(mode="json"),
        "inputs": [item.model_dump(mode="json") for item in inputs],
        "python": platform.python_version(),
        "packages": {
            package: version(package)
            for package in ("geoheat-ai", "rasterio", "geopandas", "scikit-learn", "numpy")
        },
        "checks": dict(checks),
    }
    serialized = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(serialized)
            stream.close()
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return destination
