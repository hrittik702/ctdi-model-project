# Phase 4B-R.3 — Missing Artifact Recovery & Staging Provenance

## 1. Recovery Classification Strategy

All recovered and regenerated outputs were first written and verified inside the Git-ignored staging workspace `data/recovery/phase-4b-r-3/` (`.gitignore` updated to exclude `data/recovery/`), before restoring only verified non-conflicting artifacts into `data/interim/`. Approximate surrogates were **never** materialized under canonical upstream paths.

## 2. Artifact Inventory & Recovery Outcome Matrix

| Artifact Path (`data/interim/...`) | Pre-4B-R.3 Status | Recovery Source / Method | Verified Metrics / Hash Parity | Post-4B-R.3 Status |
| --- | --- | --- | --- | --- |
| `air_quality/clean_air_quality.{parquet,csv}` + `_validation.json` | Missing | **Regenerated** via `clean_air_quality.py` from raw EPD CSV | `420,864 x 8`; `55,876` NaNs; CSV `23,753,080` B (exact historical byte size match) | **Restored & verified** |
| `meteorology/clean_meteorology.{parquet,csv}` + `_validation.json` | Missing | **Regenerated** via `clean_meteorology.py` from raw ERA5 CSV | `420,864 x 9`; `0` NaNs; CSV `25,460,811` B (exact historical byte size match) | **Restored & verified** |
| `traffic/clean_traffic_speedmap_snapshots.{parquet,csv}` + report | Missing | **Regenerated** via `clean_traffic.py` from 4 local XML samples | `2,413` rows across 4 snapshots; CSV `262,635` B (exact historical byte size match) | **Restored & verified** |
| `metadata/raw_data_sha256_manifest.json`, `raw_data_pre_manifest.json`, `provenance_metadata.json` | Missing | **Regenerated** via `build_provenance.py` across `data/raw/` | `682` tracked raw files hashed & verified (`0` mismatches vs `source_manifest.json`) | **Restored & verified** |
| `aligned/aligned_air_met_hourly.parquet` | Missing | **Regenerated** via `temporal_alignment.py` | `420,864 x 14`; `55,876` AQ NaNs; `0` Met NaNs; `0.0` diff vs frozen ch `0..10` | **Restored & verified** |
| `spatial_distance_matrix.npy` & `aligned/spatial_distance_matrix.npy` | Present at root (`1,152` B); missing in `aligned/` | Preserved root file; `aligned/` regenerated & verified identically | `(16, 16) float32`; `0.0` max abs diff vs root & raw station coords `[66..83]` | **Verified (`0.0` diff)** |
| `aligned/station_traffic_mapping.parquet` | Missing | **Regenerated** via `compute_spatial_weights()` (`traffic_spatial_mapping.py`) | `96` `(16 x 6)` station-link IDW weight rows | **Restored & verified** |
| `windows/window_metadata.parquet` | Missing | **Exact recovery** from `data/final/.../metadata/window_metadata.parquet` | `420,496 x 14`; SHA-256 `4c45d950...` **100% bit-for-bit identical** to `dataset_manifest.json` | **Restored (exact SHA-256)** |
| `experiments/normalization/normalization_stats.json` | Missing | **Exact recovery** + independent `FeatureNormalizer` fit (`0.000e+00` diff) | `3,594` B; SHA-256 `4d8da227...` **identical**; all 13 channels reproduced at `0.000e+00` | **Restored (exact SHA-256)** |
| `experiments/masks/test_benchmark_masks.parquet` | Missing | **Exact recovery** + bit-for-bit `ExperimentalMaskGenerator` verification | `62,224 x 14`; SHA-256 `f22d3c60...` **identical**; `62,224 x 12` reproduced bit-for-bit | **Restored (exact SHA-256)** |
| `experiments/splits/split_indices.parquet` & `split_manifest.json` | Missing | **Regenerated** deterministically via `ChronologicalSplitManager` | `420,496` rows (`294,160 / 752 / 62,608 / 752 / 62,224`); matches frozen `split_manifest.csv` | **Restored & verified** |
| `experiments/metadata/{masking_statistics.json,experiment_config.yaml}` | Missing | **Exact recovery** from frozen metadata + `configs/experiment_masking.yaml` | SHA-256 `3cadaf90...` **identical** | **Restored (exact SHA-256)** |
| `aligned_hourly_features.parquet`, `dataset_validation_report.json`, `traffic/{traffic_validation_report,ctdi_traffic_reconstruction}.json` | Present | **Preserved unmodified** (`aligned_hourly_features.parquet` contains obsolete `traffic_volume` schema) | Confirmed obsolete prototype (`25.57 km/h` diff vs frozen `X_train`) | **Preserved (documented obsolete)** |
| `traffic/monthly/*.parquet` (`36` files) & `traffic_hourly_link_data.parquet` & `traffic_station_hourly.parquet` & `aligned_hourly_station_data.parquet` | Missing | **Not fabricated** — upstream `extract_complete_traffic.py` requires downloading 774,686 remote XMLs (`466.8M` rows) | Missing traffic for `48` purge-day hours (`2021-02-06`, `2021-07-21`) prevents exact full-grid regeneration offline | **Blocked (external bulk archive)** |
| `windows/24h_windows.parquet` & `windows/missingness_masks.parquet` | Missing | **Not fabricated** — omitting `1,504` buffer traffic hours would yield incomplete/approximate upstream tables | Exact split windows/masks verified equivalently in `data/final/{train,validation,test}/*.parquet` | **Blocked upstream; frozen splits intact** |
