# Phase 2 real-data integration

## Preliminary evidence supplied by the researcher

These figures were reported from a Colab Earth Engine run for the circular preliminary region centered at longitude 77.5946 and latitude 12.9716 with a 20 km radius. The period is March–May for each year from 2016 through 2026. The collection is Landsat 8 Collection 2 Tier 1 Level 2.

| Reported measure | Reported result |
| --- | --- |
| Total thermal scenes | 62 |
| Scene cloud cover strictly below 5%, 10%, 20%, 30% | 32, 41, 47, 54 respectively |
| Coverage with at least one valid thermal observation | 100% in all 11 years |
| Coverage with at least three valid observations | Above 95% in 10 of 11 years |
| Lowest three-observation coverage | 94.9719% in 2021 |

The researcher reported that the 2026 scene audit showed scene-wide cloud cover alone was an unreliable indicator of valid local thermal pixels. The four referenced CSVs were unavailable in the workspace. No source rows, per-file hashes, agreement tolerances or exact coverage denominator were independently verified. The figures above describe only the circular region. A 2015 administrative-boundary run will have its own coverage and selection statistics. The rules and region geometry used in the preliminary audit must be recovered before attempting exact reproduction.

### Validate the source CSVs

Once available, run the following from the repository root. The four logical schemas and default column names are explicit. Pass `--column-map` with a JSON object keyed by audit kind to map each canonical field to the actual header. Validation never modifies the source bytes.

```bash
python scripts/validate_landsat_audits.py \
  --scene-cloud /path/to/scene-cloud.csv \
  --threshold-summary /path/to/thresholds.csv \
  --annual-coverage /path/to/annual.csv \
  --scene-local /path/to/scene-local.csv \
  --output-dir data/preliminary-audit
```

| Audit kind | Canonical columns |
| --- | --- |
| `scene_cloud` | `scene_id`, `acquired_date` (ISO date), `cloud_cover_pct` |
| `threshold_summary` | `cloud_lt_pct`, `scene_count` |
| `annual_coverage` | `year`, `coverage_ge_1_pct`, `coverage_ge_3_pct` |
| `scene_local` | `scene_id`, `cloud_cover_pct`, `local_valid_pct` |

Each accepted file is copied byte-for-byte to the run directory. The manifest records SHA-256 hashes, input row counts, source labels, the preliminary scope and cross-check warnings. Exit 2 means files were preserved with cross-check warnings. Exit 1 indicates input or I/O failure.

## Fixed 2015 BBMP boundary

