# Phase 4B-R.4B — Approved Scientific Corrections & Canonical Hong Kong Dataset Contract

**Status:** **`COMPLETE`**
**Date:** `2026-11-29`
**Governance Basis:** Phase 4B-R.4A Research Decisions **D01–D12**
**Authoritative Contract:** `configs/hong_kong_dataset_contract.json` (`1.0.0`)

---

## Navigation Index

| Report | Scope & Decisions Implemented |
| :--- | :--- |
| [00-executive-summary.md](00-executive-summary.md) | Executive summary, `D01`–`D12` compliance matrix, deliverables inventory |
| [01-upstream-traffic-and-idw-fixes.md](01-upstream-traffic-and-idw-fixes.md) | Upstream consolidation & realized-weight IDW fixes (`D04`, `D05`) |
| [02-runtime-transformations-and-idempotence.md](02-runtime-transformations-and-idempotence.md) | Runtime `S02` `/2.0` transform, `S03` local mask variant & idempotence guards (`D04`, `D05`, `D10`) |
| [03-feature-configurations-and-temporal-policy.md](03-feature-configurations-and-temporal-policy.md) | Feature configs (`hk-b` default 11ch, `hk-a`, `hk-c`, `hk-c-local-mask-v1`, `hk-v1.0-raw`), `0h` join & `m/s` wind (`D01`–`D03`, `D06`, `D07`) |
| [04-spatial-contract-and-synchronized-dataset.md](04-spatial-contract-and-synchronized-dataset.md) | Sorted 16-station spatial contract, `(16, 16)` Haversine matrix & `[B, 16, 24, C]` PyTorch dataset (`D09`) |
| [05-configuration-aware-normalization.md](05-configuration-aware-normalization.md) | Train-only unique station-hour normalization engine & subset channel scaling (`D01`–`D05`, `D07`, `D10`) |
| [06-machine-readable-dataset-contract.md](06-machine-readable-dataset-contract.md) | Master contract `configs/hong_kong_dataset_contract.json` & integrity validator (`D08`, `D10`) |
| [07-notebooks-documentation-and-frontend-reconciliation.md](07-notebooks-documentation-and-frontend-reconciliation.md) | Executed corrected notebook, reconciled specs/decisions/checkpoints, usage guide & `420,496` UI metadata fix (`D06`, `D07`, `D08`) |
| [08-verification-and-regression-testing.md](08-verification-and-regression-testing.md) | Regression test suite design, frozen `SHA256SUMS` preservation, & verification protocol |
| [09-phase-4b-r5-and-4c-handoff.md](09-phase-4b-r5-and-4c-handoff.md) | Strict scope boundaries, deferred items (`D11`, `D12`: `src/context/`), and Phase 4B-R.5 / Phase 4C readiness |
