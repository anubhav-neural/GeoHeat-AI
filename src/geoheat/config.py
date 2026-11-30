"""Typed configuration for the research workflow."""

from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    ValidationError,
    model_validator,
)
from pyproj import CRS
from pyproj.exceptions import CRSError

from geoheat.errors import ConfigurationError

Positive = Annotated[int, Field(gt=0)]
Year = Annotated[int, Field(ge=1900, le=2100)]
SeasonDay = Annotated[str, StringConstraints(pattern=r"^[0-9]{2}-[0-9]{2}$")]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class StudyArea(Schema):
    city: str
    country: str
    start_year: Year
    end_year: Year
    season_start: SeasonDay
    season_end: SeasonDay
    analytical_resolution_m: Positive
    visualization_resolution_m: Positive
    crs: str

    @model_validator(mode="after")
    def validate_domain(self) -> "StudyArea":
        try:
            start = date.fromisoformat(f"2001-{self.season_start}")
            end = date.fromisoformat(f"2001-{self.season_end}")
            crs = CRS.from_user_input(self.crs)
        except (ValueError, CRSError) as error:
            raise ValueError(f"Invalid study date or CRS: {error}") from error
        if self.start_year > self.end_year or start > end:
            raise ValueError("Study years and same-year season must be chronological")
        if not crs.is_projected or any(axis.unit_conversion_factor != 1 for axis in crs.axis_info):
            raise ValueError("The analytical CRS must be projected in meters")
        return self


class Scale(Schema):
    factor: float
    offset: float
    units: str


class Dataset(Schema):
    dataset_id: str | None
    source_url: HttpUrl | None
    available_from: date | None
    resolution_m: dict[str, Positive]
    bands: list[str]
    scaling: dict[str, Scale]
    purpose: str
    limitations: str
    epochs: list[Year] = Field(default_factory=list)
    projected_epochs: list[Year] = Field(default_factory=list)
    optional: bool = False
    status: Literal["available", "pending_source"] = "available"

    @model_validator(mode="after")
    def validate_metadata(self) -> "Dataset":
        if self.status == "available" and not all(
            (self.dataset_id, self.source_url, self.available_from, self.resolution_m)
        ):
            raise ValueError("Available datasets require identity, URL, date and resolution")
        if not self.scaling.keys() <= set(self.bands):
            raise ValueError("Scaling entries must refer to declared bands")
        if not set(self.projected_epochs) <= set(self.epochs):
            raise ValueError("Projected epochs must be a subset of listed epochs")
        return self


class Preprocessing(Schema):
    target_variable: Literal["land_surface_temperature"]
    primary_sensor: Literal["landsat8"]
    thermal_native_resolution_m: Literal[100]
    thermal_delivery_grid_m: Literal[30]
    mask_landsat_qa_pixel_bits: list[Annotated[int, Field(ge=0, le=15)]] = Field(min_length=1)
    temporal_alignment_days: Annotated[int, Field(ge=0)]


class Features(Schema):
    features: list[str] = Field(min_length=1)


class Models(Schema):
    baseline: Literal["linear_regression"]


class Experiments(Schema):
    seeds: list[Annotated[int, Field(ge=0, lt=2**32)]] = Field(min_length=1)
    split: Literal["spatial_temporal_holdout"]

    @model_validator(mode="after")
    def unique_seeds(self) -> "Experiments":
        if len(self.seeds) != len(set(self.seeds)):
            raise ValueError("Experiment seeds must be unique")
        return self


class Optimization(Schema):
    budget: Annotated[float, Field(ge=0)] | None
    effect_evidence: Literal["modeled_scenario"]


class Settings(Schema):
    study_area: StudyArea
    datasets: dict[str, Dataset]
    preprocessing: Preprocessing
    features: Features
    models: Models
    experiments: Experiments
    optimization: Optimization

    @model_validator(mode="after")
    def validate_thermal_support(self) -> "Settings":
        landsat = self.datasets.get("landsat8")
        if landsat is None or landsat.dataset_id != "LANDSAT/LC08/C02/T1_L2":
            raise ValueError("The primary Landsat 8 collection is required")
        if self.study_area.analytical_resolution_m < self.preprocessing.thermal_native_resolution_m:
            raise ValueError("The analytical grid cannot be finer than native thermal support")
        return self


def load_settings(directory: Path) -> Settings:
    """Read each YAML file and validate the assembled configuration."""
    documents: dict[str, object] = {}
    for name in Settings.model_fields:
        path = directory / f"{name}.yaml"
        try:
            documents[name] = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as error:
            raise ConfigurationError(f"Cannot read {path}: {error}") from error
    try:
        return Settings.model_validate(documents)
    except ValidationError as error:
        raise ConfigurationError(f"Invalid configuration in {directory}: {error}") from error
