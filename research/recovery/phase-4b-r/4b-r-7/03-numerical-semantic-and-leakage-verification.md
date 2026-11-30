# Phase 4B-R.7 — Numerical, Semantic & Leakage Verification (`Steps F, G & H`)

---

## 1. Numerical Dataset Infrastructure (`Step F`)

Independent execution of `HongKongSpatialTemporalDataset` (`src/dataset/hk_dataset.py`) across all active configurations (`hk-a`, `hk-b`, `hk-c`, `hk-c-local-mask-v1`) confirmed:

1. **Configuration & Channel Contracts**:
   - `hk-b` (**default**): `C = 11` (`pm25, pm10, no2, so2, o3, pressure, relative_humidity, temperature, rainfall, wind_direction, wind_speed`), `tx = ()`.
   - `hk-a`: `C = 5` (`pm25, pm10, no2, so2, o3`), `tx = ()`.
   - `hk-c`: `C = 13` (`hk-b` + `traffic_speed, traffic_congestion`), `tx = ('hk-traffic-double-aggregation-fix-v1',)`.
   - `hk-c-local-mask-v1`: `C = 13`, `tx = ('hk-traffic-double-aggregation-fix-v1', 'hk-local-radius-traffic-mask-v1')`.
   - Target pollutants (`pm25, pm10, no2, so2, o3`), `group_window_ids`, `target_pollutants_physical` (`[B, 16, 24, 5]`), and `target_pollutants_mask` (`[B, 16, 24, 5]`) are **bit-for-bit identical** across all four configurations.
2. **Synchronized Multi-Station Group Integrity (`26,187` Total Groups)**:
   - `train`: **`18,385`** groups (`2019-01-01 00:00:00` $\to$ `2021-02-05 23:00:00`, `18,408` unique hours)
   - `val`: **`3,913`** groups (`2021-02-07 00:00:00` $\to$ `2021-07-20 23:00:00`, `3,936` unique hours)
   - `test`: **`3,889`** groups (`2021-07-22 00:00:00` $\to$ `2021-12-31 23:00:00`, `3,912` unique hours)
   - Every group across all three splits has exact station ordering **`[66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]`**, zero duplicates, zero missing stations, exact `23h` inclusive timestamp span (`end - start == 23h`), and zero cross-split membership.
   - Independent spherical Haversine (`R = 6371.0 km`) recomputation from `station_metadata.csv` matched `configs/hk_spatial_contract_v1.json` with **`max_abs_diff = 0.000001 km`** (`0.0` diagonal).
3. **Model-Facing Batch Shapes (`B = 4` under `hk-b`)**:
   - `x_observed`: `[4, 16, 24, 11]` (`float32`, finite Z-scored values with `0.0` at `M_observed == 0`)
   - `model_observation_mask`: `[4, 16, 24, 11]` (`uint8`, `1 = observed, 0 = unobserved`)
   - `target_pollutants_physical`: `[4, 16, 24, 5]` (`float32`, `ug/m3`, stripped by `to_model_inputs()`)
   - `target_pollutants_mask`: `[4, 16, 24, 5]` (`uint8`, `M_target`, stripped by `to_model_inputs()`)

---

## 2. Independent Leakage & Experimental Fairness Gate (`Step G`)

### 2.1 Confirmed Leakage Firewalls
1. **Pre-Normalization Holdout Wipe**: In `HongKongSpatialTemporalDataset.__getitem__` (`hk_dataset.py:398-411`), `x_phys_obs[eval_mask == 1] = np.nan` is executed **before** `FeatureNormalizer.transform(..., fill_nan_with=0.0)`, guaranteeing held-out targets never influence `x_observed` or `x_physical_observed`, and `to_model_inputs()` strips `target_physical`, `target_pollutants_physical`, `evaluation_mask`, and `target_pollutants_mask`.
2. **Natural Missingness & Auxiliary Exclusion**: Across all `12` benchmark scenarios, `0` naturally missing cells (`M_natural == 0`) and `0` auxiliary meteorological/traffic cells (`c >= 5`) have `M_target == 1`.
3. **Zero Cross-Split Observation Overlap**: Expanding all `26,187` retained windows into constituent hourly timestamps proved `|train_hours ∩ val_hours| = 0`, `|val_hours ∩ test_hours| = 0`, and `|train_hours ∩ test_hours| = 0`, separated by exact **`25.0`-hour physical timestamp gaps** (`24` skipped calendar hours on `2021-02-06` and `2021-07-21`).
4. **Exact Train-Only Normalization (`0.00e+00` Residual)**: Recomputing de-overlapped training station-hours (`16 * 18,408 = 294,528` rows in `float64`, `ddof=1`) reproduced `configs/hk_normalization_stats_v1.json` with **`0.00e+00` mean error and `0.00e+00` std error** across all `5` criteria pollutants (`pm25, pm10, no2, so2, o3`), proving zero validation/test contamination.
5. **Counterfactual Hidden-Value Invariance & Visible-Value Sensitivity**:
   - Mutating all unobserved cells (`M_observed == 0`) and `target_pollutants_physical` to `99,999.0` produced **`0` diffs** across `x_observed`, prompts, `cache_keys`, and `MockSLMContextEncoder` embeddings (`hk-a` also confirmed blind to meteorology; `hk-b` confirmed blind to traffic).
   - Adding `+1.0 degC` to a single observed temperature cell (`s=0, t=0, c=7`) immediately changed station `0`'s `cache_key` while keeping stations `1..15` identical.

