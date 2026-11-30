# Phase 4B-R.4B — Configuration-Aware Normalization Engine (`D01–D05`, `D07`, `D10`)

## 1. Backward-Compatible Extension of `FeatureNormalizer` (`src/dataset/normalization.py`)
`FeatureNormalizer.transform(...)` previously hardcoded `data.shape[-1] == 13`, whereas `FeatureNormalizer.denormalize(...)` already accepted `channels=Optional[List[Union[int, str]]]`. Both methods now share `_resolve_target_channels(c_dim, channels)`:
- Preserves exact legacy behavior (`c_dim != 13` raises `ValueError` when loading legacy 13-channel `normalization_stats.json` with `channels=None`).
- Supports `channels=[...]` explicitly for any subset (`C = 5`, `C = 11`, `C = 13`).
- Auto-resolves `channel_order` when using config-specific normalizers loaded via `load_configuration_normalizer(config_id)`.
- Supports `z_score` (primary), `log1p` (rainfall ablation), `min_max`, and `robust` modes, with exact physical back-transformation via `denormalize()`.

---

## 2. Strict Train-Only Unique Station-Hour Statistics (`configs/hk_normalization_stats_v1.json`)
Overlapping `24h` sliding windows repeat interior calendar hours up to `24x`. `build_all_normalization_artifacts()` enforces strict deduplication onto unique `train` `(station_id, hour)` pairs (`294,528` station-hours spanning `2019-01-01 00:00:00` to `2021-02-05 23:00:00`, never touching validation or test data):
- **Untouched Channels `0..10` (`hk-a`, `hk-b`, `hk-v1.0-raw`)**: Retain exact frozen Dataset v1.0 `normalization_stats.json` float values verbatim (zero rounding drift), with `wind_speed` in native `m/s` (`mean=3.5634, std=1.7061`).
- **Corrected Traffic Config `hk-c`**: Applies `S02` `/2.0` transform before deduplicating (`292,144` valid train station-hours):
  - `traffic_speed`: `mean = 61.938280`, `std = 5.214115` (vs raw `62.028019 / 5.754506`)
  - `traffic_congestion`: `mean = 0.119414`, `std = 0.062180` (vs raw `0.119613 / 0.062581`)
- **Experimental Local-Mask Variant `hk-c-local-mask-v1`**: Applies `S02` + `S03` (`>10 km` station NaN mask -> `200,849` valid urban station-hours):
  - `traffic_speed`: `mean = 61.932516`, `std = 5.795344`
  - `traffic_congestion`: `mean = 0.118767`, `std = 0.069913`
- Provenance SHA-256 digests are recorded per configuration alongside `source_normalization_stats_sha256` and `anomaly_timestamp_list_sha256`.
