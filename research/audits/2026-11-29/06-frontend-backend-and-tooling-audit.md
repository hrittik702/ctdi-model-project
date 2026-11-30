# 06 — Frontend, Backend & Tooling Audit

---

## 1. FastAPI Backend Audit ([api.py](file:///home/hrittik702/Desktop/ctdi-model-project/api.py))

### 1.1 Implemented Endpoints vs Frontend Expectations
`api.py` implements **10** GET/POST routes serving static dataset browsing, while [frontend/src/services/api.js](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/services/api.js) attempts to call **24** routes — leaving **14 frontend endpoints unimplemented (`404 Not Found`)**:

| Category | Implemented in `api.py` (`10`) | Missing from `api.py` (`14`, called by `api.js`) |
| :--- | :--- | :--- |
| **Health & Station** | `GET /`, `GET /api/health`, `GET /api/stations`, `POST /api/stations/select`, `GET /api/metadata` | — |
| **Telemetry & Config** | `GET /api/samples/{sample_idx}`, `GET /api/metrics` (`[]`), `GET /api/metrics/pollutants` (`{}`), `GET /api/experiments` (`[]`), `GET /api/model/config` (`specification_only`) | `POST /api/models/select` |
| **Live Imputation** | — | `POST /api/impute`, `POST /api/impute/preview`, `POST /api/impute/upload` |
| **Comparison Lab** | — | `GET /api/comparison/models`, `GET /api/comparison/datasets`, `GET /api/comparison/cities`, `POST /api/comparison/run`, `POST /api/comparison/run-upload`, `GET /api/comparison/history`, `GET /api/comparison/history/{id}`, `POST /api/comparison/compare-runs`, `POST /api/comparison/re-run/{id}`, `GET /api/comparison/export/{id}` |

### 1.2 Critical Backend Defects (`BROKEN`, `High` Evidence)
1. **Unrunnable Runtime Dependencies (`P0`)**: Neither `.venv` nor system Python 3.14 can start `api.py`. Even if Python 3.12 were restored, `.venv/lib/python3.12/site-packages/` lacks **`pyarrow`** required by [api.py:95](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L95) (`pd.read_parquet(wm_path, ...)`).
2. **`NaN` JSON Serialization Crash on `GET /api/samples/{sample_idx}` (`P0`)**:
   - [api.py:290](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L290) executes `actual_vals = [round(float(val), 2) for val in x_slice[:, ch_idx]]`, passing Python `float('nan')` directly to Starlette.
   - Inspected `.venv/lib/python3.12/site-packages/starlette/responses.py:200-206`: `JSONResponse.render` explicitly sets **`allow_nan=False`**.
   - Direct test on `X_train.npz` confirms **`49.91%` (`146,820 / 294,160`) of training windows**—including default `sampleIdx=0` on Causeway Bay (`CB`, `7` PM2.5 NaNs)—trigger `ValueError: Out of range float values are not JSON compliant: nan`. Notice `tests/test_api_endpoints.py` only tested `CW` at `1797` and `18390`, both with zero NaNs, allowing this `500` crash to slip past tests!
3. **Purged Buffer Timestamp Calculation Bug (`P1`)**:
   - [api.py:258-280](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L258-L280) maps `target_wid` inside a purged buffer to nearest `lookup_wid`, reads `SPLITS[split_name]["X"][array_idx]`, **yet computes `timestamps` using unadjusted `window_idx`** (`base_time + timedelta(hours=window_idx)`) rather than `lookup_wid - base_wid`.
   - Note also: because `window_idx` is clamped to `0..26280` and mapped over purged splits, buffer indices return shifted data/timestamps.

---

## 2. React Frontend Studio Audit (`frontend/`)

