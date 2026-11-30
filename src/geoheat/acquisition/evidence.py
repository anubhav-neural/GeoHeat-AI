"""Validate, preserve and checksum preliminary circular-region audit CSVs."""

import csv
import shutil
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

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


def validate_preliminary(directory: Path) -> dict[str, object]:
    """Validate the four committed circular-region reports without rewriting them."""
    schemas: dict[str, dict[str, Callable[[str], object]]] = {
        "landsat8_availability_audit.csv": {
            "year": _year,
            "total_scenes": _count,
            "thermal_scenes": _count,
            **{f"cloud_{n}": _count for n in (5, 10, 20, 30)},
        },
        "landsat8_annual_quality_audit.csv": {
            "year": _year,
            "candidate_scenes": _count,
            **{f"coverage_{n}_pct": _pct for n in range(1, 5)},
            "mean_observations": Decimal,
            "mean_seasonal_lst_c": Decimal,
        },
        "landsat8_2026_observation_coverage.csv": {
            "minimum_observations": _count,
            "coverage_pct": _pct,
        },
        "landsat8_2026_scene_quality.csv": {
            "date": _date,
            "mean_lst_c": Decimal,
            "mean_uncertainty_k": Decimal,
            "product_id": _scene,
            "scene_cloud_pct": _pct,
            "valid_coverage_pct": _pct,
        },
    }
    audits = {name: _read_preliminary(directory / name, schema) for name, schema in schemas.items()}
    available, quality, coverage, scenes = audits.values()
    years = list(range(2016, 2027))
    if [r["year"] for r in available] != years or [r["year"] for r in quality] != years:
        raise ScientificValidationError("Both annual reports must contain 2016–2026 in order")
    cloud_columns = [f"cloud_{n}" for n in (5, 10, 20, 30)]
    for a, q in zip(available, quality, strict=True):
        ladder = [a[c] for c in (*cloud_columns, "thermal_scenes", "total_scenes")]
        fractions = [q[f"coverage_{n}_pct"] for n in range(1, 5)]
        if ladder != sorted(ladder) or fractions != sorted(fractions, reverse=True):
            raise ScientificValidationError(f"Non-monotonic counts or coverage in {a['year']}")
        if a["cloud_30"] != q["candidate_scenes"] or not (
            0 <= q["mean_observations"] <= q["candidate_scenes"]
        ):
            raise ScientificValidationError(f"Inconsistent candidate/count fields in {a['year']}")
    if [r["minimum_observations"] for r in coverage] != [1, 2, 3, 4]:
        raise ScientificValidationError("Unexpected 2026 observation cutoffs")
    for row in coverage:
        cutoff = row["minimum_observations"]
        if abs(row["coverage_pct"] - quality[-1][f"coverage_{cutoff}_pct"]) > Decimal("1e-9"):
            raise ScientificValidationError(f"2026 coverage differs for cutoff {cutoff}")
    product_ids = {r["product_id"] for r in scenes}
    if len(product_ids) != len(scenes) or len(scenes) != quality[-1]["candidate_scenes"]:
        raise ScientificValidationError("Unexpected or duplicate 2026 scene IDs")
    if any(
        r["date"].year != 2026
        or r["mean_uncertainty_k"] < 0
        or not str(r["product_id"]).startswith("LC08_L2SP_")
        or r["date"].strftime("%Y%m%d") != str(r["product_id"]).split("_")[3]
        for r in scenes
    ):
        raise ScientificValidationError("Invalid 2026 scene date, product ID or uncertainty")
    if [sum(r["scene_cloud_pct"] < n for r in scenes) for n in (5, 10, 20, 30)] != [
        available[-1][c] for c in cloud_columns
    ]:
        raise ScientificValidationError("2026 scene-level cloud counts differ from availability")
    lowest = min(quality, key=lambda r: r["coverage_3_pct"])
    files = {
        name: {
            "rows": len(rows),
            "provenance": DatasetProvenance.from_file(
                directory / name,
                dataset_id="LANDSAT/LC08/C02/T1_L2",
                dataset_version="Collection 2 Level 2 preliminary audit",
                data_kind="real",
                source=f"Committed preliminary audit/{name}",
                recorded_at=datetime.now(UTC),
            ).model_dump(mode="json"),
        }
        for name, rows in audits.items()
    }
    return {
        "scope": "preliminary 20 km circular region",
        "center_lon_lat": [77.5946, 12.9716],
        "files": files,
        "thermal_scenes": sum(r["thermal_scenes"] for r in available),
        "cloud_counts": {c: sum(r[c] for r in available) for c in cloud_columns},
        "years_with_thermal": sum(r["thermal_scenes"] > 0 for r in available),
        "years_with_full_one": sum(r["coverage_1_pct"] == 100 for r in quality),
        "years_at_least_95_pct_three": sum(r["coverage_3_pct"] >= 95 for r in quality),
        "minimum_three_pct": str(lowest["coverage_3_pct"]),
        "minimum_year": lowest["year"],
        "annual_mean_lst_c": {str(r["year"]): str(r["mean_seasonal_lst_c"]) for r in quality},
    }


def _read_preliminary(
    path: Path, schema: dict[str, Callable[[str], object]]
) -> list[dict[str, Any]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.DictReader(stream, strict=True)
            if rows.fieldnames != list(schema):
                raise ValueError("Unexpected columns")
            result = []
            for row in rows:
                if None in row or None in row.values():
                    raise ValueError(f"Malformed line {rows.line_num}")
                parsed = {key: parser(row[key]) for key, parser in schema.items()}
                if any(isinstance(v, Decimal) and not v.is_finite() for v in parsed.values()):
                    raise ValueError(f"Nonfinite number at line {rows.line_num}")
                result.append(parsed)
            if not result:
                raise ValueError("No observations")
    except (OSError, UnicodeError, ValueError, InvalidOperation, csv.Error) as error:
        raise ScientificValidationError(f"{path.name}: {error}") from error
    return result
