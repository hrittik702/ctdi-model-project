# Phase 4B-R.4B — Spatial Contract & Synchronized Dataset Loader (`D09`)

## 1. Canonical Spatial Contract (`src/dataset/spatial.py`)
`CTDI_AirPollution_TrainingDataset_v1.0/metadata/station_metadata.csv` stores the 16 monitoring stations in unsorted insertion order. `build_spatial_contract()` establishes a canonical station ordering:
- **Ordered Station IDs**: `[66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]` (excluding newer `#84`, `#85`).
- **Validated Distance Matrix**: `(16, 16)` symmetric zero-diagonal `float32` Haversine (`R = 6371.0 km`) matrix persisted in `configs/hk_spatial_contract_v1.json` (`matrix_sha256 = b520e0bf37184950afccd963929dfc69f2889bd4813211cb721a09ad92e2dc23`) and cross-checked (`atol <= 1e-4 km`) against `data/interim/spatial_distance_matrix.npy`.
- **Synchronized Group Indexer (`build_synchronized_group_index()`)**: Maps arbitrary physical row ordering strictly onto `(split, start_timestamp)` groups ordered canonically by `[66, 69..83]`, failing loudly on duplicate stations, incomplete station groups, mismatched `window_id`, or cross-split contamination:
  - **Train**: `294,160` windows -> **`18,385`** groups (`index_sha256`: `adab0a74...`)
  - **Validation**: `62,608` windows -> **`3,913`** groups (`index_sha256`: `6343cb4c...`)
  - **Test**: `62,224` windows -> **`3,889`** groups (`index_sha256`: `e0860653...`)
  - **Total active groups**: **`26,187`** across `418,992` active split windows (`1,504` buffer windows excluded cleanly).

---

## 2. Synchronized `[B, 16, 24, C]` Dataset Loader (`src/dataset/hk_dataset.py`)
`HongKongSpatialTemporalDataset` implements PyTorch `Dataset` cleanly with low peak memory:
- **Defaults**: `split="train"`, `config_id=None -> "hk-b"` (`C = 11`), `normalize=True`, `norm_mode="z_score"`, `fill_value=0.0`, `return_tensors="torch"`.
- **Slice-Before-Copy Efficiency**: Slices `[:, :, cfg.source_channel_indices]` immediately upon reading `.npz` and indexes compact `(N_g, 16) int32` row maps instead of pre-expanding `(N_g, 16, 24, C)` on disk/RAM.
- **Zero-Leakage Target Firewall**:
  1. Applies `evaluation_mask == 1` to set `x_physical_observed[eval_mask == 1] = np.nan` **before** calling `FeatureNormalizer.transform(...)`.
  2. Sets `model_observation_mask = (natural_observation_mask == 1) & (evaluation_mask == 0)`.
  3. Replaces missing & held-out cells in `x_observed` with `fill_value` (`0.0`).
  4. Keeps `target_physical` strictly separated from model inputs via `to_model_inputs(batch)`.
- **Mask Modes**: Supports all `12` frozen `test` scenarios (`mcar_{10,30,50,70}`, `station_outage_{1,2,4,full}`, `block_{10,30,50,70}`) verified via `window_id` + `station_id` array equality, as well as dynamic `custom_evaluation_mask` and `set_custom_evaluation_mask()` for `train`/`val` epochs.
