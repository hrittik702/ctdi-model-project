# Phase 4B-R.7 — Precise Phase 4C-0 Implementation Handoff (`Step S`)

This document defines the exact implementation starting point, scientific invariants, and acceptance criteria for **`Phase 4C-0 — Evaluation Harness, Validation Masking, Baselines & Hong Kong CTDI`** (none of which are executed in `Phase 4B-R.7`).

---

## 1. Authoritative Dataset & Spatial Interface

- **Source Package**: `data/final/CTDI_AirPollution_TrainingDataset_v1.0` (`v1.0.0`, `46/46` SHA-256 verified)
- **Contract Chain**:
  - Dataset Contract: [`configs/hong_kong_dataset_contract.json`](../../../../configs/hong_kong_dataset_contract.json) (`v1.0.0`, default **`hk-b`**, `11` channels: `5` criteria pollutants + `6` ERA5 meteorology in native `m/s` / `mm` / `hPa` / `degC` / `%` / `deg`)
  - Spatial Contract: [`configs/hk_spatial_contract_v1.json`](../../../../configs/hk_spatial_contract_v1.json) (`16` stations `[66, 69, ..., 83]`, symmetric `[16, 16]` Haversine km)
  - Normalization Contract: [`configs/hk_normalization_stats_v1.json`](../../../../configs/hk_normalization_stats_v1.json) (`train`-split `294,528` station-hours only)
  - Architecture Contract: [`configs/hk_architecture_contract_v1.json`](../../../../configs/hk_architecture_contract_v1.json) (`v1.0.0`)
- **Chronological Synchronized Splits (`HongKongSpatialTemporalDataset`)**:
  - `train`: `18,385` groups (`294,160` windows, `2019-01-01 00:00` – `2021-02-05 23:00 HKT`)
  - `val`: `3,913` groups (`62,608` windows, `2021-02-07 00:00` – `2021-07-20 23:00 HKT`)
  - `test`: `3,889` groups (`62,224` windows, `2021-07-22 00:00` – `2021-12-31 23:00 HKT`)
- **Frozen `12` Test Benchmark Scenarios (`split="test"` ONLY)**:
  - Point MCAR: `mcar_10`, `mcar_30`, `mcar_50`, `mcar_70`
  - Temporal Block MAR: `block_10`, `block_30`, `block_50`, `block_70`
  - Rotating / Full Spatial Outage: `station_outage_1`, `station_outage_2`, `station_outage_4`, `station_outage_full`
- **Target Pollutant Ordering (`[B, 16, 24, 5]`)**: `("pm25", "pm10", "no2", "so2", "o3")` in physical `ug/m3`.

---

## 2. Planned Baseline & HK CTDI Model Portfolio (`E1`–`E3`) & Information Boundaries

All models consume `to_model_inputs(batch)` (`x_observed` `[B, 16, 24, C]`, `model_observation_mask` `[B, 16, 24, C]`, `station_ids`, `distance_matrix` `[16, 16]`) and output `[B, 16, 24, 5]` physical pollutant estimates (`ug/m3`), clamping observed entries at `M_observed[..., :5] == 1`:

| Family & Model | Training Stats Used | Intra-Window Temporal Obs (`t=0..23`) | Intra-Window Neighboring Stations (`s=0..15`) | Meteorology (`hk-b` Ch `5..10`) |
| :--- | :---: | :---: | :---: | :---: |
| **`E1`: Train-Mean Imputer** | Per-station (or global) `train` empirical pollutant means | No | No | No |
| **`E1`: 1D Temporal Linear Interpolation** | Fallback `train` station mean when `0` of `24` hours observed | **Yes** (within each `24h` window `g` only — **never across windows**) | No | No |
| **`E1`: Spatial IDW Imputer (`p=2`)** | Fallback `train` mean when all `16` stations missing at hour `t` | Fallback only | **Yes** (`distance_matrix` `[16, 16]` over observed stations at hour `t`) | No |
| **`E2`: Spatial-Temporal KNN / Iterative Imputer** | Fitted strictly on `train` windows | **Yes** (within `[16, 24, C]` window) | **Yes** (distance/feature neighbors within window or `train` bank — **never `test` neighbors across windows**) | **Yes** (`hk-b`) |
| **`E2`: Feedforward MLP Imputer** | Trained on masked `train` windows | **Yes** | Optional / Flattened or station-shared | **Yes** (`hk-b`) |
| **`E2`: BRITS (Bidirectional Recurrent Imputation)** | Trained on masked `train` windows | **Yes** (24-step forward/backward RNN per window; hidden state reset per window!) | **Yes** (correlated feature projection across stations) | **Yes** (`hk-b`) |
| **`E3`: Hong Kong CTDI (`HK_CTDI_SpatialTemporalTransformer`)** | Trained on masked `train` windows | **Yes** (24h multi-head temporal self-attention) | **Yes** (`16`-station Haversine graph/spatial CNN-Transformer) | **Yes** (`hk-b` primary + `E10` `hk-a`/`hk-c` check) |

