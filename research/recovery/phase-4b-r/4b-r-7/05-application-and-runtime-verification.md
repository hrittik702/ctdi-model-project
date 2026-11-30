# Phase 4B-R.7 — Application & Runtime Integration Verification (`Steps K & L`)

---

## 1. Independent FastAPI Backend & Concurrency Audit (`Step K`)

An isolated temporary Uvicorn process (`127.0.0.1:18080`, terminated immediately after testing; zero user-owned processes were running at baseline) was subjected to a **23-thread barrier-synchronized cold-start burst** plus boundary and negative tests:

1. **Cold-Start Thread-Safety & Bounded Caching**:
   - `23` simultaneous threads hit `/`, `/api/health`, `/api/stations`, `/api/capabilities`, `/api/configurations`, `/api/spatial`, `/api/architecture`, `/api/metadata`, `/api/samples/0` (`CB`), `/api/samples/100` (`TMN`, `hk-c-local-mask-v1`), `/api/windows/by-id/0`, `/api/splits/val/groups/0`, `/api/context/sample`, `/api/model/config`, `/api/metrics*`, `/api/comparison/*`, and `/api/experiments` at `t = 0` on an uninitialized `_AuthoritativeHKStore`.
   - Every response returned HTTP `200`; `/api/health` (`total_stations = 16`) and `/api/stations` (`total = 16`, `len(stations) = 16`, `16` unique `station_id`s) remained completely free of duplication before and after the burst.
2. **Strict RFC 8259 JSON Validation**:
   - Every response body across all `23` concurrent endpoints and `6` split-boundary sample endpoints was parsed with `json.loads(..., parse_constant=...)` rejecting `NaN`, `Infinity`, and `-Infinity` tokens (`0` violations).
   - Missing pollutant values (`CB` sample `0`) and masked remote traffic (`TMN` sample `100` under `hk-c-local-mask-v1`) serialized as JSON `null` with `100%` `mask == 0` agreement while genuine `0.0` remained `0.0`.
3. **Boundary, Invalid Input & Unimplemented Capability Gates**:
   - Verified HTTP `200` with `+08:00` (`Asia/Hong_Kong`) timestamps on exact split boundaries: `train` (`0`, `18384`), `val` (`18432`, `22344`), `test` (`22392` + `mcar_30`, `26280`).
   - Verified HTTP `404` (`PURGED_BUFFER_WINDOW`) on all four buffer edges (`18385`, `18431`, `22345`, `22391`), HTTP `404` on out-of-range (`-1`, `26281`) and unknown station (`UNKNOWN_STN`), and HTTP `422` on path traversal (`../../etc/passwd`), invalid config (`invalid_cfg`), unknown scenario (`unknown_scen`), and `hk-v1.0-raw` context requests.
   - Verified **`HTTP 501` (`CAPABILITY_NOT_IMPLEMENTED`, `available: False`)** across all `8` unimplemented execution endpoints (`/api/models/select`, `/api/impute`, `/api/impute/preview`, `/api/impute/upload`, `/api/comparison/run`, `/api/comparison/run-upload`, `/api/comparison/compare-runs`, `/api/comparison/re-run/exp_1`) — zero fabricated predictions.

---

## 2. Isolated Production Build & Independent Browser QA (`Step L`)

### 2.1 Isolated Vite Production Build
- Command: `npm --prefix frontend run build -- --outDir /tmp/ctdi_vite_dist_h3E5Ts --emptyOutDir` (cleaned up automatically; `frontend/dist/` verified untouched at `Oct 2` / `Sep 26` mtimes).
- Result: **Succeeded in `3.67s`** (`4,422` modules transformed; `index.html` `0.86 kB`, CSS `507.69 kB` / `51.69 kB` gzip, JS `1,132.39 kB` / `292.87 kB` gzip).

