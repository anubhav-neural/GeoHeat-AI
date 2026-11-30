import shutil
from datetime import date
from pathlib import Path

import pytest

from geoheat.acquisition.registry import population_evidence, require_available
from geoheat.config import Settings, load_settings
from geoheat.errors import ConfigurationError, ScientificValidationError
from geoheat.evaluation.holdout import SplitSample, validate_holdout
from geoheat.temporal.alignment import validate_alignment


def test_defaults_and_registry(settings: Settings) -> None:
    area = settings.study_area
    assert (area.city, area.start_year, area.end_year) == ("Bengaluru", 2016, 2026)
    assert (area.crs, area.analytical_resolution_m, area.visualization_resolution_m) == (
        "EPSG:32643",
        100,
        30,
    )
    assert settings.experiments.seeds == [42, 123, 2026]
    landsat = require_available(settings.datasets, "landsat8", date(2016, 3, 1))
    assert landsat.scaling["ST_B10"].factor == pytest.approx(0.00341802)
    assert landsat.scaling["ST_B10"].offset == pytest.approx(149.0)
    assert settings.datasets["modis"].optional
    pop = settings.datasets["ghsl_population"]
    assert population_evidence(pop, 2020) == "modeled_estimate"
    assert population_evidence(pop, 2025) == "projection"
    with pytest.raises(ScientificValidationError, match="No population epoch"):
        population_evidence(pop, 2016)


@pytest.mark.parametrize(
    ("key", "when", "error"),
    [
        ("sentinel2", date(2016, 3, 1), "unavailable for 2016"),
        ("landsat9", date(2016, 3, 1), "unavailable on"),
        ("ward_boundaries", date(2016, 3, 1), "no approved source"),
        ("unknown", date(2016, 3, 1), "Unknown dataset"),
        ("ghsl_population", date(2026, 3, 1), "no epoch"),
    ],
)
def test_dataset_preflight(settings: Settings, key: str, when: date, error: str) -> None:
    with pytest.raises(ScientificValidationError, match=error):
        require_available(settings.datasets, key, when)


@pytest.mark.parametrize(
    ("filename", "original", "replacement", "error"),
    [
        ("study_area", "EPSG:32643", "EPSG:4326", "projected in meters"),
        ("study_area", "EPSG:32643", "NOT_A_CRS", "Invalid study date or CRS"),
        ("study_area", "100", "30", "finer than native thermal support"),
        ("study_area", "2026", "2015", "chronological"),
        ("study_area", "05-31", "05-32", "Invalid study date or CRS"),
        ("preprocessing", "landsat8", "landsat9", "Input should be 'landsat8'"),
        (
            "preprocessing",
            "land_surface_temperature",
            "air_temperature",
            "land_surface_temperature",
        ),
        ("experiments", "42, 123, 2026", "42, 42", "must be unique"),
        ("optimization", "modeled_scenario", "proven_cooling", "modeled_scenario"),
        ("datasets", "SR_B4: {", "X: {", "declared bands"),
        ("datasets", "projected_epochs: [2025, 2030]", "projected_epochs: [2035]", "subset"),
    ],
)
def test_invalid_configs(
    config_dir: Path, tmp_path: Path, filename: str, original: str, replacement: str, error: str
) -> None:
    shutil.copytree(config_dir, tmp_path, dirs_exist_ok=True)
    file = tmp_path / f"{filename}.yaml"
    file.write_text(file.read_text().replace(original, replacement), encoding="utf-8")
    with pytest.raises(ConfigurationError, match=error):
        load_settings(tmp_path)


def test_missing_and_invalid_yaml(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="Cannot read"):
        load_settings(tmp_path)
    (tmp_path / "study_area.yaml").write_text("city: [", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Cannot read"):
        load_settings(tmp_path)


def test_temporal_alignment(settings: Settings) -> None:
    observed = date(2016, 3, 1)
    validate_alignment(settings, observed, date(2016, 3, 9))
    validate_alignment(settings, observed, observed, as_of=observed)
    with pytest.raises(ScientificValidationError, match="prediction time"):
        validate_alignment(settings, observed, date(2016, 3, 2), as_of=observed)
    with pytest.raises(ScientificValidationError, match="alignment window"):
        validate_alignment(settings, observed, date(2026, 3, 1))
    with pytest.raises(ScientificValidationError, match="outside"):
        validate_alignment(settings, observed, date(2016, 2, 29))


def test_holdout() -> None:
    train = [SplitSample("A", date(2016, 3, 1))]
    validate_holdout(train, [SplitSample("B", date(2017, 3, 1))])
    with pytest.raises(ScientificValidationError, match="spatial groups overlap"):
        validate_holdout(train, [SplitSample("A", date(2017, 3, 1))])
    with pytest.raises(ScientificValidationError, match="strictly after"):
        validate_holdout(train, [SplitSample("B", date(2016, 3, 1))])
    with pytest.raises(ScientificValidationError, match="both contain"):
        validate_holdout(train, [])
    with pytest.raises(ScientificValidationError, match="must have a spatial group"):
        validate_holdout(train, [SplitSample("", date(2017, 3, 1))])