### 2.1 Tooling & Build Integrity (`BROKEN`, `High` Evidence)
- Pre-built bundle [frontend/dist/](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/dist/) (`index-EPeJoh-M.js` 1.11 MB, `index-DXVUv6fZ.css` 507 KB, built `Sep 26 09:20`) exists on disk.
- **However**, `npm run dev` / `npm run build` cannot execute: inspecting `frontend/node_modules/.bin/` revealed all CLI binaries (`vite`, `esbuild`, `rollup`, `semver`, etc.) are regular copies instead of symlinks (`1670` bytes copied from `node_modules/vite/bin/vite.js`). Running `./node_modules/.bin/vite build --help` failed immediately with:
  `Error [ERR_MODULE_NOT_FOUND]: Cannot find module '.../frontend/node_modules/dist/node/cli.js'`
- Invoking `node node_modules/vite/bin/vite.js --version` succeeded (`vite/5.4.21 linux-x64 node-v26.13.0`), proving the JS files themselves are intact while `.bin/` symlinks were broken during directory copy.

### 2.2 UI Alignment, Stale References & Hardcoded Telemetry (`PARTIAL`)
Recent UI alignment commits (`90d3dff`, `4125eac`) resolved major Delhi/Beijing UI mismatches documented in older audit files (`Frontend Current State Audit.md`), updating `App.jsx`, `datasetContract.js`, `TrajectoryExplorerView.jsx`, `BenchmarkView.jsx`, `ExperimentHistoryView.jsx`, `GlobalSearchModal.jsx`, and `ModelConfigModal.jsx` to Hong Kong EPD (`16` stations, `13` channels, truthful `"No evaluation logs recorded yet"` / `"Specification"` states). **Remaining verified defects**:

| Location | Verified Defect / Inconsistency | Status Impact |
| :--- | :--- | :--- |
| [datasetContract.js:27](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/constants/datasetContract.js#L27) & [SettingsView.jsx:451](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/views/SettingsView.jsx#L451) | Propagates `419,496` arithmetic typo instead of `420,496` windows (while `TopNavbar.jsx:183` says `420,496`) | Conflicting window totals displayed in UI (`Settings` vs `TopNavbar` vs `KpiRow`) |
| [StationAnalysisView.jsx:58-96](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/views/StationAnalysisView.jsx#L58-L96) | Hardcodes `HKAQO_BENCHMARKS` empirical station averages (`PM2.5` `generalMean: 18.4, roadsideMean: 24.2`, `NO2: 39.5/76.4`) | Inaccurate vs `X_train` actual averages (`PM2.5`: `17.45 / 22.48`; `PM10`: `30.14 / 35.70`; `NO2`: `36.39 / 75.30`); `18.4` is the network-wide mean mislabeled as general-station mean |
| [ModelComparisonLabView.jsx:67-134, 1917, 1997-2178](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/views/ModelComparisonLabView.jsx#L67-L134) | Retains legacy `delhi_ctdi_original`, `delhi_ctdi_keras`, and `"Prediction Difference (PyTorch - Keras)"` series logic | Unreachable/confusing legacy UI code (`2,442`-line file) |
| [TopNavbar.jsx:242](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/components/TopNavbar.jsx#L242) | Hardcodes `Execution Engine: PyTorch 2.6 (CPU)` in System Popover | Misstates actual environment (`.venv` has orphaned `torch 2.15.0` Python 3.12; active Python has no PyTorch) |
| [api.js:18](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/services/api.js#L18) & [vite.config.js:14](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/vite.config.js#L14) | `api.js` bypasses Vite `/api` proxy via hardcoded `http://127.0.0.1:8000` (`API_BASE`) and exposes 14 404 endpoints | Coupled to localhost CORS; Live Imputation & Comparison Lab fail if clicked |
| [Frontend & Backend Optimization Report.md:75-94](file:///home/hrittik702/Desktop/ctdi-model-project/research/reports/Frontend%20&%20Backend%20Optimization%20Report.md#L75-L94) | Report quotes fake/old `App.jsx` snippet (`datasetSample?.channels`, `observed - 3.5` CI bounds) & claims `"PyTorch 2.6"` / `"React 18"` / `"29/29 passing"` | Contradicts actual `App.jsx` (React 19.2.8, `sampleData.pollutants`), eroding doc trustworthiness |
