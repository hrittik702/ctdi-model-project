# Phase 4B-R.6 — Architecture, Scientific Specification and Frontend–Backend Reconciliation

**Phase Verdict:** **`COMPLETE`**
**Date:** `2026-11-29`
**Authoritative Architecture Contract:** [`configs/hk_architecture_contract_v1.json`](../../../../configs/hk_architecture_contract_v1.json) (`1.0.0`)
**Referenced Upstream Contracts:**
- Dataset Contract: [`configs/hong_kong_dataset_contract.json`](../../../../configs/hong_kong_dataset_contract.json) (`hk-b` 11-channel default)
- Context Contract: [`configs/hk_context_contract_v1.json`](../../../../configs/hk_context_contract_v1.json) (`Schema 2.1.0`, `hk-semantic-v2.1`)
- Spatial Contract: [`configs/hk_spatial_contract_v1.json`](../../../../configs/hk_spatial_contract_v1.json) (`16` HK EPD stations, `[16, 16]` Haversine km)
- Normalization Contract: [`configs/hk_normalization_stats_v1.json`](../../../../configs/hk_normalization_stats_v1.json) (`train`-split only)

---

## Navigable Report Index

| Report | Scope & Contents |
| :--- | :--- |
| [00-executive-summary.md](00-executive-summary.md) | Phase verdict, key achievements, cold-start concurrency repair, remaining blockers, and verification snapshot |
| [01-architecture-conflict-resolution.md](01-architecture-conflict-resolution.md) | Baseline conflict inventory, formal classifications, reconciled resolutions, and unresolved scientific questions |
| [02-canonical-architecture-and-tensor-contract.md](02-canonical-architecture-and-tensor-contract.md) | Logical architecture & tensor-flow Mermaid diagrams, component status registry (`implemented` vs `unverified` vs `planned`), and canonical tensor contracts |
| [03-conditioning-and-embedding-specification.md](03-conditioning-and-embedding-specification.md) | Distinct dimension terminology (`d_slm`, `d_context`, `d_model`, `d_head`, `d_num_context`, `d_cond`), provisional `128` vs experimental `512`, station `[B, 16, D]` vs regional `[B, D]`, and frozen backbone gradient ownership |
| [04-loss-and-mask-specification.md](04-loss-and-mask-specification.md) | Boolean mask algebra (`M_natural`, `M_hide`, `M_observed`, `M_target`, `M_inference_needed`), differentiable physical-unit non-negativity, and empirical invalidation of universal daytime `NO2–O3` correlation regularization |
| [05-experimental-design-and-ablation-contract.md](05-experimental-design-and-ablation-contract.md) | Authoritative 10-family experimental matrix (`E1`–`E10`), mandatory non-LM/random/shuffled controls, and Phase `4C-0`/`4C-1`/`4C-2` execution sequence |
| [06-backend-and-api-reconciliation.md](06-backend-and-api-reconciliation.md) | FastAPI route inventory, `SafeJSONResponse` NaN-to-`null` boundary, authoritative `Asia/Hong_Kong` timestamp & buffer lookup, `/api/capabilities`, `HTTP 501` gates, and cold-start locking repair |
| [07-frontend-reconciliation.md](07-frontend-reconciliation.md) | Legacy Delhi/Beijing/Keras cleanup, authoritative station/manifest metadata, Recharts `null`-gap visualization, unimplemented-model UI gating, and Vite build notes |
| [08-testing-and-integration-verification.md](08-testing-and-integration-verification.md) | Pre/post verification counts, Phase 4B-R.6 regression tests, concurrent HTTP cold-start checks, isolated production build, and live browser smoke results |
| [09-integrity-and-phase-4b-r7-handoff.md](09-integrity-and-phase-4b-r7-handoff.md) | Git state, preserved raw/frozen/dist assets, complete modified/created file inventory, and Phase 4B-R.7 readiness checklist |

---

## Phase Scope Boundaries & Limitations
1. **Models Remain Intentionally Unimplemented**: Baseline models, Hong Kong CTDI, conditional diffusion modules (`src/models/__init__.py`), and benchmark evaluation metrics (`src/evaluation/metrics.py`) were **not** implemented or trained in Phase 4B-R.6.
2. **Pretrained SLM Inference Remains `NOT VERIFIED`**: Zero local pretrained SLM weights exist in the workspace (`~/.cache/huggingface` absent). `MockSLMContextEncoder` (`is_mock=True`) is for deterministic software testing only.
3. **Provisional Defaults Are Not Empirical Proof**: `d_context = 128` and station-level `[B, 16, D_context]` conditioning are CPU-friendly engineering defaults subject to Phase 4C empirical validation.
4. **Immutable Research Data Preserved**: Zero modifications were made to `data/raw/`, `data/final/CTDI_AirPollution_TrainingDataset_v1.0/`, frozen benchmark masks, chronological splits, or `frontend/dist/`.
