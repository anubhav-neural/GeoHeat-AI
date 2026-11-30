"""Verify the exact preliminary reports and emit a provenance manifest."""

import argparse
import json
from pathlib import Path

from geoheat.acquisition.evidence import validate_preliminary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("reports/preliminary_audit"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = validate_preliminary(args.input_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
