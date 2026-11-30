# Experiment protocol

1. Freeze the study boundary, grid, config, input product IDs and source versions. Record quality masks, provenance, coverage thresholds and data kinds.
2. Establish the Landsat 8 historical baseline. Evaluate supplementary observations in an explicitly dated comparison or sensitivity analysis.
3. Predefine spatial blocks, buffers and chronological partitions. Verify the holdout contract before fitting and keep the final test data outside feature selection and tuning.
4. Compare against a simple baseline. Predefine error metrics such as MAE and RMSE, report in temperature units, and account for spatial dependence in uncertainty estimates.
5. Record split definitions, seeds, code revision, package versions and input checksums for each run. Repeat stochastic experiments for the configured seeds.
6. Report model associations and mitigation scenarios with scope, uncertainty and scenario assumptions. Keep synthetic checks separate from empirical summaries.

Phase 1 produces only a synthetic smoke run. Final block sizes, empirical coverage thresholds, metrics aggregation and intervention scenarios are open.
