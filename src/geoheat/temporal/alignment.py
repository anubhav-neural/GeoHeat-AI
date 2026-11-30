"""Checks for scene-level alignment of observations and time-varying features."""

from datetime import date

from geoheat.config import Settings
from geoheat.errors import ScientificValidationError


def validate_alignment(
    settings: Settings, observation: date, feature: date, *, as_of: date | None = None
) -> None:
    """Check seasonal alignment and an optional prediction cutoff."""
    study = settings.study_area
    for day in (observation, feature):
        if not (
            study.start_year <= day.year <= study.end_year
            and study.season_start <= day.isoformat()[5:] <= study.season_end
        ):
            raise ScientificValidationError(f"{day} is outside the study season or period")
    if abs((observation - feature).days) > settings.preprocessing.temporal_alignment_days:
        raise ScientificValidationError("Observation and feature exceed the alignment window")
    if as_of is not None and feature > as_of:
        raise ScientificValidationError("Feature observations must be available by prediction time")