*(Note: If desired for smaller engineering PRs, deterministic `E1` + `metrics.py` can land as `Phase 4C-0a` followed immediately by trainable `E2`/`E3` as `Phase 4C-0b`.)*

---

## 3. Evaluation Protocol & Experimental Separation Rules

1. **Mandatory Prerequisite — Validation Masking Protocol (`Task 1` of `Phase 4C-0`)**:
   - Because `split="val"` currently has `0` precomputed benchmark masks (`self._m_eval == 0`), `Phase 4C-0` MUST first generate and freeze a deterministic validation mask suite on `split="val"` (`62,608` rows, seeds `[42, 123, 2026]`, e.g. `val_mcar_30`, `val_block_30`, `val_outage_s1`).
   - **Critical Row-Order Warning**: `HongKongSpatialTemporalDataset(custom_evaluation_mask=...)` indexes `custom_evaluation_mask` in **raw NPZ row order `(62608, 24, C)` aligned to `ds._row_window_ids`**, NOT group order `(3913, 16, 24, C)`. Add a dedicated unit test verifying `set_custom_evaluation_mask()` alignment!
   - **Strict Test-Set Isolation**: Hyperparameters, early stopping, learning rates, and threshold choices MUST be selected exclusively on `split="val"`. `split="test"` (`12` scenarios) is evaluated strictly once per frozen checkpoint.
2. **Executable Metrics Specification (`src/evaluation/metrics.py`)**:
   - Evaluate strictly over `M_target == 1` (`target_pollutants_mask` `[N, 16, 24, 5]`, `0` natural NaNs, `0` auxiliary features) in **physical `ug/m3`**.
   - **Point Metrics**: Overall micro-averaged (total `M_target` cells across all `5` pollutants) AND macro-averaged + per-pollutant `MAE` and `RMSE`.
   - **Zero-Safe Percentage Error**: Because Hong Kong EPD data contains legitimate `0.0 ug/m3` readings (`SO2`, `O3`), report **thresholded `MAPE`** (`X_phys >= 1.0 ug/m3` with count of excluded near-zero cells logged) alongside symmetric **`sMAPE`** and **`WAPE` (`sum(|err|) / sum(X_phys)`)**.
   - Verify `100%` exact preservation of observed values (`max |x_hat - x_obs| == 0` on `M_observed[..., :5] == 1`).
3. **Stateless Window Evaluation & Correlated Uncertainty (`RB-04`)**:
   - Because `99.86%–100%` of hidden cells in `mcar_*`/`block_*`/`outage_{1,2,4}` are visible in adjacent stride-`1h` windows, the benchmark runner MUST evaluate each window `g` statelessly (`0` cross-window memory, `0` cross-window KNN lookup on `test`, `0` overlapping hourly prediction averaging on partial masks).
   - Report `3`-seed (`[42, 123, 2026]`) mean $\pm$ SD plus moving-block bootstrap (`48h` blocks) `95%` CIs.

---

## 4. Expected `Phase 4C-0` Deliverables & Exit Criteria

1. Deterministic `val` mask generator & unit-tested `set_custom_evaluation_mask()` helper (plus optional `RC-01` fallback so `152/152` tests pass without `data/interim/`).
2. Implemented & unit-tested `src/evaluation/metrics.py` (`MAE`, `RMSE`, thresholded `MAPE`, `sMAPE`, `WAPE`, plus probabilistic `CRPS`/`PICP_95`/`MPIW_95` interfaces ready for `4C-1`).
3. Common stateless `BaseHongKongImputer` interface under `src/models/` + implementations of `E1`, `E2`, and `E3` (`HK CTDI`).
4. Reproducible CLI benchmark runner saving structured JSON/CSV provenance & metrics under `results/hk/phase-4c-0/` (git-ignoring large raw prediction tensors while tracking compact metric summaries).
5. Updated `/api/capabilities` & comparison scoreboard wiring **only** for genuinely trained/verified `4C-0` baselines (keeping `4C-1`/`4C-2` diffusion gated `HTTP 501`).
6. Automated regression suite passing `100%` and a `Phase 4C-0` benchmark report establishing the target numbers `Phase 4C-1` diffusion must beat.
