# Phase 4B-R.6 — Frontend Reconciliation (`Step N`)

**Modified Frontend Files:** [`frontend/src/constants/datasetContract.js`](../../../../frontend/src/constants/datasetContract.js), [`frontend/src/services/api.js`](../../../../frontend/src/services/api.js), [`frontend/src/services/windowCache.js`](../../../../frontend/src/services/windowCache.js), [`frontend/src/App.jsx`](../../../../frontend/src/App.jsx), [`frontend/src/components/TopNavbar.jsx`](../../../../frontend/src/components/TopNavbar.jsx), [`frontend/src/components/KpiRow.jsx`](../../../../frontend/src/components/KpiRow.jsx), [`frontend/src/components/ModelConfigModal.jsx`](../../../../frontend/src/components/ModelConfigModal.jsx), and views under `frontend/src/views/` (`DataExplorerView.jsx`, `LiveImputationView.jsx`, `ModelComparisonLabView.jsx`, `MultiPollutantView.jsx`, `SettingsView.jsx`, `StationAnalysisView.jsx`, `TrajectoryExplorerView.jsx`).

---

## 1. Legacy Identifier & Misleading Metadata Cleanup

Grep and AST regression checks confirm **zero occurrences** remain across `frontend/src/**/*.{js,jsx,ts,tsx}` of:
- Obsolete domain references: `Delhi`, `Beijing`, `Keras`
- Hardcoded stale runtime version: `PyTorch 2.6` (replaced dynamically by backend `/api/health` runtime e.g. `PyTorch 2.15.0+cpu`)
- Erroneous window/checksum constants: `419,496` (replaced with `420,496` calendar / `418,992` active / `1,504` buffer), `best_temporal_transformer`, and empty-string SHA-256 `e3b0c442...` (replaced with `checksums/SHA256SUMS` manifest digest `bed6e3412a7c0f1287d769c125a4bd774befccadfa28a47d609a4ef2eae6f6fc`).
- Hardcoded integer station pollutant means (`Tap Mun NO2=12` etc.) replaced by authoritative de-overlapped training-split empirical means (`Tap Mun TMN: NO2=9.86, O3=76.14 ug/m3`; General vs Roadside group means).

---

## 2. Reconciled Workflows, Capabilities & Unimplemented Model Gating

1. **Authoritative Configuration Switching (`hk-b` Default)**:
   - `DEFAULT_CONFIG_ID = 'hk-b'` (`11` channels) with global selector in `TopNavbar.jsx` switching cleanly across `hk-b` (`11ch`), `hk-a` (`5ch`), `hk-c` (`13ch`), `hk-c-local-mask-v1` (`13ch`), and `hk-v1.0-raw` (`13ch`), propagating cleanly into metadata, `windowCache.js` (keyed by `(station, config_id, sampleIdx)`), `DataExplorerView.jsx`, and `TrajectoryExplorerView.jsx`.
2. **True Missingness Visualization & HKT Semantics**:
   - Recharts `<Line>` plots across `TrajectoryExplorerView.jsx` (`connectNulls={false}`) and `MultiPollutantView.jsx` (`connectNulls={false}`) preserve visible chart gaps on JSON `null` observations (`CB` window `1` hours `03:00–04:00`) without coercing `null -> 0`.
   - `TrajectoryExplorerView.jsx` displays `Asia/Hong_Kong (UTC+08:00)` timestamps, supports server-side `Inspect Window Context` previews (clearly labeled mock software verification / real SLM not verified), and shows explicit `Purged Chronological Isolation Buffer Window` recovery banners with nearest-retained window jump controls when inspecting `?sample=18390`.
3. **Unimplemented Model & Benchmark Gating**:
   - `ModelComparisonLabView.jsx` (`#comparison`) and `LiveImputationView.jsx` (`#sandbox` Upload & Sandbox tabs) consume `/api/capabilities`, display `"Model not implemented. Available after Phase 4C-0"`, disable execution buttons (`Unavailable (Phase 4C-0)`), mark all `6` planned models `Unavailable`, and render `0` charts or fabricated metrics.
   - `BenchmarkView.jsx` (`#scoreboard`) displays the verified `12` test benchmark scenarios (`62,224` windows) cleanly while showing empty metrics (`0` fabricated scores).
   - `ExperimentHistoryView.jsx` (`#experiments`) shows `0 Runs Recorded`.
4. **Navigation Scope Note**:
   - Top-level views are hash-routed (`#dashboard`, `#explorer`, `#multigrid`, `#station`, `#data_explorer`, `#scoreboard`, `#comparison`, `#experiments`, `#settings`); `#sandbox` (`LiveImputationView.jsx`) is accessible directly by URL hash `#sandbox`.

---

## 3. Isolated Production Build Notes (Preserving `frontend/dist/`)

- `frontend/dist/` was **not modified or overwritten** during Phase 4B-R.6.
- Isolated production build output went to `../data/recovery/phase-4b-r-6/frontend_dist_check` (`vite build` succeeded, `4422` modules transformed in `4.27s`).
- **Observed Upstream Build Warnings**:
  1. `esbuild` CSS minifier emitted 8 syntax warnings from upstream `@heroui/styles` CSS rules (`:is()` / `:not(:is())` empty selectors on slider, checkbox, and radio pseudo-elements).
  2. Rollup chunk-size warning (`index-*.js` at `1,132.39 kB` uncompressed / `292.87 kB` gzip > `500 kB`).
  Neither originates in Phase 4B-R.6 source files; dependencies and bundling architecture were intentionally kept untouched per phase preservation rules.
