"""Lookup and acquisition preflight for catalog and local dataset sources."""

from datetime import date

from geoheat.config import Dataset
from geoheat.errors import ScientificValidationError


def require_available(datasets: dict[str, Dataset], key: str, when: date) -> Dataset:
    """Check catalog metadata before constructing a request."""
    dataset = datasets.get(key)
    if dataset is None:
        raise ScientificValidationError(f"Unknown dataset: {key}")
    if dataset.status != "available":
        raise ScientificValidationError(f"{key} has no approved source")
    if key == "sentinel2" and when.year <= 2016:
        raise ScientificValidationError("Sentinel-2 SR is unavailable for 2016")
    if dataset.available_from is None or when < dataset.available_from:
        raise ScientificValidationError(f"{key} is unavailable on {when}")
    if dataset.epochs and when.year not in dataset.epochs:
        raise ScientificValidationError(f"{key} has no epoch for {when.year}")
    return dataset


def population_evidence(dataset: Dataset, year: int) -> str:
    """Label population epochs using registry metadata."""
    if year not in dataset.epochs:
        raise ScientificValidationError(f"No population epoch for {year}")
    return "projection" if year in dataset.projected_epochs else "modeled_estimate"
