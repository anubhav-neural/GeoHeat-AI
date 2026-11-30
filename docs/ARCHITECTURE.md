# Architecture

The `src/geoheat` package uses one validated configuration assembled from the seven YAML files in `configs/`. The CLI validates configuration, runs an offline smoke workflow, or checks Earth Engine access. It emits JSON logs to stderr and returns a nonzero exit status on expected failures.

`acquisition` holds dataset preflight and the Earth Engine adapter. `temporal` checks date alignment, and `evaluation` enforces spatial group and temporal separation. The smoke workflow exercises Rasterio, GeoPandas, and scikit-learn through the same CLI available to developers. Provenance records capture the source, dataset version, checksum, and data kind. Experiment records capture software versions, resolved settings, seed, checks, and the code revision when provided.

The package has extension points for preprocessing, feature engineering, spatial statistics, machine learning, deep learning, model explanation, optimization, and visualization. The API and dashboard packages are reserved for consuming versioned derived artifacts. There is no service to start in Phase 1.
