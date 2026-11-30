# Research Checkpoint — 2026-11-30 (Phase 4B-R Closure)

## Session Status

- **STATUS**: **`PHASE_4B_R_CLOSED_COMPLETE_WITH_APPROVED_DEFERRALS`**
- **Phase 4C-0 Readiness**: **`READY`** (`0` blocking defects; `19/19` mandatory prerequisites verified)
- **Git Milestone Tag**: `v0.4b-r7-checkpoint` *(local annotated recovery milestone)*

---

## 1. Work Completed

- **Phase 4B-R.1 — Development Environment Recovery**: Restored an isolated, `uv`-locked Python `3.12.16` environment (`pyproject.toml`, `uv.lock`, `.python-version`, `143` compatible packages, CPU PyTorch `2.15.0+cpu`) alongside verified Node/Vite frontend tooling.
- **Phase 4B-R.2 — Core Codebase Stabilization**: Repaired syntax, missing-import, escape-sequence, and import-time filesystem side-effect defects across `src/`, verifying clean imports across all active Python modules.
- **Phase 4B-R.3 — Dataset Integrity & Reproducibility Recovery**: Verified all `682` Git-tracked raw files and `46/46` frozen Dataset v1.0 SHA-256 checksums, added safe offline preprocessing/provenance orchestration (`src/preprocessing/pipeline.py`, `build_provenance.py`), and reproduced all `11` non-traffic channels, train-only normalization statistics, and `12` test benchmark masks offline without fabricating missing upstream traffic archives.
- **Phase 4B-R.4A — Scientific Dataset Investigation**: Audited month-boundary traffic speed doubling (`S02`, `36` timestamps), `6`-link Cross-Harbour tunnel IDW proxy coverage (`5` stations `>10 km`), exact `0h` `Asia/Hong_Kong` alignment, native `m/s` wind-speed units, and `420,496` sliding-window calendar accounting, codifying Decisions `D01`–`D12`.
- **Phase 4B-R.4B — Approved Scientific Corrections & Dataset Contracts**: Fixed upstream traffic boundary deduplication and IDW weight normalization, implemented idempotent runtime transformations (`src/dataset/transformations.py`), established synchronized `[B, 16, 24, C]` loading (`HongKongSpatialTemporalDataset` in `src/dataset/hk_dataset.py`) with Configuration B (`hk-b`, `11` channels) as canonical default, and froze machine-readable contracts (`configs/hong_kong_dataset_contract.json`, `configs/hk_spatial_contract_v1.json`, `configs/hk_normalization_stats_v1.json`, `configs/hk_traffic_anomaly_timestamps_v1.json`).
- **Phase 4B-R.5 — Scientific Context & SLM Infrastructure**: Reconciled `EnvironmentalContextBuilder` (`Schema v2.1.0`) with circular resultant-length (`R`-guarded) wind statistics, `Asia/Hong_Kong` calendar parsing, `log1p` rainfall handling, mixed missingness classification, visible-value-bound cache keys, counterfactual target-leakage guards, and offline-only `HuggingFaceSLMContextEncoder` (`local_files_only=True`, `torch.no_grad()` detached embeddings) under `configs/hk_context_contract_v1.json`.
- **Phase 4B-R.6 — Architecture & Application Reconciliation**: Established `configs/hk_architecture_contract_v1.json` and `src/architecture/contract.py` (`[B, 16, 24, C]` observed conditioning vs. `[B, 16, 24, 5]` pollutant diffusion states/targets, provisional `d_context=128` and `station_level` AdaLN defaults, Boolean `M_target`, differentiable `ReLU(-x_phys)^2`, disabled heuristic `L_photo`, and fair `E1`–`E10` ablation matrix); reconciled `api.py` and React/Vite views (`SafeJSONResponse` NaN handling, HKT `window_metadata.parquet` lookup, `404` purge-buffer protection, `RLock` thread-safe cold-start initialization, `/api/capabilities`, and `HTTP 501` untrained-model gating).
- **Phase 4B-R.7 — Final Independent Verification**: Executed independent end-to-end verification across dataset invariants, leakage boundaries, numerical/semantic contracts, concurrency, clean `/tmp` environment reconstruction, and browser UI workflows (`research/recovery/phase-4b-r/4b-r-7/README.md`).

---

## 2. Current Research Dataset

- **Domain & Span**: Hong Kong Special Administrative Region, `2019-01-01 00:00` to `2021-12-31 23:00 HKT` (`26,304` hours).
- **Spatial Network**: `16` operational EPD monitoring stations (`station_id` sorted canonically `[66, 69, ..., 83]`; symmetric `[16, 16]` Haversine distance matrix in `km`).
- **Windowing**: `24`-hour sliding windows (`420,496` total station windows = `418,992` retained active station windows + `1,504` purged `24h` split-buffer windows).
- **Synchronized Spatial-Temporal Samples**: `26,187` retained network-synchronized `[16, 24, C]` groups (`train = 18,385` groups / `294,160` station windows; `val = 3,913` groups / `62,608` station windows; `test = 3,889` groups / `62,224` station windows; `25.0h` physical separation across splits).
- **Default Configuration**: **`hk-b`** (`11` channels: `5` criteria pollutants + `6` ERA5 meteorological variables in native physical units including `wind_speed` in `m/s` and `rainfall` in `mm`; `hk-a` `5`-channel and `hk-c` / `hk-c-local-mask-v1` `13`-channel variants supported for ablations).
- **Target Pollutants (`[B, 16, 24, 5]`)**: `("pm25", "pm10", "no2", "so2", "o3")` in physical `ug/m3`.
- **Immutable Package**: Frozen `data/final/CTDI_AirPollution_TrainingDataset_v1.0` preserved bit-for-bit untouched (`46/46` SHA-256 checksums).

