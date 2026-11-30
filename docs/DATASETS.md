# Datasets

The machine-readable [registry](../configs/datasets.yaml) records official identifiers, availability, grid sizes, bands, scales, and limitations. Catalog availability is an earliest date and must be followed by a spatial and temporal coverage check.

| Source | Planned use | Constraint |
| --- | --- | --- |
| [Landsat 8 C2 L2](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2) | Consistent historical LST and reflectance | Use L2SP scenes for surface temperature, with valid thermal pixels and quality masking. |
| [Landsat 9 C2 L2](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2) | Supplement recent coverage | Check overlap and comparability before combining sensors. |
| [Dynamic World V1](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) | Land-cover classes | Labels are model predictions. Track coverage and uncertainty. |
| [Sentinel-2 Harmonized SR](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED) | Finer recent spectral context | Available starting in 2017. Early coverage varies geographically. |
| [ERA5-Land Hourly](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_HOURLY) | Meteorological context | Two-meter air temperature comes from a coarse reanalysis grid. |
| [GHSL P2023A Population](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_POP) | Population exposure | Historical epochs are modeled estimates from census inputs. Label 2025 and 2030 as projections. |
| [MOD11A2 v061](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MOD11A2) | Optional day and night LST context | Eight-day composites on a 1 km grid. |
| Historical Bengaluru wards | Geometry and reporting | Authoritative dated boundaries, license, and crosswalk are pending. |

For Landsat, apply the per-band multiplier and offset after handling fill and QA. Store the selected scene IDs, product levels, masks, acquisition timestamps, catalog version and export checksum with each real input. Synthetic input uses a separate data kind and identity.
