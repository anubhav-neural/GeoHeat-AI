"""Validate and retain byte-identical copies of user-supplied preliminary CSVs."""

import argparse
import json
from decimal import Decimal
from pathlib import Path

from geoheat.acquisition.evidence import SCHEMAS, cross_checks, preserve_csv, validate_csv
from geoheat.errors import ScientificValidationError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--column-map", type=Path, help="JSON mapping from audit kind to columns")
    for kind in SCHEMAS:
        parser.add_argument("--" + kind.replace("_", "-"), required=True, type=Path)
    args = parser.parse_args()
    try:
        mapping = json.loads(args.column_map.read_text(encoding="utf-8")) if args.column_map else {}
        inputs = {kind: getattr(args, kind) for kind in SCHEMAS}
        audits = {
            kind: validate_csv(path, kind, mapping.get(kind)) for kind, path in inputs.items()
        }
        warnings = cross_checks(audits)
        args.output_dir.mkdir(parents=True, exist_ok=False)
        observations = []
        for kind, path in inputs.items():
            name = f"{kind}.csv"
            record = preserve_csv(path, args.output_dir / name, kind)
            observations.append(
                {
                    "path": name,
                    "row_count": len(audits[kind]),
                    "provenance": record.model_dump(mode="json"),
                }
            )
        annual = audits["annual_coverage"]
        lowest = min(annual, key=lambda row: Decimal(str(row["coverage_ge_3_pct"])))
        derived = {
            "thermal_scene_rows": len(audits["scene_cloud"]),
            "years_with_full_one_observation_coverage": sum(
                Decimal(str(row["coverage_ge_1_pct"])) == 100 for row in annual
            ),
            "years_above_95_pct_three_observation_coverage": sum(
                Decimal(str(row["coverage_ge_3_pct"])) > 95 for row in annual
            ),
            "minimum_three_observation_coverage_pct": str(lowest["coverage_ge_3_pct"]),
            "minimum_coverage_year": lowest["year"],
        }
        manifest = {
            "scope": "preliminary circular region",
            "center_lon_lat": [77.5946, 12.9716],
            "radius_m": 20_000,
            "years": [2016, 2026],
            "season": ["03-01", "05-31"],
            "dataset": "LANDSAT/LC08/C02/T1_L2",
            "observations": observations,
            "cross_check_warnings": warnings,
            "derived_summary": derived,
        }
        (args.output_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        if warnings:
            parser.exit(2, "\n".join(warnings) + "\nInputs preserved with warnings.\n")
    except (OSError, ValueError, ScientificValidationError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
