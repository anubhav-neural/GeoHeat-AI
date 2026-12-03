# Phase 2B live integration

## Recover the 2026 Colab pilot

Use [the acquisition notebook](../notebooks/01_real_data_acquisition.ipynb) with Python
3.12. Set the run directory to the original audit directory on Drive and leave the mode
as `recover`. Keep `manifest.json` and `annual_quality.csv` together. Run environment
setup and authorization, then recovery, monitoring, consolidation, validation and
visualization. New submission is explicit and refuses to reuse a run directory.
Use the Earth Engine account and project that submitted the tasks. Drive consolidation
requires an authorized Drive API credential with read access to the source files.

### Export identity and duplicate folders

The resolver checks Earth Engine destination URIs for file and folder IDs. For current
runs, export filenames carry a random run token and the exact submission request ID,
so a globally unique matching file can be found even when tasks land in separate,
identically named folders. Multiple candidates require review. The resolver never uses
an unscoped legacy filename as evidence of identity.

The original pilot predates unique export filenames. If Earth Engine returns only
folder links, open the original task destinations and verify each export's Drive file
ID or use the previously recorded trusted SHA-256. Supply a JSON bindings file keyed
by task ID, for example:

```json
{
  "EARTH_ENGINE_TASK_ID": {
    "file_id": "OPERATOR_VERIFIED_DRIVE_FILE_ID",
    "sha256": "OPTIONAL_PREVIOUSLY_VERIFIED_SHA256"
  }
}
```

Omit the optional hash when using a verified file ID without a prior checksum. A hash-only
binding resolves against Drive's reported SHA-256. Use the verified file ID if Drive
omits that field. When several file IDs match the same hash, explicitly choose the
original. If identity is unresolved the notebook stops with the filename and task ID.
The originals remain in their folders. A validated copy and SHA-256 are stored in
`consolidated/`, with source file and folder IDs, Earth Engine destination URIs,
identity basis, and task ID in `consolidation.json`. Existing copies are checked before reuse.

### New runs and selective retries

Use a fresh directory and `MODE = "new"`. Split exports are enabled in the notebook and
are required for the cross-layer checks. The full export plan, serialized graph and request
IDs are persisted before any submission. An uncertain submission can be reconciled by
its unique operation description or replayed with the **same** request ID using
`RESUME_PLANNED`. Use one writer per persisted run. A wait deadline leaves the ledger
and tasks available for another session. Only explicitly selected, server-confirmed failed
task IDs can be retried, with a new request ID and an archived previous attempt. Completed,
ready, running, cancelled and unknown tasks are never selected by failed-task retry.
Legacy completed tasks can be recovered without a recipe. A legacy manifest without its
original graph cannot reproduce a failed export.

### Numerical products and maps

The raster checks preserve masks and use each year's selected-scene count from
`annual_quality.csv` as the maximum permissible count. Coverage uses the observation-count
footprint, including valid zero counts inside the region. Statistics use population standard
deviation and give null summaries for empty masks. A year passes only if all nine checks
pass. In multi-year runs, the common mask is the intersection of all years' primary-valid
pixels, and each year's common LST is checked against that year's primary product.

The notebook produces 300 dpi Celsius LST, observation count, retrieval uncertainty
and primary quality PNGs with projected axes. The PNGs are rendered offline. The optional
Folium overlay defaults to no basemap tiles and may still load Leaflet assets. Add a tile
provider only when its policies allow the intended use.

## User-verified pilot baseline

The original authenticated 2026 Colab run at `ef6df861b22ff92ce521a18ec68968664fb2f30a`
reported four completed tasks, four SHA-256-checked GeoTIFFs, and nine passing pixel checks.
The circular-region grid was EPSG:32643 at 100 m, 402 × 399 cells, with northwest origin
(761400 m E, 1455400 m N). The reported primary mean was 40.1468 °C and sensitivity mean
was 40.1375 °C. Primary LST ranged from 27.5212 to 52.8556 °C with standard deviation
2.6273 °C. The footprint had 126,222 pixels, of which 121,482 were primary-valid and
126,216 sensitivity-valid. Mean observations were 3.4778 and mean thermal retrieval
uncertainty was 2.6578 K. Primary coverage was approximately 96.24%. The automated primary
mean was 0.0210 °C above the preliminary manual mean of 40.1258 °C. There is no acceptance
threshold implied by this comparison. These are user-verified baseline values. Phase 2B
tests use synthetic rasters and mocked service responses.

The executed Colab copy previously checked in under the branch-name directory was
superseded by the production notebook and the pilot summary above. Keep original
execution records, rasters, task manifests, and per-file checksums in the controlled
research workspace. Commit notebook source with cleared outputs.
