"""Earth Engine graph for the fixed-grid Landsat seasonal comparison."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from geoheat.acquisition.earth_engine import sdk
from geoheat.acquisition.landsat import (
    LANDSAT8,
    QA_PIXEL_REJECT,
    SCALES,
    SURFACE_TEMPERATURE,
    Grid,
    LandsatOptions,
    season_window,
)
from geoheat.config import Settings

NODATA = -9999
COUNT = "valid_observation_count"
PRODUCT_BANDS = [output for output, _, _ in SCALES.values()]


@dataclass(frozen=True)
class AnnualProduct:
    year: int
    count: Any
    median: Any
    scenes: Any
    audit: Any


def prepare_scene(raw: Any) -> Any:
    ee = sdk()
    image = ee.Image(raw)
    thermal = image.select("ST_B10")
    clear = (
        image.select("QA_PIXEL")
        .bitwiseAnd(QA_PIXEL_REJECT)
        .eq(0)
        .And(image.select("QA_RADSAT").eq(0))
        .And(thermal.mask())
        .And(thermal.neq(0))
    )
    scaled = [
        image.select(band).multiply(factor).add(offset).rename(name)
        for band, (name, factor, offset) in SCALES.items()
    ]
    return (
        ee.Image.cat(*scaled)
        .toDouble()
        .updateMask(clear)
        .copyProperties(image, ["system:time_start", "LANDSAT_PRODUCT_ID", "CLOUD_COVER"])
    )


def eligible_scenes(settings: Settings, region: Any, year: int) -> Any:
    ee = sdk()
    start, end = season_window(settings, year)
    return (
        ee.ImageCollection(LANDSAT8)
        .filterBounds(region)
        .filterDate(start.isoformat(), end.isoformat())
        .filter(ee.Filter.eq("PROCESSING_LEVEL", "L2SP"))
        .sort("system:time_start")
    )


def selected_scenes(settings: Settings, options: LandsatOptions, region: Any, year: int) -> Any:
    ee = sdk()
    return (
        eligible_scenes(settings, region, year)
        .filter(ee.Filter.gte("CLOUD_COVER", 0))
        .filter(ee.Filter.lt("CLOUD_COVER", options.scene_cloud_lt))
    )


def _sum(image: Any, region: Any, grid: Grid) -> Any:
    ee = sdk()
    return image.reduceRegion(
        reducer=ee.Reducer.sum().unweighted(),
        geometry=region,
        crs=grid.crs,
        crsTransform=grid.transform,
        maxPixels=20_000_000,
    )


def _valid_indicator(image: Any, region: Any, name: str) -> Any:
    return image.mask().unmask(0, False).gt(0).clip(region).rename(name)


def annual_product(
    settings: Settings, options: LandsatOptions, region: Any, grid: Grid, year: int
) -> AnnualProduct:
    ee = sdk()
    raw = selected_scenes(settings, options, region, year)
    masked = raw.map(prepare_scene)
    fallback = (
        ee.Image.constant([0] * len(PRODUCT_BANDS))
        .rename(PRODUCT_BANDS)
        .toDouble()
        .updateMask(ee.Image.constant(0))
    )
    scenes = masked.merge(ee.ImageCollection.fromImages([fallback]))
    median = scenes.median().clip(region)
    count = scenes.select(SURFACE_TEMPERATURE).count().unmask(0, False).clip(region).rename(COUNT)
    threshold_one = count.gte(1).rename("pixels_at_least_one")
    primary = count.gte(options.primary_min_observations).rename("pixels_at_primary")
    sensitivity = count.gte(options.sensitivity_min_observations).rename("pixels_at_sensitivity")
    footprint = ee.Image.constant(1).rename("pixels_total").clip(region)
    stats = _sum(ee.Image.cat(footprint, threshold_one, primary, sensitivity), region, grid)
    means = (
        median.select(["lst_k", "st_qa_k"])
        .updateMask(primary)
        .reduceRegion(
            reducer=ee.Reducer.mean().unweighted(),
            geometry=region,
            crs=grid.crs,
            crsTransform=grid.transform,
            maxPixels=20_000_000,
        )
    )
    start, _ = season_window(settings, year)

    def scene_audit(item: Any) -> Any:
        image = ee.Image(item)
        acquired = image.date()
        valid = _valid_indicator(image.select(SURFACE_TEMPERATURE), region, "valid_pixels")
        return ee.Dictionary(
            {
                "product_id": image.get("LANDSAT_PRODUCT_ID"),
                "cloud_cover_pct": image.get("CLOUD_COVER"),
                "acquired_utc": acquired.format("yyyy-MM-dd'T'HH:mm:ss'Z'", "UTC"),
                "season_day": acquired.difference(ee.Date(start.isoformat()), "day").floor(),
                "valid_pixels": _sum(valid, region, grid).get("valid_pixels", 0),
            }
        )

    audits = masked.toList(20).map(scene_audit)
    eligible = eligible_scenes(settings, region, year)
    classified = eligible.filter(ee.Filter.gte("CLOUD_COVER", 0))
    cloud_audit = {
        f"cloud_lt_{cutoff}": classified.filter(ee.Filter.lt("CLOUD_COVER", cutoff)).size()
        for cutoff in (5, 10, 20, 30)
    }
    audit = ee.Dictionary(
        {
            "year": year,
            "selected_scene_count": raw.size(),
            "coverage_counts": stats,
            "primary_area_means_k": means,
            "eligible_l2sp_scenes": eligible.size(),
            **cloud_audit,
            "scenes": audits,
        }
    )
    return AnnualProduct(year, count, median, raw, audit)


def common_valid_image(products: Iterable[AnnualProduct], minimum: int, region: Any) -> Any:
    ee = sdk()
    masks = [product.count.gte(minimum).rename("common_valid") for product in products]
    if not masks:
        raise ValueError("Common validity requires at least one year")
    return ee.ImageCollection.fromImages(masks).min().clip(region)


def export_image(product: AnnualProduct, options: LandsatOptions, common: Any, region: Any) -> Any:
    ee = sdk()
    primary = product.median.updateMask(product.count.gte(options.primary_min_observations))
    sensitivity = (
        product.median.select(SURFACE_TEMPERATURE)
        .updateMask(product.count.gte(options.sensitivity_min_observations))
        .rename("lst_k_sensitivity")
    )
    comparable = primary.select(SURFACE_TEMPERATURE).updateMask(common).rename("lst_k_common")
    common_band = common.rename("common_valid_primary")
    return (
        ee.Image.cat(primary, sensitivity, comparable, product.count, common_band)
        .clip(region)
        .toFloat()
        .unmask(NODATA, False)
    )


def split_exports(image: Any) -> dict[str, tuple[Any, list[str]]]:
    lst_k = image.select("lst_k")
    lst_c = lst_k.subtract(273.15).where(lst_k.eq(NODATA), NODATA).toFloat().rename("lst_c")
    return {
        "lst": (
            image.select(["lst_k", "lst_k_sensitivity", "lst_k_common"]).addBands(lst_c),
            ["lst_k", "lst_k_sensitivity", "lst_k_common", "lst_c"],
        ),
        "count": (image.select(COUNT), [COUNT]),
        "uncertainty": (image.select("st_qa_k"), ["st_qa_k"]),
        "quality": (
            image.select("common_valid_primary").addBands(
                image.select("lst_k")
                .neq(NODATA)
                .where(image.select(COUNT).eq(NODATA), NODATA)
                .toFloat()
                .rename("valid_primary")
            ),
            ["common_valid_primary", "valid_primary"],
        ),
    }


def start_drive_export(
    image: Any, year: int, region: Any, grid: Grid, folder: str, *, layer: str | None = None
) -> Any:
    ee = sdk()
    prefix = f"geoheat_landsat8_{year}" + (f"_{layer}" if layer else "")
    task = ee.batch.Export.image.toDrive(
        image=image,
        description=prefix,
        folder=folder,
        fileNamePrefix=prefix,
        region=region,
        crs=grid.crs,
        crsTransform=grid.transform,
        maxPixels=20_000_000,
        fileFormat="GeoTIFF",
        formatOptions={"cloudOptimized": True, "noData": NODATA},
    )
    try:
        task.start()
    except ee.EEException:
        from geoheat.errors import EarthEngineError

        raise EarthEngineError(
            f"Export submission for {prefix} failed. Check project access, quota and task status."
        ) from None
    return task
