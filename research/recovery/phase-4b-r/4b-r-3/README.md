# Phase 4B-R.3 — Hong Kong Dataset Integrity, Artifact Recovery & Preprocessing Reproducibility

**Status**: `PARTIAL` *(Offline recovery, raw 682-vs-683 resolution, pipeline orchestration, Frozen Dataset v1.0 contract verification, and full test recovery complete; full upstream Phase 1.1–2.3 466.8M-row traffic re-extraction remains blocked on external DATA.GOV.HK bulk archives)*<br>
**Execution Date**: 2026-11-29<br>
**Git Checkpoint**: Branch `main` at `4125eaca2151117cd400a005a88f2d6917b12f38`<br>
**Runtime**: `.venv/bin/python -B` (`Python 3.12.16`, `uv 0.13.10`, `pytest 9.2.0`)

## Scope & Limitations

- Focused exclusively on the Hong Kong air pollution dataset, raw inventory forensics, staged artifact recovery (`data/recovery/phase-4b-r-3/`), preprocessing orchestration, reproducibility verification, and Phase 4B-R.4 handoff.
- Zero changes to frozen `data/final/CTDI_AirPollution_TrainingDataset_v1.0/`, raw data (`data/raw/`), scientific algorithms, context extraction (`src/context/`), `api.py`, `frontend/`, or ML modeling (`Phase 4C`).
- Because the 36 monthly remote XML archives (`774,686` snapshots, `466,829,497` records) were excluded from Git (`data/interim/`) and exceed offline/safe memory bounds (`15 GiB` RAM), full upstream re-extraction of Channels `11–12` (`traffic_speed`, `traffic_congestion`) on the 48 purged buffer hours (`2021-02-06`, `2021-07-21`) is classified as `BLOCKED`, giving an overall **Partial Reproducibility** verdict.

## Navigation Index

| Report | Contents |
| --- | --- |
| [`00-summary.md`](00-summary.md) | Executive summary, before/after table, verification snapshot, and Phase verdict |
| [`01-raw-data-integrity.md`](01-raw-data-integrity.md) | Complete 682-file raw Hong Kong source audit & exact `682` vs `683` forensic resolution (`ATC_TRAFFIC_DATA.zip`) |
| [`02-preprocessing-pipeline.md`](02-preprocessing-pipeline.md) | Complete pipeline dependency graph, authoritative vs obsolete scripts, and orchestration (`pipeline.py`, `windowing.py`) |
| [`03-artifact-recovery.md`](03-artifact-recovery.md) | Staging workflow (`data/recovery/phase-4b-r-3/`), restored `data/interim/` provenance, and unrecoverable upstream traffic gaps |
| [`04-dataset-reproducibility.md`](04-dataset-reproducibility.md) | Frozen Dataset v1.0 contract re-verification, `0.0`-diff numerical reproduction tests, and `PARTIAL REPRODUCIBILITY` classification |
| [`05-testing-and-validation.md`](05-testing-and-validation.md) | Test recovery (`75 -> 85 passed`), R.2 discrepancy reconciliation, `15/15` package validator, and new regression suite |
| [`06-scientific-issues-handoff.md`](06-scientific-issues-handoff.md) | Structured 10-issue scientific defect & documentation mismatch register for Phase 4B-R.4 |
| [`07-integrity-and-handoff.md`](07-integrity-and-handoff.md) | Repository integrity, modified/added inventory, frozen checksums (`46/46 OK`), and Phase 4B-R.4 readiness |
