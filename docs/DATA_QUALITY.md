# Data quality

## Sensor and QA

Use [Landsat 8 Collection 2 Tier 1 Level 2](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2)
throughout 2016–2026. Use Landsat 9 as supplementary evidence. The [official Earth Engine catalog source](https://github.com/google/earthengine-catalog/blob/main/catalog/LANDSAT/templates/LC08_C02_L2.libsonnet)
confirms reflectance `DN × 0.0000275 − 0.2`, temperature `ST_B10 × 0.00341802 + 149`
in K, and uncertainty `ST_QA × 0.01` in K. Celsius is Kelvin minus 273.15.
Reject QA_PIXEL bits 0–5 for fill, dilated cloud, high-confidence cirrus, cloud, cloud
shadow and snow. Water bit 7 alone leaves a pixel eligible. Require QA_RADSAT equal to
zero. This conservative rule may remove pixels flagged for a reflective band or terrain
occlusion even if the thermal value itself is present. Retain the source thermal mask.
The seasonal median of scene ST_QA is a diagnostic summary of per-scene uncertainty.
It does not quantify uncertainty in the seasonal median estimator.

## Scene and pixel quality

Filter L2SP products and use a provisional strict cloud cutoff below 30%, retaining
availability comparisons at 5%, 10%, 20%, and 30%. Scene cloud cover describes a
larger footprint than the study region. Report the proportion of region pixel centers
with valid local thermal data for each scene. Report UTC acquisition dates, seasonal day
range and median, and clear-sky bias. Overlapping scenes acquired on the same day can
contribute separately. Evaluate day mosaics and sampling sensitivity before final inference.

Use March 1–May 31 seasonal medians. Require at least three valid observations everywhere
for the primary product and retain the two-observation sensitivity product. Pixels with
no passing observations carry zero counts inside the footprint and missing temperature.
Use a common-valid mask across the selected years and disclose any selection effects
from requiring the intersection. A pilot mask covers only the pilot's selected years.

## Alignment

Reproject the boundary to EPSG:32643 and snap its bounding rectangle outward to the fixed
100 m north-up grid with an origin at zero easting and northing. Every year uses the same
snapped rectangle and export transform. Earth Engine nearest-neighbor reprojection retains
mask and categorical assignments. Run interpolation and aggregation sensitivity separately
if needed. The 30 m distributed Landsat product and display scale do not imply independent
thermal measurements at 30 m. Temperature, uncertainty and QA preserve explicit `-9999`
GeoTIFF NoData outside support and outside the footprint. The raster checks use the
downloaded files and do not infer success from task submission.

## Supporting data and reference region

The pipeline reports geographically intersecting collection entries and their first and
last timestamps per season. These counts do not establish usable pixel coverage. Catalog
resolution, bands, and restrictions are recorded in the dataset registry.

- Dynamic World depends on scene coverage, QA and model confidence.
- Sentinel-2 SR is unavailable for 2016, and initial Level-2A coverage varies geographically.
- ERA5-Land is coarse meteorological context. Two-meter air temperature and satellite
  surface temperature are distinct. Align reanalysis timestamps to acquisition time.
- GHSL is supplied in dated epochs. Historical layers are modeled estimates and the
  2025 and 2030 layers are projections. A matching policy remains open.
- Landsat 9 is a later supplementary L2SP source. Check cross-sensor biases.
- MOD11A2 is optional coarse, eight-day day/night context and cannot replace the
  spatial support or acquisition timing of Landsat.

A rural reference remains an open decision. Identify stable nonurban sites outside the
historical urban footprint using land-cover history, comparable elevation and terrain,
and consistent seasonal support. Define inclusion rules before viewing temperature
differences. Compare same-scene urban and rural observations using comparable validity
and report sensitivity to reference selection. Seasonal surface temperature differences
alone do not establish urban heat island intensity or causal cooling effects.
