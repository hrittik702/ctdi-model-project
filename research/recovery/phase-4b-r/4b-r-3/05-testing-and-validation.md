# Phase 4B-R.3 — Testing, Validation & Discrepancy Reconciliation Report

## 1. Reconciliation of Phase 4B-R.2 Failure Count Reporting

- In Phase 4B-R.2 (`75` collected tests), `pytest` reported **`66 passed, 9 failed`**.
- `03-integrity-and-handoff.md:16` summarized the `8` missing-interim failures with the shorthand range `test_qc01–test_qc05`, which reads like `5` tests (`1 + 5 + 3 = 9` missing-interim tests instead of `8`).
- Exact node reconciliation in `tests/test_experimental_dataset.py` confirms **`test_qc04_and_05_window_dimensions_and_channel_ordering`** is **one** pytest function checking both QC04 and QC05:
  - Missing `data/interim/` failures (`8` tests): `test_context_builder_with_real_window` (`1`), `test_qc01_no_duplicate_window_ids`, `test_qc02_zero_split_overlap_and_purge_buffers`, `test_qc03_chronological_ordering`, `test_qc04_and_05_window_dimensions_and_channel_ordering`, `test_qc10_train_normalization_statistics_only`, `test_qc13_artifact_test_benchmark_masks_integrity`, `test_qc14_log1p_rainfall_normalization_roundtrip` (`7` in `test_experimental_dataset.py`).
  - Raw count discrepancy failure (`1` test): `test_qc12_raw_data_immutability` (`682` vs `683`).
  - Total: `8 + 1 = 9` exact failures in Phase 4B-R.2.

## 2. Restoration of Test Prerequisites & Assert-Equivalence Audits

No failing assertions were deleted, weakened, masked with unconditional skips, or passed via synthetic mocks pretending to verify full datasets:
1. **`test_qc01`, `test_qc02`, `test_qc03`, `test_qc10`, `test_qc14`** (`5` tests): Restored via SHA-256-verified `window_metadata.parquet`, `normalization_stats.json`, and deterministic `split_indices.parquet` under `data/interim/`.
2. **`test_qc12_raw_data_immutability`** (`1` test) & **`validate_final_dataset.py` Check 14**: Replaced hardcoded `== 683` check (broken only by gitignored `[REJECTED]` `ATC_TRAFFIC_DATA.zip`) with shared `verify_raw_manifest()` validating every SHA-256 across all `682` tracked raw files + historical `data/raw/source_manifest.json`.
3. **`test_qc04_and_05`, `test_qc13`, and `test_context_builder_with_real_window`** (`3` tests): When purged upstream `24h_windows.parquet` / `missingness_masks.parquet` are absent, these tests explicitly resolve the **identical** physical data verified in Step D:
   - Row `0` (`window_id == 0`) from frozen `train/X_train.parquet` and `train/M_natural_train.parquet` (matching `SHAM SHUI PO` `2019-01-01 00:00..23:00` bit-for-bit).
   - Test natural masks (`62,224` windows, `7,261,392` eligible cells) from frozen `test/M_natural_test.parquet`, preserving exact `window_id` alignment checks against `test_benchmark_masks.parquet`.

## 3. New Reproducibility & Orchestration Regression Suite (`tests/test_phase4b_r3_reproducibility.py`)

Added `10` new focused tests separating fixture/unit checks (`8`) from production integration checks (`2`):
- `test_raw_manifest_generation_and_tamper_detection` (missing, modified, and unexpected raw file detection)
- `test_pipeline_plan_prerequisites_and_safe_failure` (`dry_run` isolation, `FileNotFoundError`, network guard `RuntimeError`, unknown stage `ValueError`)
- `test_orchestrator_and_windowing_imports_have_no_side_effects`
- `test_windowing_orchestrator_validation_and_dry_run`
- `test_temporal_alignment_missing_input_guard`
- `test_offline_pipeline_never_targets_frozen_package`
- `test_deterministic_offline_pipeline_execution_on_fixture`
- `test_deterministic_window_and_mask_firewall_fixture`
- `test_prod_raw_manifest_and_source_manifest_parity`
- `test_prod_recovered_interim_and_frozen_package_consistency`

Also updated `test_placeholder_modules_raise_not_implemented_explicitly` in `tests/test_phase4b_r2_stabilization.py` to match the resolved contracts of `create_sliding_windows` and `run_preprocessing_pipeline` while keeping `compute_imputation_metrics()` raising `NotImplementedError`.

## 4. Before vs. After Test Results Summary

| Check Suite | Before Phase 4B-R.3 | After Phase 4B-R.3 |
| --- | --- | --- |
| Full `pytest` run (`tests/`) | `75` collected, `66` passed, `9` failed | **`85` collected, `85` passed, `0` failed, `0` skipped, `0` errors** |
| `validate_final_dataset.py` (`15` assertions) | Blocked (`FileNotFoundError` / `683` raw count) | **`15/15 PASSED`** |
| `sha256sum -c checksums/SHA256SUMS` | `46/46 OK` | **`46/46 OK`** |
