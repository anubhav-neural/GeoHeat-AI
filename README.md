# GeoHeat-AI

GeoHeat-AI is an explainable machine learning and spatial optimization framework for studying urban heat islands and evaluating heat mitigation scenarios. Phase 1 establishes the research configuration, dataset registry, validation tools, and experiment records.

The default study covers Bengaluru, India, for March 1 through May 31 of each year from 2016 to 2026. Analysis uses a 100 m grid in EPSG:32643. The 30 m visualization grid is for display. Landsat thermal observations have approximately 100 m native support and represent land surface temperature. Near-surface air temperature enters the study as a separate meteorological variable.

## Quick start

Use Python 3.12. From the repository root, create and activate a virtual environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install
make check
geoheat smoke --code-revision "$(git rev-parse HEAD)"
```

Run from the repository root. The smoke command checks synthetic raster I/O, vector reprojection, and regression. It writes a labeled JSON run record to `runs/`. Set `--config-dir` before the subcommand to use a different configuration directory.

```bash
docker compose build
docker compose run --rm geoheat
```

Use Docker with BuildKit and Compose v2. The default command validates the configuration. For builds behind a TLS proxy, see the [trusted CA setup](docs/REPRODUCIBILITY.md#container-builds-behind-a-managed-tls-proxy).

## Earth Engine

Install the optional integration with `python -m pip install -e '.[earthengine]'`. Set `GEOHEAT_EE_PROJECT` to a registered Google Cloud project with the Earth Engine API enabled. Use `geoheat ee-init` to verify existing Google credentials, or `geoheat ee-init --authenticate` to start Google's authentication flow. Keep local credentials and datasets outside version control.

## Research documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Dataset registry and source notes](docs/DATASETS.md)
- [Methodology](docs/METHODOLOGY.md)
- [Reproducibility](docs/REPRODUCIBILITY.md)
- [Scientific limitations](docs/SCIENTIFIC_LIMITATIONS.md)
- [Roadmap and open decisions](docs/ROADMAP.md)
- [Research questions](research/RESEARCH_QUESTIONS.md)
- [Experiment protocol](research/EXPERIMENT_PROTOCOL.md)

## Phase 2 Landsat pipeline

For preliminary evidence, boundary verification, scientific safeguards and Colab execution, see the [Phase 2 guide](docs/PHASE_2.md) and the [Landsat notebook](notebooks/01_real_data_acquisition.ipynb).

[Preliminary Landsat 8 audit](reports/preliminary_audit/README.md)
