# Phase 4B-R.6 — Backend & FastAPI Reconciliation (`Steps I, J, K, L, M`)

**Modified Backend Module:** [`api.py`](../../../../api.py)
**Hardened Context Modules:** [`src/context/contract.py`](../../../../src/context/contract.py), [`src/context/context_features.py`](../../../../src/context/context_features.py), [`src/context/context_serializer.py`](../../../../src/context/context_serializer.py), [`src/context/context_builder.py`](../../../../src/context/context_builder.py), [`src/context/slm_encoder.py`](../../../../src/context/slm_encoder.py)

---

## 1. JSON Serialization & Context Provenance Repairs (`Steps I & J`)

1. **Shared Missing-Value JSON Boundary (`SafeJSONResponse`)**:
   - Set `default_response_class=SafeJSONResponse` globally on `FastAPI(...)` in `api.py`.
   - `sanitize_for_json()` recursively converts `NaN`, `+Inf`, and `-Inf` (`float` and NumPy floats) to JSON `null`, preserves genuine numeric `0.0` (`-0.0 -> 0.0`), preserves finite precision, and enforces `json.dumps(..., allow_nan=False)` so invalid `NaN`/`Infinity` JSON tokens can never be emitted by any endpoint.
   - Sample payloads enforce strict mask-value parity: `M_natural == 0` or held-out `M_observed == 0` entries emit JSON `null` in `actual`/`model_visible`, while genuine `0.0` concentrations remain `0.0` (`observed_mask == 1`).
2. **Context Contract Hardening (`Step I`, Schema `2.1.0`)**:
   - `describe_wind()` in `src/context/context_features.py` replaces unverified `"clean oceanic air"` / `"regional inland air"` attributions with neutral sector descriptions (`northerly-to-easterly sector flow`, `southerly sector flow`, `westerly sector flow`) tagged explicitly as `(heuristic ... climatology; air-mass source unverified)`.
   - `compute_context_cache_key()` in `src/context/contract.py` hashes IEEE-canonicalized visible float values (`NaN` masked to constant bits at `M_observed == 0`, `-0.0 -> +0.0`), `prompt_sha256`, `station_metadata_sha256`, configuration/transformations, `source_representation`, `encoder_revision`, `pooling_strategy`, and `projection_digest` (`get_projection_digest()`).

---

## 2. Authoritative Sample, Timestamp & Purged-Buffer Resolution (`Steps K & M`)

- **Previous Defect**: Old `api.py` guessed `window_id` and timestamps using `lookup_wid` arithmetic that ignored the `1,504` excluded chronological purge-buffer windows (`47` windows $\times$ `16` stations per boundary).
- **Repaired Implementation (`_AuthoritativeHKStore`)**:
  - Indexes `metadata/window_metadata.parquet` (`420,496` calendar / `418,992` retained windows) and `train`/`validation`/`test` NPZ `window_id` arrays at load time without arithmetic shortcuts.
  - Derives exact `24` hourly `timestamps` and `timestamps_iso` from each window's authoritative `window_start` in **`Asia/Hong_Kong` (`+08:00`)** verifying a `23h` inclusive span.
  - Explicitly separates `sample_idx` (station calendar index `0..26,280`), `window_id` (`0..420,495`), `split_row_index`, `station_split_index`, `synchronized_group_index` (`train`: `0..18,384`, `val`: `0..3,912`, `test`: `0..3,888`), and `station_retained_index` (`0..26,186`).
  - Rejects purged buffer indices (`18,385..18,431` and `22,345..22,391`) with HTTP **`404` (`PURGED_BUFFER_WINDOW`)** plus `nearest_retained_before` / `nearest_retained_after` navigation links; rejects unknown stations (`404 UNKNOWN_STATION`), out-of-range indices (`404`), and path-traversal or invalid `config_id`/`scenario` strings (`422`).
  - Uses an LRU-bounded dataset cache (`MAX_DATASET_CACHE = 6`) and mask cache (`4` entries) backed directly by `HongKongSpatialTemporalDataset`.
  - Computes de-overlapped exact training-split empirical pollutant means (`PM2.5`, `PM10`, `NO2`, `SO2`, `O3`) per station (e.g., Tap Mun `TMN`: `NO2=9.86`, `O3=76.14 ug/m3`; Causeway Bay `CB`: `PM2.5=25.34`, `NO2=75.02`, `O3=29.75 ug/m3`).

---

## 3. Cold-Start Concurrency Fix (`_AuthoritativeHKStore` Race Condition)

