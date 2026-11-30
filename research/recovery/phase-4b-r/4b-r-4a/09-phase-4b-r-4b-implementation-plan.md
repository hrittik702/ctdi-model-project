# 09 — Phase 4B-R.3 Test Review (`Section 20`) & Phase 4B-R.4B Implementation Plan

## 1. Comprehensive Review of Phase 4B-R.3 Test Suite (`85` Tests Across `6` Files)

Inspection of all `6` test files (`85` collected cases) and exact diffs introduced during Phase 4B-R.3 (`git diff HEAD -- tests/`) classifies the test suite strictly across five verification dimensions:

| Test File | Tests | Phase Origin | What Each Suite Actually Verifies (Verified Classification) | Audit Findings & Gaps Requiring Attention in `4B-R.4B` |
| --- | :---: | :--- | :--- | :--- |
| **`tests/test_phase4b_r2_stabilization.py`** | `46` | `4B-R.2` | **Software Behavior & Import Contract**: AST/compile clean across `41+` Python files (`0` `SyntaxWarning`), `35` active module imports, zero cwd import side effects, `ChronologicalSplitManager` gap guards (`>= 24h`), and explicit `FileNotFoundError` / `ValueError` checks. | **Sound (`0` maskings/shortcuts)**. Retains strict compile/import safety net. |
| **`tests/test_phase4b_r3_reproducibility.py`** | `10` | `4B-R.3` | **Pipeline Execution & Reproduction Contracts**: Dry-run `pipeline` checks, isolated offline execution (`clean_aq`, `clean_met`, `clean_traffic`, `temporal_alignment`, `spatial_distance_matrix`, `compute_spatial_weights`), synthetic deterministic window/firewall roundtrip, `verify_raw_manifest(682)`, and offline parity between regenerated `aligned_air_met_hourly.parquet` + `FeatureNormalizer` + `ExperimentalMaskGenerator` vs `CTDI_AirPollution_TrainingDataset_v1.0` (`max_abs_diff = 0.0`). | **Sound (`0` fabricated mocks under prod paths)**. Confirms `ch 0..10`, norm stats, & all `12` test masks offline, while explicitly marking upstream 36-month `extract_complete_traffic` as external dependency (`RuntimeError` unless `include_remote_traffic=True`). |
| **`tests/test_experimental_dataset.py`** | `12` | Historical + `4B-R.3` | **Structural Integrity & Manifest Verification**: Zero duplicate window IDs, monotonic timestamps, `[66..83]` channel order (`rainfall` at index 8), split non-overlap (`25h`), `13` channels Z-score stats, target firewall, and raw immutability. **R.3 diffs reviewed**: (1) `test_qc04_05` and `test_qc13` added frozen-package fallback (`FINAL_DIR/train/X_train.parquet`, `FINAL_DIR/test/M_natural_test.parquet`) when transient `data/interim/windows/{24h_windows,missingness_masks}.parquet` are absent, **with explicit assertions (`window_id == 0`, `len == 62224`, `np.array_equal` on sorted `window_id`)**; (2) `test_qc12` replaced brittle local count `== 683` with manifest-backed SHA-256 verification via `verify_raw_manifest()` across `682` tracked files + `source_manifest.json` (preserving audit record of why `683rd` local `ATC_TRAFFIC_DATA.zip` was `[REJECTED]` & gitignored). | **Legitimate & Audit-Safe (`0` silent downgrades)**. **Gap**: None of the `12` checks inspect `S02` (`traffic_speed <= 111`, `congestion <= 0.54`) or `S03` (`idw_weight_local`) scientific invariants! |
| **`tests/test_teammate_consumption.py`** | `6` | Original | **Self-Contained Package Contract**: `.npz` shapes/keys (`['X']`, `['M_natural']`), `normalization_stats.json` roundtrip (`num_samples=294528`), schema/station/split counts, mask firewall, and internal `package_files` check. | **Sound structural check**. Does NOT verify sorted `[66..83]` alignment between `X_*.npz` and `station_metadata.csv` (`S10`). |
| **`tests/test_api_endpoints.py`** | `6` | Original | **FastAPI Basic Endpoint Smoke**: Checks `/`, `/api/health`, `/api/stations`, `/api/metadata`, sample `1797` (`CW != CB`), and `18390` buffer handling. | **Critical Coverage Blind Spot (`R-08` / `R-13`)**: Only tests window `1797` (which has `0` NaNs) and ignores `api.py:290` `ValueError` JSON serialization crash on windows with natural NaNs (e.g., `CB` window `0`) AND ignores `api.py:280` timestamp offset bug when `lookup_wid` shifts across buffers! |
| **`tests/test_context.py`** | `5` | Original + `4B-R.3` | **Context Feature & MockSLM Scaffolding**: Nominal descriptor labels, `build_context` on real window `0`, `audit_leakage`, and `MockSLMContextEncoder` gradient flow. **R.3 diff reviewed**: `test_context_builder_with_real_window` falls back to `FINAL_DIR/train/{X,M_natural}_train.parquet` joined by `window_id == 0` with explicit assertion `window_id == 0`. | **Major Scientific Validity Gap (`R-07`/`R-11`)**: Tests *only* clean single-sector inputs `(4.0, 45.0)` and `month=1`. Never tests circular wrap (`[359, 1] -> 0°`), missing `year/month` with `start_timestamp="2019-01-01..."`, mixed block+point gaps, or Z-score input guards! |

