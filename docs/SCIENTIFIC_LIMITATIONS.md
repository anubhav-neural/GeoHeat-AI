# Scientific limitations

- Satellite land surface temperature describes the radiometric surface at acquisition time. Atmospheric air temperature and human heat exposure require separate measurements or modeled indicators.
- A 30 m delivery or display grid samples approximately 100 m Landsat thermal support. Adjacent display cells therefore do not constitute independent 30 m measurements.
- Cloud screening, emissivity gaps, overpass timing and unequal scene counts can bias seasonal comparisons. Recent sensors can change the feature distribution and coverage.
- Spatial dependence and temporal drift can inflate random-split scores. Holdout validation checks group IDs and dates. Researchers must design suitable groups, buffers and train-only pipelines.
- Feature attributions and correlations describe model behavior and association. Causal claims require an identification strategy and supporting evidence.
- GHSL historical layers are modeled estimates and its 2025 and 2030 layers are projections. Use a labeled epoch policy and document any interpolation.
- Cooling effects in optimization are scenario assumptions or model estimates. Experimental evidence would require independent evaluation.
- Synthetic runs establish software behavior. Phase 1 has no retrieved satellite observations, production models or empirical results.
