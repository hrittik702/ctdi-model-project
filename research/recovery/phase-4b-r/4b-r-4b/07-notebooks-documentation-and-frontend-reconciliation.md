# Phase 4B-R.4B — Notebooks, Documentation & Factual Frontend Reconciliation (`D06`, `D07`, `D08`)

## 1. Executed Analytical Notebook
Created and executed via `nbclient` (`ipykernel` under `.venv`):
- Path: `research/Dataset/Analysis/hong_kong_dataset_overview_corrected.ipynb` (`485,376` bytes, saved with live executed figures and tables)
- Explicitly states that it **supersedes** frozen `data/final/CTDI_AirPollution_TrainingDataset_v1.0/overview.ipynb` without mutating the frozen archive.
- Demonstrates contract validation, 13-channel schema (`m/s` wind speed), `418,992 / 420,496` vs `18,385 / 3,913 / 3,889` group accounting, deduplicated unique train station-hour distributions, missingness breakdown (domain, station, diurnal nominal `(hour+1)%24`), before/after `S02` `/2.0` distributions (`154.54 -> 77.91 km/h` max in test), `hk-a`/`hk-b`/`hk-c`/`hk-c-local-mask-v1` comparisons, `(16, 16)` distance heatmap, `log1p` rainfall normalization comparison, and `HongKongSpatialTemporalDataset` default `[B, 16, 24, 11]` DataLoader batching + zero-leakage firewall.

---

## 2. Research Documentation & Usage Guide Reconciliation
Historical audit/checkpoint/decision documents were **never erased**; dated Phase 4B-R.4B reconciliation or supersession notices were appended/prepended across:
- `README.md` & `research/MASTER_RESEARCH_DOCUMENT.md` & `research/research_status.md`
- `research/Dataset/Final Training Dataset v1.0.md` (fixed swapped `wind_direction`/`wind_speed` indices `9`/`10` and `traffic_congestion` name)
- `research/Dataset/Phase 4C Training Data Manifest.md` (corrected `419,496 -> 420,496` + added `hk-b` default & `hk-c` `/2.0` note)
- `research/Dataset/{Canonical Dataset Definition,CTDI 13-Channel Specification,CTDIDataset Specifications,CTDI Dataset Consistency Matrix,Dataset Provenance & Specifications,Spatial Alignment & Network Geometry,Temporal Coverage & Calendar Accounting}.md`
- `research/Decisions/{Dataset Decisions,Preprocessing Decisions}.md`
- `research/Checkpoints/{2026-09-14,2026-09-17_phase_2}.md` (`2026-09-14.md` carries Partial Supersession Notice revoking Section 4 blanket `+1h` shift per **D06**)
- `research/Experiments/{Experimental Dataset Construction & Masking Protocol,Experimental Training Protocol}.md` (reconciled `rainfall` `log1p` stats `0.1275 / 0.3129` matching `normalization_stats.json`, seeds `[42, 123, 2026]`, `hk-b` default)
- Created teammate/Phase 4C usage guide: `research/Dataset/HK_DATASET_USAGE_GUIDE.md`

---

## 3. Factual Frontend Metadata Fix (`419,496 -> 420,496`)
Per Decision **D08**:
- Updated `frontend/src/constants/datasetContract.js` (`total_windows: 420496`)
- Updated `frontend/src/views/SettingsView.jsx` (`420,496`)
- Kept `api.py` and `frontend/dist/` untouched.
- Verified production Vite compilation via isolated build output into `data/recovery/phase-4b-r-4b/frontend_dist_check` (`✓ built in 3.34s`).
