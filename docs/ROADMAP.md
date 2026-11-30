# Roadmap

## Phase 1

Validate local tooling, define schemas and catalog metadata, and establish offline smoke checks and run records.

## Phase 2 inputs and open decisions

- Register an Earth Engine project and verify authorized access before running a bounded real-data acquisition.
- Select a licensed historical ward source, boundary vintages, and a crosswalk for changing wards.
- Record Landsat scene availability for every season. Define compositing, QA and missing-data policies using actual coverage.
- Specify grid origin, target definition for urban versus reference surfaces, population epoch matching, and feature availability cutoffs.
- Pre-register holdout blocks, temporal windows, exclusion buffers, baselines, uncertainty analysis, and model selection.
- Choose intervention costs, feasibility criteria and cooling effect evidence before designing optimization scenarios.
- Choose export storage and artifact contracts before implementing the API and dashboard.

## Phase 2 verification gates

Run the bounded Colab pilot, validate its downloaded rasters, and inspect acquisition
dates, QA coverage and supporting-source gaps. Verify the historical ward source and
license before running administrative comparisons. Phase 3 empirical modeling depends on
validated inputs, reference-region decisions, and a preregistered leakage audit.
