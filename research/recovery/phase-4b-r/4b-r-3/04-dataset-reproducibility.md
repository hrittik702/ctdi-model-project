# Phase 4B-R.3 — Frozen Dataset Contract Verification & Reproducibility Report

## 1. Frozen Dataset v1.0 Contract Verification (`data/final/CTDI_AirPollution_TrainingDataset_v1.0/`)

Direct inspection and `src/dataset/validate_final_dataset.py` (`15/15 PASS` in `5.34s`) plus `sha256sum -c checksums/SHA256SUMS` (`46/46 OK`) verified:

- **Tensors & Keys**:
  - `train/X_train.npz`: `(294160, 24, 13)` `float32`, keys `['X', 'window_id', 'station_id']`; `M_natural_train.npz`: `(294160, 24, 13)` `uint8`, `NaN == (M == 0)` (`True`).
  - `validation/X_val.npz`: `(62608, 24, 13)` `float32`, keys `['X', 'window_id', 'station_id']`; `M_natural_val.npz`: `(62608, 24, 13)` `uint8`, `NaN == (M == 0)` (`True`).
  - `test/X_test.npz`: `(62224, 24, 13)` `float32`, keys `['X', 'window_id', 'station_id']`; `M_natural_test.npz`: `(62224, 24, 13)` `uint8`, `NaN == (M == 0)` (`True`).
- **Physical Units & Channels**: Stored unnormalized on disk across the canonical 13 channels (`pm25, pm10, no2, so2, o3, pressure, relative_humidity, temperature, rainfall [index 8], wind_direction, wind_speed, traffic_speed, traffic_congestion`) and ordered monotonically by ascending `station_id` (`[66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]`).
- **Window Count Reconciliation**:
  - Aligned hourly grid: `16 stations x 26,304 hours = 420,864` station-hours.
  - Sliding 24-hour windows (stride `1`, no cross-station boundaries): `16 x (26,304 - 24 + 1) = 420,496` windows (`window_id` `0..420495` in `metadata/window_metadata.parquet`).
  - Retained vs Purged Partition Sum: `294,160 (train) + 752 (buffer_train_val: 2021-02-06) + 62,608 (val) + 752 (buffer_val_test: 2021-07-21) + 62,224 (test) = 420,496`. Retained across split tensors = **`418,992`** (`1,504` excluded across two `25.0h` physical separation buffers).
- **Test Evaluation Masks**: All 12 scenarios (`mcar_{10..70}`, `block_{10..70}`, `station_outage_{1,2,4,full}`) store `['M_target', 'M_target_pollutants', 'window_id', 'station_id']` across `62,224` windows (`7,261,392` eligible target cells): **`0` overlap with `M_natural == 0`** and **`0` masked cells on exogenous channels (`ch >= 5`)**.
- **Spatial Distance Matrix Provenance**: `data/interim/spatial_distance_matrix.npy` (`(16, 16) float32`, zero diagonal, symmetric) matches Haversine distances recomputed from sorted `station_id` coordinates `[66..83]` with **`0.0` max abs diff**. It was omitted from `CTDI_AirPollution_TrainingDataset_v1.0` simply because `src/dataset/build_final_package.py` only copied metadata CSVs/JSONs/`window_metadata.parquet` (note `metadata/station_metadata.csv` rows are ordered `[80, 73, 74, 66, ...]`, not `[66..83]`).

## 2. Independent Reproduction Scope & Quantitative Results

| Reproduction Scope | Methodology | Observed Outcome | Classification |
| --- | --- | --- | --- |
| Phase 1 AQ, Met, Sample Traffic (`420,864` / `2,413` rows) | Re-ran `clean_{air_quality,meteorology,traffic}` into `data/recovery/phase-4b-r-3/interim/` | Exact row counts, exact `55,876` AQ NaNs, exact CSV byte sizes (`23,753,080` / `25,460,811` / `262,635` B); CSV SHA-256 differs from historical Pandas serialization | **Numerical / Logical Reproduction** |
| Phase 2.1 AQ + Met Grid & `spatial_distance_matrix.npy` | Re-ran `temporal_alignment` + Haversine calculation & compared against frozen `X_{train,val,test}.npz[:, :, :11]` | `(420864, 14)`; `nan_match=True`, **`max_abs_diff = 0.0`** across all `418,992` frozen split windows; **`0.0`** matrix diff | **Exact Numerical Reproduction** |
| Phase 4B Train Normalization (`294,528` hours, `13` channels) | Stitched train traffic `X_train[:, :, 11:13]` (`0.0` window-overlap diff) with raw AQ/Met (`<= 2021-02-05 23:00:00`) and ran `FeatureNormalizer.fit_from_dataframe()` | **`max_abs_diff = 0.000e+00`** across all 13 channels & all summary statistics vs `metadata/normalization_stats.json` | **Exact Numerical Reproduction** |
| Phase 4B Benchmark Mask Suite (`62,224 x 12` scenarios) | Re-ran `ExperimentalMaskGenerator` loop across `M_natural_test.parquet` + `test` `window_metadata` | **`np.array_equal == True`** (bit-for-bit identical) across every window & all `12` columns of `test_benchmark_masks.parquet` | **Exact Bit-for-Bit Matrix Reproduction** |
| Phase 4 Package Metadata CSVs | Executed `build_{channel_schema,station_metadata,split_manifest}_csv` into `data/recovery/phase-4b-r-3/candidate_package/metadata/` | All `3` CSV files matched frozen package bytes **100% identically (`True`)** | **Exact Byte-for-Byte Reproduction** |
| Phase 1.1–2.3 Complete 466.8M-row Traffic Extraction & `48` Purge Hours (`2021-02-06`, `2021-07-21`) | Inspected local disk (`36` monthly archives & `traffic_hourly_link_data.parquet` absent; requires external DATA.GOV.HK bulk XML download) | Cannot verify full upstream extraction of Channels `11–12` or the `1,504` excluded buffer windows offline | **Blocked / Unverified Upstream** |

## 3. Overall Reproducibility Verdict

**Classification**: **`PARTIAL REPRODUCIBILITY`**<br>
Every offline data source (`data/raw/`), Phase 1–2.1 transformation, spatial matrix, `ch 0..10` split window content, `13`-channel train normalization stats, metadata schemas, and all `62,224 x 12` evaluation masks reproduce with `0.0` numerical discrepancy against `CTDI_AirPollution_TrainingDataset_v1.0`; end-to-end upstream traffic link aggregation (`466.8M` rows -> `traffic_hourly_link_data.parquet` and `48` purged buffer hours) remains blocked on absent external bulk XML archives.
