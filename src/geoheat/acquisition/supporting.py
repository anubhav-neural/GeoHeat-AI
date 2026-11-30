"""Seasonal availability audit for supporting Earth Engine collections."""

from typing import Any

from geoheat.acquisition.earth_engine import sdk
from geoheat.acquisition.landsat import season_window
from geoheat.config import Settings

SUPPORTING = ("dynamic_world", "sentinel2", "era5_land", "ghsl_population", "landsat9")


def availability(settings: Settings, region: Any, year: int, *, include_modis: bool = False) -> Any:
    """Return server-side collection counts, never infer local pixel coverage from counts."""
    ee = sdk()
    start, end = season_window(settings, year)
    report: dict[str, object] = {"year": year}
    for key in (*SUPPORTING, "modis") if include_modis else SUPPORTING:
        dataset = settings.datasets[key]
        collection = ee.ImageCollection(dataset.dataset_id).filterBounds(region)
        if key == "ghsl_population":
            epochs: dict[str, str] = {
                str(epoch): "projection"
                if epoch in dataset.projected_epochs
                else "modeled_estimate"
                for epoch in dataset.epochs
            }
            report[key] = {
                "exact_study_year_epoch": epochs.get(str(year)),
                "catalog_candidates": epochs,
                "published_epoch_times_ms": collection.aggregate_array("system:time_start").sort(),
            }
        else:
            seasonal = collection.filterDate(start.isoformat(), end.isoformat())
            if key == "landsat9":
                seasonal = seasonal.filter(ee.Filter.eq("PROCESSING_LEVEL", "L2SP"))
            report[key] = {
                "scene_count": seasonal.size(),
                "first_timestamp_ms": seasonal.aggregate_min("system:time_start"),
                "last_timestamp_ms": seasonal.aggregate_max("system:time_start"),
            }
    return ee.Dictionary(report)