---

## 3. Verification Results

- **Automated Regression Suite**: `152/152` passed (`0` failures, `0` skips, `0` weakened scientific assertions).
- **Frozen Dataset Checksums**: `46/46` passed (`sha256sum -c checksums/SHA256SUMS`).
- **Frozen Dataset Validator**: `15/15` passed (`src/dataset/validate_final_dataset.py`).
- **Raw Dataset Manifest**: `682/682` Git-tracked raw files verified (`0` missing, `0` modified, `0` unexpected, `0` `source_manifest.json` mismatches).
- **Approved Scientific Decisions (`D01`–`D12`)**: `12/12` verified across dataset, context, architecture, backend, and frontend contracts.
- **Mandatory Phase 4C-0 Readiness Prerequisites**: `19/19` passed (`research/recovery/phase-4b-r/4b-r-7/09-phase-4c-readiness-assessment.md`).
- **Blocking Defects**: `0`.

---

## 4. Remaining Research Limitations

- **Deferred Upstream Traffic Archive (`Decision D11`)**: Full raw-to-frozen traffic re-extraction remains deferred offline because the external `36`-month HKSAR Speedmap XML archive (`774,686` snapshots) is not stored in-repo; primary configuration `hk-b` has zero traffic dependency.
- **Harbour-Tunnel Traffic Proxy (`Decisions D03`–`D05`)**: Stored traffic channels represent a `6`-link Cross-Harbour tunnel IDW proxy rather than territory-wide local street traffic (`5` New Territories/outlying stations exceed `10 km`).
- **Unverified Real Pretrained SLM Inference (`RB-01`)**: Zero local HuggingFace model weights are provisioned yet (`pretrained_inference_verified = False`); `MockSLMContextEncoder` is strictly for deterministic software verification until `Phase 4C-2`.
- **Unverified GPU Training Performance (`RB-02`)**: Current verification ran on a CPU-only host (`torch 2.15.0+cpu`); full multi-seed reverse-diffusion sweeps (`Phase 4C-1`/`4C-2`) require CUDA compute.
- **Git-Ignored `data/interim/` Test Dependency (`RC-01`)**: While all runtime dataset/context/API loaders and `142/152` tests run directly from a clean checkout, `10/152` legacy/reproducibility tests require offline regeneration/copying of `data/interim/` artifacts from tracked `data/raw/` and `data/final/`.
- **Cross-Machine & Filesystem Reproducibility (`RC-02`)**: Independent second-machine execution remains to be confirmed, and legacy case-colliding directories (`research/{checkpoints,Checkpoints}`, `research/{reports,Reports}`) require case-sensitive volumes on macOS/Windows until consolidated.
- **Stateless Overlapping-Window Evaluation Requirement (`RB-04`)**: Because `99.86%–100%` of masked cells in partial test scenarios appear unmasked in adjacent stride-`1h` windows, all `Phase 4C` evaluation runners must execute strictly statelessly per window with block-bootstrapped uncertainty intervals.

---

## 5. Next Working Session

- **Next Assigned Task**: **Phase 4C-0.1 — Deterministic Validation Masking and Experimental Protocol Foundation** *(not started in this session)*.
- **Authoritative Implementation Spec**: [`research/recovery/phase-4b-r/4b-r-7/10-phase-4c-0-handoff.md`](../recovery/phase-4b-r/4b-r-7/10-phase-4c-0-handoff.md).
- **Prerequisites**:
  1. Verified local Git checkpoint `v0.4b-r7-checkpoint` on `main`.
  2. Immutable contracts `configs/hong_kong_dataset_contract.json`, `configs/hk_spatial_contract_v1.json`, `configs/hk_normalization_stats_v1.json`, and `configs/hk_architecture_contract_v1.json`.
- **Core Objectives for Phase 4C-0.1**:
  1. Generate and freeze a deterministic validation-split mask suite on `split="val"` (`62,608` rows aligned to raw NPZ `_row_window_ids` order, never touching `split="test"`) and unit-test `HongKongSpatialTemporalDataset.set_custom_evaluation_mask()`.
  2. Establish the physical-unit (`ug/m3`) evaluation metric and stateless per-window protocol foundation (`MAE`, `RMSE`, thresholded `MAPE` at `>= 1.0 ug/m3`, `sMAPE`, `WAPE` strictly on `M_target == 1`) ahead of `E1`–`E3` baseline and Hong Kong CTDI benchmarking.

---

## 6. Reproducibility Commands

```bash
uv lock --check && uv pip check --python .venv/bin/python
(cd data/final/CTDI_AirPollution_TrainingDataset_v1.0 && sha256sum -c checksums/SHA256SUMS)
.venv/bin/python -B src/dataset/validate_final_dataset.py
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/
```
