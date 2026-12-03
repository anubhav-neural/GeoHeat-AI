# Data acquisition

## Region and authorization

Use Python 3.12 and install the optional Earth Engine dependency with
`python -m pip install -e '.[earthengine]'`. The registered noncommercial project is
`geoheat-ai-research`. Use an authorized Google account in Colab. The cloud workspace
could not reach the Earth Engine endpoint. Authentication and runtime checks here used
offline mocks.

The preliminary region is a 20 km Earth Engine buffer at 77.5946° E, 12.9716° N.
The administrative study requires one verified 2015 BBMP ward vintage for all years.
Source access was attempted against the CivicDataLab CKAN package and API, a BBMP municipal
endpoint, and OpenCity's CKAN search. The cloud proxy denied them with HTTP 403, so no
download, licensing, publisher, vintage, CRS, ward schema, geometry or feature count was
verified. No geometry from those sources has been adopted.

From a network with catalog access, run `python scripts/acquire_bbmp.py` to inspect CKAN
metadata. Confirm the license, publisher, documented year, resource ID, ward identifier and
feature count against the source. Then download and validate the identified resource.

```bash
python scripts/acquire_bbmp.py \
  --resource-id CKAN_RESOURCE_ID --filename ORIGINAL.geojson \
  --ward-id ID_COLUMN --expected-count VERIFIED_COUNT \
  --vintage-evidence 'Publisher citation identifying the 2015 vintage'
```

The downloader retains source bytes and metadata, validates the CRS and unique ward IDs,
checks polygon validity and extent, and writes WGS84 wards, a city union and SHA-256
provenance. The topology report uses EPSG:32643 for overlapping area with multiplicity,
duplicate geometries, disconnected components and enclosed voids. An independent city
outline is required to detect uncovered exterior areas or decide whether a void is an
intentional exclusion. GeoJSON without a CRS field is read with its WGS84 convention.

## Pilot and complete acquisition

Open [01_real_data_acquisition.ipynb](../notebooks/01_real_data_acquisition.ipynb) in a
Python 3.12 Colab runtime. Run all cells and authorize Earth Engine and Drive. The default
pilot processes 2026 and submits four single-file GeoTIFF tasks. For an approved administrative
region, set `BOUNDARY_MANIFEST` to the downloaded manifest, with its verified
`validated-wards.geojson` alongside. Once the pilot is validated, set `RUN_FULL_STUDY` to
`True` to request all eleven years. For Community quota constraints, run selected years
with the CLI or reduce concurrent export work. If the notebook's wait expires, rerun the
wait cell to avoid duplicate submissions.

```bash
python -m geoheat.acquisition.pipeline --project geoheat-ai-research --authenticate \
  --preliminary-circle --year 2026 --output-dir runs/landsat-pilot \
  --drive-folder GeoHeat-Pilot --split-exports
```

Repeat `--year` to audit selected seasons or omit it for the complete study. Use
`--include-modis` for optional MOD11A2 availability. Set a fresh output directory and unique
Drive folder. Read requests have a 60-second SDK deadline and up to three total attempts
on rate limits or transient errors. Permanent authentication and permission failures
abort. Each annual audit rejects more than 20 selected scenes and a snapped export extent
above 20 million pixels. Submission is separate from read retries. Check Earth Engine
task state after a submission error.

The manifest records selected years, dataset metadata, grid dimensions, output band
contracts, source provenance and submitted task IDs. Reports include the study footprint,
scene manifest CSV, annual availability CSV, annual quality CSV, and annual supporting
dataset JSONs. Split GeoTIFF tasks deliver LST K/°C and sensitivity/common variants,
observation count, thermal uncertainty and quality masks. The notebook waits for
completed single-file tasks, validates CRS, affine, dimensions, bands, dtype and NoData,
and writes hashes and an interactive map. Tasks and GeoTIFFs still require live validation
in an authorized runtime.

For the resumable notebook, legacy pilot recovery, duplicate Drive folders and Phase 2B
validation, see [live integration](LIVE_INTEGRATION.md).
