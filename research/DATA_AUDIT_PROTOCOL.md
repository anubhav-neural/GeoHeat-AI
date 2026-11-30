# Preliminary and acquisition audit protocol

The four [committed Landsat 8 reports](../reports/preliminary_audit/README.md) are real
preliminary observations. They describe the March–May circular region, not an
administrative boundary. Keep their bytes unchanged and verify before analysis.

```bash
python scripts/audit_committed_evidence.py --output runs/preliminary-provenance.json
```

The audit checks each schema, the two annual year sequences, monotonic cloud/coverage
counts, agreement between the annual candidate and availability tables, and the 2026
scene and coverage cross-checks. A 1e-9 percentage-point tolerance is used for
floating-point serialization differences in the two 2026 coverage tables. Checksum
records describe the source bytes and do not represent an independent rerun.

The committed CSVs contain 62 thermal scenes and strict cloud-cutoff counts of 32, 41,
47, and 54. All 11 years have thermal scenes and 100% one-observation coverage. Ten
years reach 95% coverage with at least three observations. The minimum in 2021 is
94.97187347428883%. The 2024 and 2023 circular-region mean seasonal LSTs are 42.33389886107303
°C and 36.55857418720803 °C. These descriptive results do not establish a trend or
causal mechanism.

For each new run, freeze the Git revision, project permissions, boundary source and
vintage, grid, study years, QA and source collections. Record scene IDs and acquisition
times, retain the original counts, check coverage and masks by year, and archive the
JSON/CSV manifests. Validate downloaded GeoTIFF metadata and hashes before use. Report
clear-sky and temporal sampling differences, boundary topology, common-support
exclusions and split threshold sensitivity. Preserve synthetic fixtures separately.
