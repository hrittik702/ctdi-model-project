# Phase 4B-R.3 — Executive Summary

## 1. Initial Baseline Condition

Entering Phase 4B-R.3 (post-Phase 4B-R.2):
- Frozen Dataset v1.0 (`data/final/CTDI_AirPollution_TrainingDataset_v1.0/`) passed `46/46` SHA-256 checks, while `data/interim/` contained only `spatial_distance_matrix.npy`, an obsolete pre-Phase-2 prototype parquet (`aligned_hourly_features.parquet` containing `traffic_volume`), and three initial JSON reports.
- `data/raw/` held `682` files on disk against a hardcoded `683`-file expectation in `tests/test_experimental_dataset.py` (`test_qc12`) and `src/dataset/validate_final_dataset.py` (`Check 14`).
- `pytest` reported `66 passed, 9 failed` out of `75` tests (`8` missing `data/interim/` failures + `1` `682`-vs-`683` failure).
- Orchestrators `src/preprocessing/pipeline.py` and `src/dataset/windowing.py` still raised `NotImplementedError`.

## 2. Main Recovery & Verification Achievements

1. **Conclusively Resolved the `682` vs `683` Raw Inventory Discrepancy (Outcome B + Outcome C)**:
   - Git tree history (`1f53ec7`, `4e6a72d`, `HEAD`) matches disk `data/raw/` `682 / 682` files with zero missing or extra tracked files.
   - Cross-referencing `data/raw/traffic/source_manifest.json`, `.gitignore` (`*.zip`), and `research/Dataset/Dataset Provenance & Specifications.md` proved the missing local 683rd file was **`data/raw/traffic/ATC_TRAFFIC_DATA.zip`** (`33,710,902` bytes, SHA-256 `b2738720b17f47946cdebae2291bcb56eb0078a2603f412de13b328accfd84f7`), which was ignored by `.gitignore`, formally **`[REJECTED]`** in `Decision D02`, never used by any preprocessing script or Frozen Dataset v1.0, and already unpacked into tracked `atc_2019_2021/*` (`629` files) + `Index_20260204.xlsx`.
   - Replaced fragile `== 683` count checks with shared manifest-backed SHA-256 verification (`verify_raw_manifest()` across all `682` tracked files + historical `source_manifest.json`).
2. **Resolved Preprocessing Orchestration Placeholders**:
   - Implemented `plan_preprocessing_pipeline()` & `run_preprocessing_pipeline()` in `src/preprocessing/pipeline.py` with `dry_run` planning, prerequisite checking, isolated path support, and delegation to existing authoritative modules.
   - Implemented `create_sliding_windows()` in `src/dataset/windowing.py` delegating directly to `src/preprocessing/build_windows.py` (`construct_windows_and_masks` / `run_phase_3`), with explicit column/file guards and zero scientific algorithm duplication.
3. **Controlled Staged Recovery & Canonical `data/interim/` Restoration**:
   - Executed offline preprocessing inside `data/recovery/phase-4b-r-3/interim/` (`420,864` AQ rows, `420,864` Met rows, `2,413` sample traffic rows, `682` SHA-256 raw manifest entries, `420,864 x 14` AQ+Met aligned parquet, `(16, 16)` distance matrix `0.0` diff, `96` station-link weights).
   - Recovered exact SHA-256-matched `window_metadata.parquet`, `normalization_stats.json`, `masking_statistics.json`, and `test_benchmark_masks.parquet` from `data/final/` + deterministically regenerated `split_manifest.json` & `split_indices.parquet` into `data/interim/`.
4. **Quantified Production Reproducibility & Restored Tests**:
   - Proved **`0.0` maximum absolute difference** between `data/raw/` CSVs (`ch 0..10`) and all `418,992` frozen windows; **`0.000e+00`** max diff across all `13` channels of `FeatureNormalizer`; **bit-for-bit exact equality** across all `62,224 x 12` benchmark evaluation masks; **byte-for-byte equality** across exported metadata CSVs; and **`0.0` diff** for `spatial_distance_matrix.npy`.
   - Recovered `validate_final_dataset.py` (`15/15 PASS`) and `pytest` (`85/85 PASS`: `75` existing/updated + `10` new reproducibility tests in `tests/test_phase4b_r3_reproducibility.py`).

## 3. Remaining Unresolved Gaps & Phase Verdict

- **Blocked Upstream Re-Extraction**: Full Phase 1.1 (`extract_complete_traffic.py`, `36` monthly archives = `774,686` XMLs / `466.8M` rows on `app.data.gov.hk`), Phase 2.2 (`traffic_hourly_link_data.parquet`), Phase 2.3 (`traffic_station_hourly.parquet`), full `aligned_hourly_station_data.parquet`, and the `48` purge-day traffic hours (`1,504` excluded buffer windows in `24h_windows.parquet`) cannot be reproduced offline without downloading all 36 remote archives. Those unrecovered upstream parquets were explicitly NOT fabricated under `data/interim/`.
- **Phase Verdict**: **`PARTIAL`** *(All offline recovery, raw provenance reconciliation, orchestration, contract verification, test recovery, and Phase 4B-R.4 scientific issue handoff criteria achieved; full end-to-end upstream remote traffic archive re-extraction remains externally blocked).*