The [candidate CKAN package](https://ndp.ckan.civicdatalab.in/dataset/bbmp-ward-information) and its API could not be verified from the cloud workspace because requests returned HTTP 403 or the proxy refused the connection. Its resource URL, license, publisher, 2015 vintage, source CRS, ward ID schema, geometry validity and feature count remain unverified. No boundary file was downloaded or substituted.

Run `python scripts/acquire_bbmp.py` from a network with catalog access. Verify the license and publisher in the returned metadata, select the resource explicitly identified as the 2015 vintage, and independently confirm the ward count and ID field. Then run the command below with the confirmed metadata.

```bash
python scripts/acquire_bbmp.py \
  --resource-id CKAN_RESOURCE_ID --filename ORIGINAL_FILE.geojson \
  --ward-id ID_COLUMN --expected-count CONFIRMED_COUNT \
  --vintage-evidence 'Publisher citation identifying the 2015 vintage'
```

The script retains the source bytes, verifies the CRS, unique ward IDs, nonempty valid polygon geometry, Bengaluru extent and expected count, and writes an EPSG:4326 GeoJSON and a provenance manifest. GeoJSON coordinates are interpreted according to its declared CRS or the format’s WGS84 default. The pipeline verifies the validated geometry checksum and unions the same ward vintage for every year. These geometries represent historical administrative units.

## Landsat processing and outputs

- Filter the Landsat 8 collection to the fixed footprint, March 1 through May 31 inclusive, and L2SP. Exclude missing and negative scene cloud metadata. Apply the provisional scene cutoff `CLOUD_COVER < 30`; the local audit reports valid thermal coverage independently of that filter.
- Mask any set QA_PIXEL bit 0–5 (fill, dilated cloud, cirrus, cloud, shadow, snow) and any nonzero QA_RADSAT flag. Respect the source thermal mask and zero fill. The screening is deliberately conservative and can exclude additional pixels beyond saturated thermal observations.
- Convert `ST_B10` with scale 0.00341802 and offset 149.0 K. Reflectance uses scale 0.0000275 and offset −0.2. Extract `ST_QA` at 0.01 K per DN. A seasonal median of scene-level uncertainty values is a quality summary. Computing uncertainty of a seasonal estimator requires a separate error model.
- Use the north-up EPSG:32643 grid with transform `[100, 0, 0, 0, -100, 0]`, aligned to zero easting and northing. Earth Engine uses its default nearest-neighbor reprojection and provider image pyramids for source values on this grid. Coverage counts use pixel centers within the footprint. Approximately 100 m native Landsat thermal support still limits inference even when the provider stores values on a finer grid.
- Export an annual seasonal median for three valid observations per pixel, a two-observation LST sensitivity layer, the three-observation LST on the intersection of valid pixels across all years, per-pixel valid thermal counts and a primary common-valid mask. Counts are per selected scene, so overlapping scenes from the same day can contribute separately. Counts are zero inside the footprint when no observation passes QA. Temperature remains missing in those pixels. The GeoTIFF uses float32 and `-9999` NoData.
- Audit selected scene IDs, UTC dates, scene cloud cover, local valid pixels and annual observation-count coverage. Compare the earliest, median and latest acquisition day relative to each season's start. The interannual range of median acquisition days is a diagnostic. Inspect date distributions, overpass time and meteorological context before comparing years. Quantify the area excluded by the common-valid mask before interpreting differences.

The thresholds are provisional and should be evaluated for Bengaluru against coverage, temporal representativeness and sensitivity. The pipeline records task submission IDs. Earth Engine task status and inspection of the downloaded GeoTIFFs are needed to confirm completed exports.

## Supporting datasets

The availability report counts geographically intersecting collection entries per season. Pixel-level usable coverage, alignment and quality must be evaluated separately.

| Collection | Interpretation |
| --- | --- |
| Dynamic World V1 | Landsat-period dates can be queried but local usable coverage depends on Sentinel-2 source scenes, cloud masks and classification confidence. |
| Sentinel-2 SR Harmonized | No 2016 data. Early Level-2A geographic coverage may be incomplete. Align observations by date before use. |
| ERA5-Land Hourly | Coarse modeled meteorological context. Align observation timestamps in UTC, and keep 2 m air temperature distinct from land surface temperature. |
| GHSL Population | Report published epoch times and whether the study year has an exact catalog epoch. Historical epochs are modeled estimates and 2025/2030 are projections. A temporal matching or interpolation rule remains a research decision. |
| Landsat 9 | Recent supplementary L2SP entries only. Assess overlap, QA and cross-sensor comparability before pooling. |

## Surface urban heat island reference

Use a fixed set of candidate rural reference zones outside the historical urban footprint and inside a preregistered Bengaluru regional envelope. Screen for stable nonurban land cover over all years, exclude water and periurban development, and consider elevation, terrain and agricultural seasonality. Finalize distance, elevation tolerance and land-cover criteria without inspecting year-specific LST differences. Evaluate urban and rural pixels from the same scenes on the aligned grid, with comparable dates and coverage and sufficient common support. Report the difference in surface temperature with reference-zone and coverage sensitivity analyses. A rural reference geometry, thresholds and land-cover stability evidence remain open, so this phase does not calculate a surface urban heat island intensity.

## Colab execution

Open [phase_02_landsat.ipynb](../notebooks/phase_02_landsat.ipynb) in a Python 3.12 Colab runtime. Use the published Phase 2 branch when available, or upload a ZIP of this checkout when prompted. Run all cells and authorize Earth Engine with the account that can access `geoheat-ai-research`. The default is a circular audit and annual Drive export. To use the historical wards, upload the validated GeoJSON and its sibling manifest, and set `BOUNDARY_MANIFEST` to the manifest path before running the notebook. The final cell downloads the annual audit JSONs and export task IDs. Check the Earth Engine Tasks tab and then download the completed GeoTIFFs from Drive.

The documented CLI equivalent is:

```bash
python -m pip install -e '.[earthengine]'
python -m geoheat.acquisition.pipeline --project geoheat-ai-research --authenticate \
  --preliminary-circle --output-dir runs/landsat-circle --drive-folder GeoHeat-AI
```