### 2.2 Critical Empirical Finding: Overlapping Evaluation Windows (`Step G`)

Because `test` consists of `3,889` stride-`1h` `24`-hour sliding windows per station (`3,912` unique hours), each interior `(station, calendar_hour, pollutant)` cell appears in `24` overlapping windows. Auditing `M_target` vs. `M_observed` across all `12` frozen test masks (`16` stations combined) revealed:

| Scenario Family | Window `M_target` Cells | Unique `(s, hour, p)` Ever Hidden | Also Visible (`M_observed=1`) in Adjacent Window | Overlap Visibility % |
| :--- | :---: | :---: | :---: | :---: |
| `mcar_10` / `30` / `50` / `70` | `731,326` – `5,085,285` | `279,559` – `304,276` | `279,549` – `303,863` | **`99.86%` – `100.00%`** |
| `block_10` / `30` / `50` / `70` | `731,326` – `5,085,285` | `279,902` – `304,087` | `279,897` – `303,991` | **`99.97%` – `100.00%`** |
| `station_outage_1` / `2` / `4` | `453,636` – `1,815,340` | `303,175` – `304,105` | `303,165` – `304,069` | **`99.99%` – `100.00%`** |
| `station_outage_full` | `7,261,392` | `304,336` | `0` | **`0.00%`** |

**Mandatory Phase 4C-0 Protocol Rules Derived from This Finding**:
1. **Intended Evaluation Unit**: Independent `24`-hour synchronized multi-station window `[16, 24, C]`, matching the CTDI paper's window-level benchmark formulation.
2. **Strict Stateless Per-Window Isolation**: During benchmark inference, models and benchmark runners MUST process each test window `g` **statelessly and independently** (`DataLoader` batching allowed only when samples within a batch never attend, interpolate, KNN-search, or share memory across batch index `b`!). Maintaining cross-window recurrent state, cross-window KNN lookup tables on `test`, or station-hour prediction caches across `g` and `g+1` is **prohibited** because `99.86%–100%` of hidden targets in window `g` are unmasked in adjacent windows.
3. **No Cross-Window Prediction Averaging on Partial Masks**: Overlapping window predictions MUST NOT be averaged onto unique `(station, calendar_hour)` timelines under `mcar_*`, `block_*`, or rotating `station_outage_{1,2,4}` (valid only under `station_outage_full` or an explicitly hourly-consistent mask).
4. **Correlated Error Inference**: Confidence intervals and significance tests across test windows must use **moving-block bootstrap ($\ge 24\text{--}48\text{h}$ blocks)** rather than naive i.i.d. `N = 62,224` standard errors.

---

## 3. Scientific Context & SLM Encoder Boundaries (`Step H`)

- Verified circular wind statistics (`R`-guarded), `Asia/Hong_Kong` seasonal classification, `m/s` wind speeds, rainfall `mm` semantics, non-exclusive block/point missingness, neutral directional wind attribution (`air-mass source unverified`), and deterministic serialization across station (`[16, 128]`), batched station (`[B, 16, 128]`), and regional (`[1, 128]` / `[B, 128]`) granularities.
- **Explicit Six-Part Encoder Classification**:
  1. *Mock encoder implementation (`MockSLMContextEncoder`)*: **`IMPLEMENTED`** (`is_mock=True`, `projection_seed=42`).
  2. *Mock encoder runtime verification*: **`VERIFIED`** (deterministic software/pipeline shape & leakage testing only).
  3. *Real pretrained encoder implementation (`HuggingFaceSLMContextEncoder`)*: **`IMPLEMENTED`** (`local_files_only=True`, `trust_remote_code=False`, padding-safe pooling, `torch.no_grad().detach().clone()`).
  4. *Local pretrained model availability*: **`NOT AVAILABLE`** (`~/.cache/huggingface` absent; zero weights in workspace).
  5. *Actual pretrained SLM inference*: **`NOT VERIFIED`** (`hf.load_model()` verified to fail explicitly with `FileNotFoundError` and zero silent fallback to mock).
  6. *Future trainable projection integration*: **`PLANNED (Phase 4C-2)`** (autograd gradient path verified on synthetic frozen-backbone fixture).