### Missing Upstream / Scientific Coverage Summary
1. **Unverified Offline Upstream Stages (`phase1_1`–`phase2_3`)**: `extract_complete_traffic.py`, `validate_complete_traffic.py`, `traffic_hourly_aggregation.py`, `run_traffic_spatial_mapping()`, `build_aligned_dataset()`, and `validate_alignment()` have zero unit tests on synthetic multi-month fixture data verifying post-concat `(link_id, hourly_timestamp)` deduplication and weight-sum normalization (`S02`).
2. **Unverified Phase 4C Prerequisites**: Zero tests exist yet for `[B, 16, 24, C]` synchronized batch collation, `spatial_distance_matrix.npy` `[66..83]` alignment, or `src/evaluation/metrics.py` (`NotImplementedError`).

---

## 2. Prioritized `Phase 4B-R.4B` Implementation Plan (Authorized Next Phase)

*(Strictly sequenced to eliminate every scientific defect, code bug, API/UI discrepancy, and spec conflict cleanly WITHOUT corrupting `CTDI_AirPollution_TrainingDataset_v1.0` SHA-256 integrity.)*

### Workstream 1 — Upstream Traffic Root-Cause & Preprocessing Pipeline Fixes (`P0`)
- **`src/preprocessing/traffic_hourly_aggregation.py`**: Add post-concat `.groupby(["link_id", "hourly_timestamp"])` weighted/arithmetic aggregation + `assert` zero duplicate `(link_id, hourly_timestamp)` keys before serializing `traffic_hourly_link_data.parquet` (eliminating `S02` at source for any future archive rebuild).
- **`src/preprocessing/traffic_spatial_mapping.py`**: Normalize realized station-hour sums by realized `sum(idw_weight)` (`assert` `sum(idw_weight) ≈ 1.0` where `contributing_links_count == len(georef_links)`), optionally export both `global` and `local_10km` masked columns with explicit provenance.

### Workstream 2 — Scientific Runtime Dataset Loader & Collator in `src/dataset/` (`P0`)
- Create a unified, well-tested Hong Kong dataset module (e.g., `src/dataset/loader.py`) supporting:
  1. `clean_doubled_traffic: bool = True`: exact deterministic `/2.0` correction on the `36` doubled timestamps (`35` month-end `23:00` + `2020-09-30 13:00`) using `window_metadata.parquet` timestamps.
  2. `feature_config`: clean explicit selector for **`Config A` (`5ch`)**, **`Config B` (`11ch`, AQ+Met)**, and **`Config C` (`13ch`, AQ+Met+Traffic)** + optional `mask_remote_traffic: bool` (`idw_weight_local <= 10 km`).
  3. **Recomputed Train-Only `FeatureNormalizer`**: compute & verify clean `Config C` normalization stats alongside frozen `v1.0` stats (`0.0` diff on channels `0..10`).
  4. **Synchronized Network Collator (`[B, 16, 24, C]`) + Spatial Matrix Helper**: deterministic grouping by `start_timestamp` sorted by ascending `station_id` (`[66..83]`, shapes `(18385, 16, 24, C)`, `(3913, ...)`, `(3889, ...)`) paired with verified `16x16` Haversine `spatial_distance_matrix` in exact `[66..83]` node order (`max_abs_diff = 0.0` vs `data/interim/spatial_distance_matrix.npy`).

