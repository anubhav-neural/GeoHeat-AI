"""GeoHeat command line."""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from geoheat.acquisition.earth_engine import initialize
from geoheat.config import load_settings
from geoheat.errors import GeoHeatError
from geoheat.logging import JsonFormatter


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="geoheat")
    parser.add_argument("--config-dir", type=Path, default=Path("configs"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate-config", help="Validate all research configuration")
    smoke = commands.add_parser("smoke", help="Run synthetic raster, vector and regression checks")
    smoke.add_argument("--runs-dir", type=Path, default=Path("runs"))
    smoke.add_argument("--code-revision")
    earth = commands.add_parser("ee-init", help="Verify access to Earth Engine")
    earth.add_argument("--project")
    earth.add_argument("--authenticate", action="store_true")
    args = parser.parse_args(argv)

    logger = logging.Logger("geoheat", logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    try:
        if args.command == "ee-init":
            initialize(args.project, authenticate=args.authenticate)
            logger.info("Earth Engine initialized")
        else:
            settings = load_settings(args.config_dir)
            logger.info("Validated research configuration for %s", settings.study_area.city)
            if args.command == "smoke":
                from geoheat.smoke import run_smoke

                record = run_smoke(settings, args.runs_dir, code_revision=args.code_revision)
                logger.info("Synthetic smoke checks passed. Run record: %s", record)
    except (GeoHeatError, OSError) as error:
        logger.error("%s", error)
        return 1
    return 0