### 2.2 Independent Chromium Browser QA Across All `10` Views (`http://127.0.0.1:5173`)
Executed on temporary audit `uvicorn` (`8000`) + `vite` (`5173`) servers (both terminated cleanly after verification):
- **`#dashboard` & TopNavbar**: Verified `16` unique HK stations (`13` General + `3` Roadside), `System` diagnostics (`Connected`, `PyTorch 2.15.0+cpu`, `hk-b` `11`ch, `420,496` calendar / `418,992` active / `1,504` buffer windows, `46/46` SHA-256), and **`0` matches** for `Delhi`, `Beijing`, `Keras`, or `419,496`.
- **`#explorer`**: Verified `Causeway Bay (CB)` Window `1` (`Asia/Hong_Kong UTC+08:00`, visible `null` line break at `03:00–04:00` rather than `0`), `Inspect Window Context` (`schema=2.1.0`, neutral wind `air-mass source unverified`, `Mock Shape: [16, 128]`, `Real pretrained SLM: Not Verified`), and `?sample=18390#explorer` (`Purged Chronological Isolation Buffer Window` banner + clean recovery via `← Window 18385`).
- **`#multigrid`, `#data_explorer`, `#station`**: `#multigrid` rendered immediately; `#data_explorer` switched cleanly through `hk-b` (`11`ch) $\to$ `hk-a` (`5`ch) $\to$ `hk-c` (`13`ch) $\to$ `hk-b`; `#station` (`Tap Mun TMN`) displayed verified empirical means `NO2: 9.86` and `O3: 76.14 ug/m3`.
- **`#scoreboard`, `#experiments`, `#comparison`, `#sandbox`, `#settings`**: All unimplemented model/benchmark actions disabled (`Unavailable (Phase 4C-0)`) with explicit Phase `4C-0` banners and `0` fake curves/metrics; `#settings` displayed real `SHA256SUMS` digest `bed6e3412a7c0f1287d769c125a4bd774befccadfa28a47d609a4ef2eae6f6fc`.
- **Console & Network**: **`0` browser console errors**; `0` unexpected server errors (only expected `HTTP 404` on `/api/samples/18390` and background `windowCache` prefetch of buffer indices `18385`/`18408` when positioned at boundary window `18384`).

### 2.3 Verification of Known Non-Blocking Build/UI/Accessibility Concerns (`Category C`)

| Item | Observed Status (`2026-11-30`) | Severity / Research Impact |
| :--- | :--- | :---: |
| `@heroui/styles` `:is()` CSS minifier warnings (`8` warnings) | **Present** during `vite build` (upstream library selector syntax) | `P3` Cosmetic / Zero research impact |
| JS bundle > `500 kB` warning (`1,132.39 kB` raw / `292.87 kB` gzip) | **Present** during `vite build` (no code-splitting configured) | `P3` Performance / Zero research impact |
| Sticky navbar clipping on `#explorer` at scroll `0` | **Not observed** at `1280x800` (`16px` clean gap between `56px` navbar and `72px` heading), though `...` toolbar button crowds right edge on 5-digit window numbers (`18,391 / 26,281`) | `P3` Cosmetic / Zero research impact |
| `#multigrid` tab transition spinner | **Not observed** on warm local state; rapid `<700ms` config cycling on `#data_explorer` briefly shows prior channel count while async fetch settles | `P3` UX polish / Zero research impact |
| Window prefetcher hitting buffer `404` (`18385`/`18408`) near `18384` | **Present** (`windowCache.js` prefetches `+1/+24` neighbors without skipping buffer ranges; caught silently with `0` UI errors) | `P3` Minor network noise / Zero research impact |
| Minor UI copy & a11y gaps (`Multimodal Tensor` static subtext, `TMN` rooftop copy, `CW` empty-chart label, secondary `<h2>` without `<h1>`, unlabeled `<select>`/range controls on `#comparison`) | **Present** (`#explorer` icon buttons all have accessible labels) | `P3` UI/a11y polish / Zero research impact |
