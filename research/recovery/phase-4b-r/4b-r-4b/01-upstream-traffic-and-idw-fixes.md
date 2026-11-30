# Phase 4B-R.4B — Upstream Traffic Aggregation & Spatial IDW Fixes (`D04`, `D05`)

## 1. Root Causes Identified in Phase 4B-R.4A
1. **Unreconciled Month-Boundary Link-Hour Duplicates (`S02`)**: `aggregate_complete_traffic_hourly()` concatenated monthly tables directly without reconciling overlapping month-boundary snapshots (`35` month-end `23:00` transitions plus `2020-09-30 13:00`). Subsequent downstream `.sum()` operations doubled affected values up to `154.54 km/h` and `0.8351` congestion.
2. **Unnormalized Spatial IDW Summation (`S02` + Missing Link Bias)**: `project_traffic_to_stations()` summed `weighted_speed` and `weighted_congestion` directly while dropping `np.nan`, implicitly dividing by `sum(all 6 weights)` (via pre-normalized weights) or `0` -> fabricating attenuated speeds when a link was absent, or summing duplicate rows!

---

## 2. Implemented Upstream Fixes

### 2.1 `src/preprocessing/traffic_hourly_aggregation.py`
Added:
- `validate_unique_link_hours(df)`: Fails explicitly with `ValueError` if any `(link_id, hourly_timestamp)` duplicates exist.
- `_all_rows_equivalent(group)` & `_weighted_channel_mean(values, counts)`: Helper functions for deterministic duplicate reconciliation without NaN leakage or count fabrication.
- `consolidate_monthly_link_hours(df_concat, *, allow_weighted_partial_merge=True)`:
  1. Passes unique `(link_id, hourly_timestamp)` rows through untouched.
  2. Collapses identical duplicate aggregates safely to one row (`identical_rows_removed`).
  3. Merges distinct partial-hour splits strictly via positive `observation_count`-weighted arithmetic mean (`weighted_merged_keys`), logging `excess_count_ambiguity_keys` diagnostics when summed counts exceed nominal `30`.
  4. Fails loudly with `ValueError` if duplicate records lack positive finite `observation_count` or when `allow_weighted_partial_merge=False`.
- Wired `consolidate_monthly_link_hours()` and `validate_unique_link_hours()` directly into `aggregate_complete_traffic_hourly()`, along with safe empty-DataFrame filtering prior to `pd.concat`.

### 2.2 `src/preprocessing/traffic_spatial_mapping.py`
Updated `project_traffic_to_stations(df_weights, df_hourly=None, *, use_local_radius=False)`:
- Calls `validate_unique_link_hours(df_hourly_src)` prior to spatial join.
- Validates all spatial weights are finite and non-negative.
- Computes independent numerators and realized finite-weight denominators separately for `traffic_speed_hourly` (`_spd_wsum / _spd_wt`) and `traffic_congestion_hourly` (`_cng_wsum / _cng_wt`).
- Normalizes strictly via `np.divide(..., out=np.full_like(..., np.nan), where=wt > 0.0)` so missing links yield unbiased realized-weight averages and zero-weight denominators (e.g. `use_local_radius=True` at remote stations `>10 km`) emit explicit `np.nan` — never fabricated `0.0`.
- Checks finiteness against `inf` and deterministically sorts output rows by `["station_id", "timestamp"]`.
- Eliminated `inplace=True` pandas deprecation warnings cleanly.
