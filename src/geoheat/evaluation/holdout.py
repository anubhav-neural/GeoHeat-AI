"""Validation for spatially independent, forward-in-time evaluation."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from geoheat.errors import ScientificValidationError


@dataclass(frozen=True)
class SplitSample:
    spatial_group: str
    observed_on: date


def validate_holdout(train: Iterable[SplitSample], test: Iterable[SplitSample]) -> None:
    """Reject overlapping spatial groups and require test dates to follow training dates."""
    train_rows, test_rows = tuple(train), tuple(test)
    if not train_rows or not test_rows:
        raise ScientificValidationError("Training and test partitions must both contain samples")
    if any(not row.spatial_group.strip() for row in (*train_rows, *test_rows)):
        raise ScientificValidationError("Every sample must have a spatial group")
    if {row.spatial_group for row in train_rows} & {row.spatial_group for row in test_rows}:
        raise ScientificValidationError("Training and test spatial groups overlap")
    if max(row.observed_on for row in train_rows) >= min(row.observed_on for row in test_rows):
        raise ScientificValidationError("Test observations must occur strictly after training")