### Workstream 3 — Context Synthesis Repairs (`src/context/context_features.py`, `P0`)
- Replace arithmetic `np.nanmean(wd)` with true circular mean `np.degrees(np.arctan2(sin_m, cos_m)) % 360.0` (`R-07` / `S05`).
- Add `start_timestamp` calendar fallback when `year`/`month`/`day`/`start_hour` integers are absent or `0` (`R-11`).
- Fix `describe_missingness` block detection (`max_contiguous_run >= 3` rather than `np.all(np.diff == 1)`) so mixed block + point outages are detected properly.
- Add explicit `require_physical_units=True` / range sanity guard rejecting Z-scored inputs fed accidentally into physical HKO thresholds.
- Confirm `describe_wind` remains strictly in native **`m/s`** matching `X_*.npz`.

### Workstream 4 — FastAPI Backend & React Frontend Bug Fixes (`api.py`, `frontend/`, `P1`)
- **`api.py:290`**: Replace `[round(float(val), 2) ...]` with `None if np.isnan(val) else round(float(val), 2)` so windows containing natural `NaN`s (e.g., `CB` window `0`) return valid JSON instead of HTTP 500 `ValueError` (`R-08`).
- **`api.py:280`**: Derive displayed `timestamps` from `lookup_wid` (`actual_offset = lookup_wid - base_wid`) rather than clamped `window_idx` when buffer-fallback triggers (`R-13`).
- **`frontend/src/constants/datasetContract.js:27` & `frontend/src/views/SettingsView.jsx:451`**: Fix `419,496 -> 420,496` (`S09`), document `6`-link proxy limitation accurately, and verify `npm run build`.

### Workstream 5 — Canonical Documentation Reconciliation & Errata Pass (`research/`, `P0/P1`)
- Rewrite [`Final Training Dataset v1.0.md`](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Final%20Training%20Dataset%20v1.0.md) (`CO`->`O3`, channel order, `["X"]`/`["M_natural"]`, actual `normalization_stats.json`, `6` links vs `632`, unnormalized storage + `overview.ipynb` erratum note).
- Correct [`Phase 4C Training Data Manifest.md`](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Phase%204C%20Training%20Data%20Manifest.md) (`Tap Mun (#76)` vs `North`, `420,496` vs `419,496`, buffer timestamps).
- Publish **Canonical Architecture-to-Dataset Contract Addendum** reconciling: `0h` alignment (`S04`, revoking `2026-09-14` `+1h` rule), `wind_speed` in `m/s` (`S05`), `d_diff = 128` (`S07`), `M_target` (`1=hidden`) vs `M_eval`, physical-space denormalization inside `L_nonneg` & `L_photo`, `[B, 16, 24, C]` batching, and seeds `[42, 123, 2026]`.
- Update stale `wind_speed km/h` claims across `CTDI Dataset Consistency Matrix.md`, `Phase 2`/`Phase 3` errata notes without erasing audit history.

### Workstream 6 — Expanded Automated Test Suite (`tests/`, `P0`)
Add dedicated non-mocked unit & contract tests covering:
- `test_context_circular_wind_wrap`, `test_context_timestamp_fallback`, `test_context_mixed_outage`, `test_context_zscore_guard`.
- `test_api_nan_window_serialization` (explicitly hitting `CB` window `0` with natural `NaN`s) & `test_api_buffer_lookup_timestamps`.
- `test_traffic_aggregation_month_boundary_dedup` & `test_spatial_mapping_weight_normalization` (synthetic multi-month overlap fixture testing exact `S02` fix!).
- `test_synchronized_16station_collator_and_spatial_matrix` (`[66..83]` node correspondence, zero NaN firewall violations across `Config A/B/C`).

### Phase 4B-R.4B Completion Acceptance Gates
1. `46/46` Frozen `v1.0` `SHA256SUMS` pass untouched (`0` modifications to `v1.0` binaries).
2. `src/dataset/validate_final_dataset.py`: `15/15` checks pass.
3. Full `pytest -p no:cacheprovider -v tests/` passes **100%** including all new scientific/API/context regression tests (`>= 95+` tests, `0` skipped/xfailed).
4. `frontend` `npm run build` succeeds cleanly with `420,496` window count.
5. All Phase 4C blocker specs (`d_diff`, loss denorm, `M_target`, `Config A/B/C`, `0h` alignment) are signed off in a single unambiguous addendum — clearing **Phase 4B-R.5 / Phase 4C baseline reconstruction (`src/evaluation/metrics.py` + HK baselines)**.
