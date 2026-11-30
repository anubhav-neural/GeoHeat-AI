"""Metadata for reproducible, explicitly labeled dataset inputs."""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StringConstraints

from geoheat.config import Schema


class DatasetProvenance(Schema):
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    data_kind: Literal["real", "synthetic"]
    source: str = Field(min_length=1)
    recorded_at: AwareDatetime
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

    @classmethod
    def from_file(
        cls,
        path: Path,
        *,
        dataset_id: str,
        dataset_version: str,
        data_kind: Literal["real", "synthetic"],
        source: str,
        recorded_at: datetime,
    ) -> Self:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return cls(
            dataset_id=dataset_id,
            dataset_version=dataset_version,
            data_kind=data_kind,
            source=source,
            recorded_at=recorded_at,
            sha256=digest,
        )
