"""Snap exported rasters to one extent and validate downloaded GeoTIFFs."""

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.crs import CRS

from geoheat.acquisition.landsat import Grid
from geoheat.errors import ScientificValidationError


@dataclass(frozen=True)
class Extent:
    left: int
    bottom: int
    right: int
    top: int
    resolution: int

    @property
    def bounds(self) -> list[int]:
        return [self.left, self.bottom, self.right, self.top]

    @property
    def width(self) -> int:
        return (self.right - self.left) // self.resolution

    @property
    def height(self) -> int:
        return (self.top - self.bottom) // self.resolution


def snapped_extent(bounds: tuple[float, float, float, float], grid: Grid) -> Extent:
    left, bottom, right, top = bounds
    if not all(math.isfinite(v) for v in bounds) or not (left < right and bottom < top):
        raise ScientificValidationError("Expected finite, nonempty region bounds")
    r = grid.resolution_m
    x, y = grid.origin_easting_m, grid.origin_northing_m
    extent = Extent(
        x + r * math.floor((left - x) / r),
        y + r * math.floor((bottom - y) / r),
        x + r * math.ceil((right - x) / r),
        y + r * math.ceil((top - y) / r),
        r,
    )
    if extent.width * extent.height > 20_000_000:
        raise ScientificValidationError("Export exceeds the 20-million-pixel regional limit")
    return extent


def region_extent(geometry: dict[str, Any], grid: Grid) -> Extent:
    frame = gpd.GeoDataFrame.from_features(
        [{"type": "Feature", "properties": {}, "geometry": geometry}], crs=4326
    )
    if not frame.is_valid.all() or frame.geometry.is_empty.any():
        raise ScientificValidationError("Earth Engine returned an invalid region geometry")
    left, bottom, right, top = frame.to_crs(grid.crs).total_bounds
    return snapped_extent((left, bottom, right, top), grid)


def validate_export(
    path: Path, grid: Grid, extent: Extent, bands: list[str], nodata: int
) -> dict[str, object]:
    """Verify the exact raster contract and preserve provider NoData."""
    try:
        with rasterio.open(path) as src:
            expected = (extent.resolution, 0, extent.left, 0, -extent.resolution, extent.top)
            if (
                src.driver != "GTiff"
                or src.crs != CRS.from_string(grid.crs)
                or tuple(src.transform)[:6] != expected
                or (src.width, src.height) != (extent.width, extent.height)
                or src.nodata != nodata
                or src.count != len(bands)
                or any(dtype != "float32" for dtype in src.dtypes)
            ):
                raise ScientificValidationError(
                    f"Unexpected grid, bands, data type or NoData: {path}"
                )
            if any(src.descriptions) and tuple(src.descriptions) != tuple(bands):
                raise ScientificValidationError(f"Unexpected band descriptions: {path}")
            for _, window in src.block_windows(1):
                values = src.read(window=window, masked=True)
                for index, band in enumerate(bands):
                    observed = values[index].compressed()
                    if not np.isfinite(observed).all():
                        raise ScientificValidationError(f"Nonfinite {band} values in {path}")
                    if band == "valid_observation_count" and (
                        np.any(observed < 0) or np.any(observed != np.floor(observed))
                    ):
                        raise ScientificValidationError(f"Invalid observation counts in {path}")
                    if (
                        band in {"valid_primary", "common_valid_primary"}
                        and not np.isin(observed, (0, 1)).all()
                    ):
                        raise ScientificValidationError(f"Nonbinary quality mask in {path}")
                if "lst_k" in bands and "lst_c" in bands:
                    kelvin, celsius = values[bands.index("lst_k")], values[bands.index("lst_c")]
                    if not np.array_equal(kelvin.mask, celsius.mask) or not np.allclose(
                        kelvin.compressed() - 273.15, celsius.compressed(), atol=5e-5
                    ):
                        raise ScientificValidationError(f"LST units or masks differ in {path}")
            return {"width": src.width, "height": src.height, "bands": bands, "nodata": nodata}
    except OSError as error:
        raise ScientificValidationError(f"Cannot read GeoTIFF {path}: {error}") from error


