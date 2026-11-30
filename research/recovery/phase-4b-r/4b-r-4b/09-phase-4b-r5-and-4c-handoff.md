# Phase 4B-R.4B — Phase 4B-R.5 & Phase 4C Handoff (`D11`, `D12`)

## 1. Strict Scope Boundary Confirmation (`D12`)
The following directories and subsystems remain completely unmodified by Phase 4B-R.4B per Decisions **D10**, **D11**, and **D12**:
- `data/final/CTDI_AirPollution_TrainingDataset_v1.0/**` — Bit-for-bit untouched (`46/46` SHA-256 checksums intact).
- `data/raw/**` — All `682` Git-tracked raw data assets untouched.
- `src/context/**` and `tests/test_context.py` — Deferred untouched to **Phase 4B-R.5** (where circular `wind_direction` encoding, HK dry/wet season mapping, Z-score denominator guards, mixed natural/target missingness descriptors, and SLM context encoder stabilization will be addressed cleanly).
- `src/models/**`, `src/evaluation/**`, `api.py`, `frontend/dist/**` — Untouched; Phase 4C training, baseline benchmarking, and evaluation remain outside Phase 4B-R.4B scope.

---

## 2. Offline Reproducibility Status (`D11`)
- Default Hong Kong configuration **`hk-b`** (`11` channels) and baseline **`hk-a`** (`5` channels) execute 100% offline with zero external traffic archive requirements.
- Optional **`hk-c`** and **`hk-c-local-mask-v1`** execute cleanly from frozen Dataset v1.0 using documented runtime transformations (`hk-traffic-double-aggregation-fix-v1`, `hk-local-radius-traffic-mask-v1`), with upstream `traffic_hourly_aggregation.py` and `traffic_spatial_mapping.py` hardened for any future full 36-month archive re-extraction.

---

## 3. Entry Checklist for Phase 4B-R.5 & Phase 4C
1. **Context Engineering (`Phase 4B-R.5`)**: Consume physical `x_physical_observed` / `model_observation_mask` / `channel_names` directly from `HongKongSpatialTemporalDataset` (`hk-b` 11 channels default) without reading held-out `target_physical` or assuming channel `11–12` traffic always exists!
2. **Model Training & Evaluation (`Phase 4C`)**:
   - Instantiate `HongKongSpatialTemporalDataset(split=..., config_id="hk-b")` (default `[B, 16, 24, 11]`).
   - Pass only `to_model_inputs(batch)` into forward model passes.
   - Use `batch["distance_matrix"]` `(16, 16)` aligned monotonically to `station_ids = [66, 69..83]`.
   - Denormalize pollutant predictions via `load_configuration_normalizer("hk-b").denormalize(..., channels=["pm25","pm10","no2","so2","o3"])` and compute benchmark metrics strictly over `batch["evaluation_mask"][:, :, :, :5] == 1` against `batch["target_physical"][:, :, :, :5]`.
