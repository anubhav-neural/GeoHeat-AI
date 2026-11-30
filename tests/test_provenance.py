from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from geoheat.config import Settings
from geoheat.errors import ScientificValidationError
from geoheat.experiments import record_run
from geoheat.provenance import DatasetProvenance


def test_provenance_hash_and_kind(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    fixture.write_bytes(b"")
    record = DatasetProvenance.from_file(
        fixture,
        dataset_id="fixture",
        dataset_version="1",
        data_kind="synthetic",
        source="local test",
        recorded_at=datetime.now(UTC),
    )
    assert record.sha256 == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    invalid = record.model_dump(exclude={"data_kind"})
    with pytest.raises(ValidationError, match="data_kind"):
        DatasetProvenance.model_validate(invalid)


def test_experiment_requires_labeled_inputs(tmp_path: Path, settings: Settings) -> None:
    with pytest.raises(ScientificValidationError, match="needs labeled inputs"):
        record_run(tmp_path, name="test", seed=42, settings=settings, inputs=[], checks={})
    assert not list(tmp_path.iterdir())