def manifest_grid(run: dict[str, Any]) -> tuple[Grid, Extent]:
    grid_meta = run["grid"]
    resolution, _, origin_x, _, _, origin_y = grid_meta["transform"]
    grid = Grid(grid_meta["crs"], resolution, origin_x, origin_y)
    left, bottom, right, top = run["extent"]["bounds"]
    extent = Extent(left, bottom, right, top, resolution)
    return grid, extent


def validate_downloads(manifest: Path, directory: Path) -> list[dict[str, object]]:
    """Validate and hash all expected, downloaded single-file exports."""
    import json
    from datetime import UTC, datetime

    from geoheat.provenance import DatasetProvenance

    run = json.loads(manifest.read_text(encoding="utf-8"))
    grid, extent = manifest_grid(run)
    if not run["exports"]:
        raise ScientificValidationError("This run has no export tasks")
    results = []
    index = directory / "consolidation.json"
    identities = json.loads(index.read_text(encoding="utf-8")) if index.exists() else None
    for item in run["exports"]:
        name = item["filename"]
        if Path(name).name != name:
            raise ScientificValidationError("Expected an export basename in the manifest")
        path = directory / name
        metadata = validate_export(path, grid, extent, item["bands"], run["nodata"])
        provenance = DatasetProvenance.from_file(
            path,
            dataset_id=run["dataset"],
            dataset_version="Collection 2 Level 2",
            data_kind=run.get("data_kind", "real"),
            source=f"Earth Engine task {item['task_id']}",
            recorded_at=datetime.now(UTC),
        )
        if identities is not None:
            identity = identities.get(item["task_id"], {})
            if identity.get("filename") != name or identity.get("sha256") != provenance.sha256:
                raise ScientificValidationError(
                    f"Consolidated identity or SHA-256 mismatch: {name}"
                )
        results.append(
            {
                "filename": name,
                "metadata": metadata,
                "provenance": provenance.model_dump(mode="json"),
            }
        )
    return results


def interactive_map(path: Path, *, tiles: str | None = None) -> Any:
    """Create a local-rendered Leaflet overlay without embedding Earth Engine credentials."""
    import folium
    from rasterio.transform import array_bounds
    from rasterio.warp import Resampling, calculate_default_transform, reproject

    with rasterio.open(path) as src:
        transform, width, height = calculate_default_transform(
            src.crs,
            "EPSG:3857",
            src.width,
            src.height,
            *src.bounds,
        )
        values = np.full((height, width), np.nan, dtype=np.float32)
        reproject(
            source=src.read(1, masked=True).filled(np.nan),
            destination=values,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=np.nan,
            dst_transform=transform,
            dst_crs="EPSG:3857",
            dst_nodata=np.nan,
            resampling=Resampling.nearest,
        )
    valid = np.isfinite(values)
    if not valid.any():
        raise ScientificValidationError("No primary seasonal LST pixels are available to map")
    celsius = values - 273.15
    low, high = np.percentile(celsius[valid], [2, 98])
    fraction = np.clip((celsius - low) / max(float(high - low), 0.01), 0, 1)
    fraction = np.nan_to_num(fraction)
    pixels = np.stack((fraction, 0.35 * (1 - fraction), 1 - fraction, valid * 0.78), axis=-1)
    from rasterio.warp import transform_bounds

    west, south, east, north = transform_bounds(
        "EPSG:3857", "EPSG:4326", *array_bounds(height, width, transform)
    )
    bounds = [[south, west], [north, east]]
    result = folium.Map(tiles=tiles)
    result.fit_bounds(bounds)
    folium.raster_layers.ImageOverlay(
        pixels,
        bounds=bounds,
        mercator_project=False,
        name=f"Median surface temperature ({low:.1f}–{high:.1f} °C display stretch)",
    ).add_to(result)
    folium.LayerControl().add_to(result)
    return result
