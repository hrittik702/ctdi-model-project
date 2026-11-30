# Phase 4B-R.4B — Executive Summary

## 1. Mission & Scope
Phase 4B-R.4B implemented the approved scientific corrections, versioned dataset contracts, upstream preprocessing safeguards, synchronized `[B, 16, 24, C]` spatial-temporal loader, configuration-aware normalization artifacts, executed analytical overview notebook, documentation reconciliations, and regression test suite derived from the Phase 4B-R.4A scientific investigation (`D01–D12`).

Frozen source and training assets (`data/raw/**`, `data/final/CTDI_AirPollution_TrainingDataset_v1.0/**`) were kept bit-for-bit untouched. Context feature extraction (`src/context/`) and Phase 4C ML training/evaluation were explicitly excluded per Decision **D12**.

---

## 2. Decisions D01–D12 Implementation Matrix

| ID | Approved Decision | Implemented Deliverable / Verification | Status |
| :--- | :--- | :--- | :---: |
| **D01** | Default HK config = `hk-b` (`11` ch: pollutants + met, no traffic) | `DEFAULT_CONFIGURATION_ID = "hk-b"` in `src/dataset/configurations.py`, `hk_dataset.py`, `contract.py` | **COMPLETE** |
| **D02** | Retain `hk-a` (`5` pollutant ch) | Registered in `build_configuration_registry()` and supported in `HongKongSpatialTemporalDataset` | **COMPLETE** |
| **D03** | Retain `hk-c` (`13` ch with corrected traffic) as optional ablation | Registered with `[hk-traffic-double-aggregation-fix-v1]` and train-only traffic stats | **COMPLETE** |
| **D04** | Fix upstream duplicate aggregation & IDW + runtime `/2.0` fix with caveat | `traffic_hourly_aggregation.py`, `traffic_spatial_mapping.py`, `src/dataset/transformations.py`, `configs/hk_traffic_anomaly_timestamps_v1.json` | **COMPLETE** |
| **D05** | Document 6-link harbour proxy & separate >10 km variant | `hk-c-local-mask-v1` applies `hk-local-radius-traffic-mask-v1` (stations `69, 70, 76, 78, 82` masked `NaN / 0`) | **COMPLETE** |
| **D06** | Retain `0h` join & supersede 2026-09-14 blanket `+1h` mandate | `TEMPORAL_ALIGNMENT_CONTRACT` (`join_shift_hours=0`) + supersession banners in docs & `2026-09-14.md` | **COMPLETE** |
| **D07** | Canonical `wind_speed` unit = `m/s` | `EXPECTED_SOURCE_UNITS["wind_speed"] = "m/s"`, `hk_normalization_stats_v1.json`, doc reconciliation | **COMPLETE** |
| **D08** | Reconcile notebooks, research docs & factual `420,496` UI count | `hong_kong_dataset_overview_corrected.ipynb`, `HK_DATASET_USAGE_GUIDE.md`, `datasetContract.js`, `SettingsView.jsx` | **COMPLETE** |
| **D09** | Synchronized `[B, 16, 24, C]` loader (`18,385 / 3,913 / 3,889`) | `src/dataset/spatial.py` (`[66, 69..83]` + `(16, 16)` matrix) & `src/dataset/hk_dataset.py` | **COMPLETE** |
| **D10** | Preserve frozen `v1.0`; version runtime contracts in `configs/` | `configs/{hong_kong_dataset_contract,hk_spatial_contract_v1,hk_normalization_stats_v1,hk_traffic_anomaly_timestamps_v1}.json` | **COMPLETE** |
| **D11** | Postpone bulk 36-month traffic archive re-download | `hk-a`/`hk-b` run 100% offline; empirical caveats documented in code, contract & notebook | **COMPLETE** |
| **D12** | Defer `src/context/` to 4B-R.5 & modeling to 4C | `src/context/`, `tests/test_context.py`, `src/models/`, `src/evaluation/`, `api.py`, `frontend/dist/` untouched | **ENFORCED** |

---

## 3. Versioned Runtime Artifacts Created (`configs/`)

| Artifact File | SHA-256 Digest | Bytes | Role |
| :--- | :--- | :---: | :--- |
| `configs/hong_kong_dataset_contract.json` | `c2dcf011ce16b0d0e4d8dcb63033d7be63c9837ac690a7621d43969e8f6cd71a` | `32,961` | Master machine-readable HK dataset contract |
| `configs/hk_traffic_anomaly_timestamps_v1.json` | `8a0594c0114485c2bc9191e33a619c398d7a60ea8140480511dc5fde9013371b` | `2,266` | Exact `36` doubled timestamps (`576` unique station-hours) |
| `configs/hk_spatial_contract_v1.json` | `2f9df9f150d797c71efe5b0d04c6e6ca9e608bc5fc93d368e82b66eaa8026c95` | `8,529` | Sorted 16-station metadata & `(16, 16)` Haversine matrix |
| `configs/hk_normalization_stats_v1.json` | `64ad3db8e94578bedb83011d550fa093592f001fbbbc73a10ab5f9022128f890` | `19,529` | Train-only stats for all `5` registered configurations |
