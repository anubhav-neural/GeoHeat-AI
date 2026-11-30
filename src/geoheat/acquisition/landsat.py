"""Landsat 8 Collection 2 constants and local reference operations."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, ValidationError, model_validator

from geoheat.config import Schema, Settings
from geoheat.errors import ConfigurationError, ScientificValidationError

LANDSAT8 = "LANDSAT/LC08/C02/T1_L2"
QA_PIXEL_REJECT = sum(1 << bit for bit in range(6))
SURFACE_TEMPERATURE = "lst_k"
UNCERTAINTY = "st_qa_k"
REFLECTANCE_BANDS = ("red", "nir", "swir1")
SCALES = {
    "ST_B10": (SURFACE_TEMPERATURE, 0.00341802, 149.0),
    "ST_QA": (UNCERTAINTY, 0.01, 0.0),
    "SR_B4": ("red", 0.0000275, -0.2),
    "SR_B5": ("nir", 0.0000275, -0.2),
    "SR_B6": ("swir1", 0.0000275, -0.2),
}


class CircularRegion(Schema):
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)
    radius_m: float = Field(gt=0)


class LandsatOptions(Schema):
    scene_cloud_lt: float = Field(gt=0, le=100)
    primary_min_observations: int = Field(gt=0)
    sensitivity_min_observations: int = Field(gt=0)
    grid_origin_easting_m: int
    grid_origin_northing_m: int
    comparison_region: CircularRegion

    @model_validator(mode="after")
    def check_thresholds(self) -> "LandsatOptions":
        if self.sensitivity_min_observations >= self.primary_min_observations:
            raise ValueError("The sensitivity threshold must be lower than the primary threshold")
        return self


@dataclass(frozen=True)
class Grid:
    crs: str
    resolution_m: int
    origin_easting_m: int
    origin_northing_m: int

    @property
    def transform(self) -> list[int]:
        return [
            self.resolution_m,
            0,
            self.origin_easting_m,
            0,
            -self.resolution_m,
            self.origin_northing_m,
        ]

    @classmethod
    def from_settings(cls, settings: Settings, options: LandsatOptions) -> "Grid":
        area = settings.study_area
        if area.crs != "EPSG:32643" or area.analytical_resolution_m != 100:
            raise ConfigurationError("The Phase 2 comparison grid requires EPSG:32643 at 100 m")
        if set(settings.preprocessing.mask_landsat_qa_pixel_bits) != set(range(6)):
            raise ConfigurationError("The Phase 2 Landsat mask requires QA_PIXEL bits 0–5")
        return cls(
            area.crs,
            area.analytical_resolution_m,
            options.grid_origin_easting_m,
            options.grid_origin_northing_m,
        )


def load_options(path: Path) -> LandsatOptions:
    try:
        return LandsatOptions.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, ValueError, yaml.YAMLError, ValidationError) as error:
        raise ConfigurationError(f"Invalid Landsat options in {path}: {error}") from error


def season_window(settings: Settings, year: int) -> tuple[date, date]:
    from datetime import timedelta

    study = settings.study_area
    if not study.start_year <= year <= study.end_year:
        raise ScientificValidationError(f"{year} is outside the study period")
    return (
        date.fromisoformat(f"{year}-{study.season_start}"),
        date.fromisoformat(f"{year}-{study.season_end}") + timedelta(days=1),
    )


def qa_clear(qa_pixel: NDArray[np.integer], qa_radsat: NDArray[np.integer]) -> NDArray[np.bool_]:
    return np.asarray((qa_pixel & QA_PIXEL_REJECT == 0) & (qa_radsat == 0), dtype=np.bool_)


def scale_band(name: str, values: NDArray[np.number]) -> NDArray[np.float64]:
    _, factor, offset = SCALES[name]
    return values.astype(np.float64) * factor + offset


def local_composite(
    stack: NDArray[np.float64], minimum: int
) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Reference composite over scene axis. NaN represents a masked observation."""
    if stack.ndim < 2 or minimum < 1:
        raise ScientificValidationError("Expected a scene stack and a positive observation cutoff")
    counts = np.isfinite(stack).sum(axis=0, dtype=np.int64)
    usable = counts >= minimum
    median = np.full(counts.shape, np.nan)
    median[usable] = np.nanmedian(
        np.where(np.isfinite(stack[:, usable]), stack[:, usable], np.nan), axis=0
    )
    return median, counts


def common_valid(counts: Sequence[NDArray[np.int64]], minimum: int) -> NDArray[np.bool_]:
    if not counts or minimum < 1:
        raise ScientificValidationError("Common validity requires years and a positive cutoff")
    return np.asarray(np.logical_and.reduce([count >= minimum for count in counts]), dtype=np.bool_)
