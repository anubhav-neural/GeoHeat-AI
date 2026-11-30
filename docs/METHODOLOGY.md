# Methodology

1. Define the study boundary and anchor a 100 m metric analysis grid. Record the grid origin and use an explicit resampling rule for each variable type.
2. Use Landsat 8 as the consistent historical reference. Apply Collection 2 scale and offset to valid L2SP surface-temperature pixels. Document QA masks, scene counts, acquisition times, and valid area for each seasonal composite.
3. Align dated features and observations to the study window and configured tolerance. Use comparable seasonal windows and track missing coverage. For a prediction task, exclude features unavailable as of the prediction time. Build the historical feature schema from consistently available sensors and assess additional Sentinel-2 features in a separate recent analysis.
4. Assign spatial groups before fitting and hold out later dates. Validate both group disjointness and chronology. Fit imputers, scalers, feature selection and tuning exclusively within training folds. Use spatial buffers when blocks could share thermal support or nearby autocorrelation.
5. Report regression performance and uncertainty by year and spatial unit. Use explanations to characterize associations and examine sensitivity to correlated covariates.
6. Frame optimization outputs as budget-constrained modeled scenarios. Document costs, feasibility constraints, assumptions and uncertainty for each intervention.

The Phase 1 configuration enforces native thermal support, LST target selection and the Landsat 8 reference. The registry and validation functions enforce date preflight, temporal alignment, projected population labels, and holdout rules. Future acquisition and evaluation pipelines must invoke those checks.

Phase 2 implements the [acquisition workflow](DATA_ACQUISITION.md) and [quality checks](DATA_QUALITY.md).
Use the [audit protocol](../research/DATA_AUDIT_PROTOCOL.md) to distinguish the committed
circular-region results, newly acquired outputs and synthetic validation. Define rural
references, spatial support and comparable acquisition timing before estimating surface
urban heat island intensity.
