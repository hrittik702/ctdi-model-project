# Phase 4B-R.4B — Runtime Traffic Transformations & Idempotence Guards (`D04`, `D05`, `D10`)

## 1. Non-Mutating Runtime Philosophy (`D10`)
Frozen `data/final/CTDI_AirPollution_TrainingDataset_v1.0/` remains cryptographically untouched (`46/46` `SHA256SUMS`). Corrections for traffic configurations (`hk-c` and `hk-c-local-mask-v1`) execute deterministically at dataset load/normalization time in `src/dataset/transformations.py`.

---

## 2. Historical `S02` Double-Aggregation Fix (`hk-traffic-double-aggregation-fix-v1`)
- **Authoritative Timestamp Spec**: `configs/hk_traffic_anomaly_timestamps_v1.json` generated from Phase 4B-R.4A evidence CSV `research/recovery/phase-4b-r/4b-r-4a/analysis/s02_doubled_timestamps.csv`.
- **Exact Scope**:
  - `36` affected timestamps (`35` month-end `23:00:00` transitions + `2020-09-30 13:00:00`)
  - Canonical timestamp-list SHA-256: `9898d5ffd8ee38577ffb61210d8468c8f40dc20fd9d89eff89f6552322fa2ec3`
  - `576` unique station-hours across frozen splits:
    - **Train**: `26` timestamps -> `9,760` affected windows (`9,984` valid timesteps, `19,968` channel cells)
    - **Val**: `5` timestamps -> `1,920` affected windows (`1,920` valid timesteps, `3,840` channel cells)
    - **Test**: `5` timestamps -> `1,920` affected windows (`1,920` valid timesteps, `3,840` channel cells)
- **Operation**: Divides finite `traffic_speed` and `traffic_congestion` entries matching any of the 36 calendar hours across `(N, 24)` window timesteps by `2.0`, leaving natural `NaN`s untouched.
- **Explicit Empirical Caveat**: Documented in `configs/hk_traffic_anomaly_timestamps_v1.json`, `configs/hong_kong_dataset_contract.json`, `HongKongSpatialTemporalDataset.transformation_reports`, and `hong_kong_dataset_overview_corrected.ipynb` as an evidence-supported runtime reconstruction pending offline archival re-extraction (**D11**).

---

## 3. Experimental Local-Radius Proxy Mask (`hk-local-radius-traffic-mask-v1`)
- **Motivation (`D05`)**: Only `6` road links (`Cross-Harbour`, `Eastern`, `Western` harbour crossings) possess georeferenced coordinates (`traffic-speed-info.csv`); `5` monitoring stations (`69, 70, 76, 78, 82`) lie `17.18–24.74 km` away (`>10 km`).
- **Behavior**: Applied strictly inside experimental variant `hk-c-local-mask-v1`. Sets `traffic_speed` and `traffic_congestion` at remote stations `[69, 70, 76, 78, 82]` to `np.nan` and clears `natural_observation_mask` bits to `0`, never substituting fabricated `0.0` values.
- **Urban Caveat**: Retains explicit documentation that unmasked urban/suburban stations still reflect the global 6-link harbour tunnel proxy (not 632-link local IDW).

---

## 4. Non-Value-Based Idempotence Guards
Both `apply_traffic_double_aggregation_fix()` and `apply_local_radius_traffic_mask()` accept and return an immutable provenance ledger tuple `applied_transformations`. Re-invoking either transform when its ID is already present raises `RuntimeError` immediately regardless of numeric tensor values — preventing silent repeated `/2.0` halving under overlapping windows or chained calls.