- **Root Cause Reproduced**: Because FastAPI executes sync `def` route handlers in an AnyIO thread pool, simultaneous dashboard mount requests (`/api/health`, `/api/stations`, `/api/metadata`, `/api/capabilities`, `/api/samples/0`) entered `_AuthoritativeHKStore.ensure_loaded()` concurrently before `self._initialized = True` was set, appending all `16` stations multiple times (`7 * 16 = 112` entries on port `8000` for `16` unique `station_id`s).
- **Fix Applied at Initialization & Cache Boundaries (`api.py`)**:
  - Added `self._init_lock = threading.RLock()` and `self._cache_lock = threading.RLock()`.
  - Implemented double-checked locking in `ensure_loaded()`, building all local index collections first and committing `self.stations`, lookup tables, and `self._initialized = True` atomically inside `_init_lock`.
  - Protected `_dataset_cache` and `_mask_cache` `OrderedDict` reads, moves, and evictions inside `_cache_lock`.
- **Verified**: Simultaneous `12`-thread cold-start bursts on a fresh Uvicorn server (`127.0.0.1:18000`) and reloaded live servers (`127.0.0.1:8000` / `5173`) plus `TestClient` barrier test confirm exactly `16` unique stations and valid `hk-b` `CB` sample `0` responses.

---

## 4. Complete Backend API Inventory & Classification (`Step L`)

| Route | Method | Classification | Current Phase 4B-R.6 Behavior |
| :--- | :---: | :--- | :--- |
| `/` | `GET` | **Implemented & Verified** | Project identity, window/station counts, `models_implemented: False` |
| `/api/health` | `GET` | **Implemented & Verified** | Factual runtime (`PyTorch 2.15.0+cpu`), `total_stations: 16`, active config `hk-b` |
| `/api/capabilities` | `GET` | **Implemented & Verified** | All `13` capability flags (`7` dataset/context/mock `True`, `6` model/SLM/benchmark `False`) |
| `/api/configurations` | `GET` | **Implemented & Verified** | Approved HK configs (`hk-b`, `hk-a`, `hk-c`, `hk-c-local-mask-v1`, `hk-v1.0-raw`) + provenance |
| `/api/spatial` | `GET` | **Implemented & Verified** | Canonical 16-station metadata, symmetric `[16, 16]` Haversine matrix + SHA-256 |
| `/api/architecture` | `GET` | **Implemented & Verified** | Serves `configs/hk_architecture_contract_v1.json` |
| `/api/stations`, `/api/stations/select` | `GET`/`POST` | **Implemented & Verified** | Exact `16`-station catalog and selection validation |
| `/api/metadata` | `GET` | **Implemented & Verified** | Config-aware station/window/channel/empirical baseline metadata |
| `/api/samples/{sample_idx}` | `GET` | **Implemented & Verified** | `SafeJSONResponse` HKT trajectory + `404` on purged buffers / unknown stations |
| `/api/windows/by-id/{window_id}` | `GET` | **Implemented & Verified** | Direct lookup by source `window_id` (`0..420,495`) |
| `/api/splits/{split}/groups/{group_idx}` | `GET` | **Implemented & Verified** | Synchronized 16-station split-group index lookup |
| `/api/context/sample` | `GET` | **Implemented & Verified** | Server-side leak-free prompt + optional mock verification (blocks `hk-v1.0-raw` with `422`) |
| `/api/model/config` | `GET` | **Implemented & Verified** | Specification-only summary (`checkpoint_available: False`, `status: specification_only`) |
| `/api/metrics`, `/api/metrics/pollutants`, `/api/experiments` | `GET` | **Implemented & Verified** | Returns empty `[]` / `{}` truthfully until Phase `4C-0` evaluations execute |
| `/api/comparison/{cities,datasets,models,history}` | `GET` | **Implemented & Verified** | Hong Kong-only truth catalog (`is_available: False` on all 6 planned models, `[]` history) |
| `/api/comparison/{history,export}/{id}` | `GET` | **Planned (`HTTP 404`)** | Returns explicit `404` stating zero HK benchmark runs exist yet |
| `/api/models/select`, `/api/impute`, `/api/impute/preview`, `/api/impute/upload`, `/api/comparison/run`, `/api/comparison/run-upload`, `/api/comparison/compare-runs`, `/api/comparison/re-run/{id}` | `POST` | **Planned (`HTTP 501` Gate)** | Explicitly gated with `HTTP 501 Not Implemented` (`CAPABILITY_NOT_IMPLEMENTED`, zero fake outputs) |
| Legacy Delhi / Beijing / Keras inference routes | N/A | **Obsolete / Removed** | Purged from `api.py` and excluded from active HK workflows |
