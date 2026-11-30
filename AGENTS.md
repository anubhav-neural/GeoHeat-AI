# Working in GeoHeat-AI

- Use Python 3.12 and the existing checkout. Set `PYTHON` when using a dedicated environment.
- Run `make check` before submitting changes.
- Keep credentials, local data and run artifacts out of Git.
- Label all fixtures, inputs and outputs as real or synthetic. Preserve dataset versions, dates, processing parameters and checksums.
- Keep the research assumptions in `configs/` and document changes in `docs/METHODOLOGY.md`.
- Use native thermal support for scientific inference and document any visualization resampling.
- Use independent spatial groups and time windows for evaluation. Fit transformations on training data only.
