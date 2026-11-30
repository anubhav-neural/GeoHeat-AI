"""Validate, preserve and checksum preliminary circular-region audit CSVs."""

import csv
import shutil
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from geoheat.errors import ScientificValidationError
from geoheat.provenance import DatasetProvenance


def _scene(value: str) -> str:
    if not value.strip():
        raise ValueError("Empty scene identifier")
    return value


def _count(value: str) -> int:
    number = int(value)
    if number < 0:
        raise ValueError("Negative count")
    return number


def _year(value: str) -> int:
    year = int(value)
    if not 2016 <= year <= 2026:
        raise ValueError("Year outside the preliminary study")
    return year


def _pct(value: str) -> Decimal:
    number = Decimal(value)
    if not number.is_finite() or not 0 <= number <= 100:
        raise ValueError("Percentage outside 0–100")
    return number


def _date(value: str) -> date:
    day = date.fromisoformat(value)
    _year(str(day.year))
    if not 3 <= day.month <= 5:
        raise ValueError("Date outside March–May")
    return day


SCHEMAS: dict[str, dict[str, Callable[[str], object]]] = {
    "scene_cloud": {
        "scene_id": _scene,
        "acquired_date": _date,
        "cloud_cover_pct": _pct,
    },
    "threshold_summary": {
        "cloud_lt_pct": _pct,
        "scene_count": _count,
    },
    "annual_coverage": {
        "year": _year,
        "coverage_ge_1_pct": _pct,
        "coverage_ge_3_pct": _pct,
    },
    "scene_local": {
        "scene_id": _scene,
        "cloud_cover_pct": _pct,
        "local_valid_pct": _pct,
    },
}


def validate_csv(
    path: Path, kind: str, column_map: dict[str, str] | None = None
) -> list[dict[str, object]]:
    schema = SCHEMAS.get(kind)
    if schema is None:
        raise ScientificValidationError(f"Unknown audit kind: {kind}")
    mapping = {name: name for name in schema} if column_map is None else column_map
    if set(mapping) != set(schema) or len(set(mapping.values())) != len(mapping):
        raise ScientificValidationError(f"{kind}: map each canonical field to a distinct column")
    parsed = []
    seen: set[object] = set()
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.DictReader(stream, strict=True)
            headers = rows.fieldnames or []
            if len(set(headers)) != len(headers) or not set(mapping.values()) <= set(headers):
                raise ValueError("Required headers are missing or duplicated")
            for row in rows:
                if None in row or None in row.values():
                    raise ValueError(f"Malformed row at input line {rows.line_num}")
                try:
                    item = {name: parser(row[mapping[name]]) for name, parser in schema.items()}
                except (ValueError, InvalidOperation) as error:
                    raise ValueError(f"Invalid value at input line {rows.line_num}") from error
                key = item[next(iter(schema))]
                if key in seen:
                    raise ValueError(f"Duplicate key at input line {rows.line_num}")
                seen.add(key)
                parsed.append(item)
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        raise ScientificValidationError(f"{path.name}: {error}") from error
    if not parsed:
        raise ScientificValidationError(f"{path.name} contains no observations")
    return parsed


def cross_checks(audits: dict[str, list[dict[str, object]]]) -> list[str]:
    """Flag disagreements without changing source observations."""
    warnings = []
    cloud = {row["scene_id"]: row["cloud_cover_pct"] for row in audits["scene_cloud"]}
    for row in audits["threshold_summary"]:
        threshold = Decimal(str(row["cloud_lt_pct"]))
        below = sum(Decimal(str(value)) < threshold for value in cloud.values())
        if below != row["scene_count"]:
            warnings.append(f"Scene cloud count below {threshold}% differs across audits")
    years = {row["year"] for row in audits["annual_coverage"]}
    if years != set(range(2016, 2027)):
        warnings.append("Annual coverage does not include every study year")
    for row in audits["annual_coverage"]:
        if Decimal(str(row["coverage_ge_3_pct"])) > Decimal(str(row["coverage_ge_1_pct"])):
            warnings.append(f"Coverage at three exceeds coverage at one for {row['year']}")
    for row in audits["scene_local"]:
        if cloud.get(row["scene_id"]) != row["cloud_cover_pct"]:
            warnings.append(f"Scene cloud record missing or different for {row['scene_id']}")
    return warnings


def preserve_csv(source: Path, destination: Path, kind: str) -> DatasetProvenance:
    with source.open("rb") as reader, destination.open("xb") as writer:
        shutil.copyfileobj(reader, writer)
    return DatasetProvenance.from_file(
        destination,
        dataset_id=f"preliminary_{kind}",
        dataset_version="user_colab_audit",
        data_kind="real",
        source=f"user-supplied Colab audit {source.name}",
        recorded_at=datetime.now(UTC),
    )
