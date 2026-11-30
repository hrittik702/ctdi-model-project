# Hong Kong Dataset Usage Guide (`Phase 4B-R.4B Canonical Contract`)

Authoritative guide for consuming the Hong Kong Air Pollution dataset (`CTDI_AirPollution_TrainingDataset_v1.0` + versioned runtime contracts under `configs/`) in Phase 4B-R.5 and Phase 4C modeling.

---

## 1. Quick Start — Synchronized `[B, 16, 24, C]` Loader (Default `hk-b`)

By approved Decision **D01**, omitting `config_id` defaults strictly to **`hk-b`** (`11` channels: `5` criteria pollutants + `6` ERA5 meteorological covariates, `wind_speed` in `m/s`, zero external traffic dependency).

```python
from torch.utils.data import DataLoader
from src.dataset import (
    HongKongSpatialTemporalDataset,
    to_model_inputs,
    validate_hong_kong_dataset_contract,
)

# 1. Verify contract & SHA-256 companion artifacts
assert validate_hong_kong_dataset_contract()["valid"] is True

# 2. Load synchronized test groups (3,889 x [16, 24, 11]) with official MCAR 30% mask
ds_test = HongKongSpatialTemporalDataset(
    split="test",
    benchmark_scenario="mcar_30",  # defaults to config_id="hk-b"
)
loader = DataLoader(ds_test, batch_size=8, shuffle=False)
batch = next(iter(loader))

# 3. Enforce strict zero-leakage firewall before model forward pass
model_inputs = to_model_inputs(batch)
# model_inputs keys: x_observed [8, 16, 24, 11], model_observation_mask,
#                    natural_observation_mask, station_ids [8, 16],
#                    distance_matrix [8, 16, 16], window_ids, window_start, window_end

# 4. Evaluate strictly against target_physical at held-out positions
targets = batch["target_physical"]      # [8, 16, 24, 11] physical units (NaN only where naturally missing)
eval_mask = batch["evaluation_mask"]    # [8, 16, 24, 11] uint8 (1 = held-out target pollutant cell)
```

---

## 2. Registered Feature Configurations (`D01–D05`)

| `config_id` | Channels (`C`) | Composition | Runtime Transformations | Intended Purpose |
| :--- | :---: | :--- | :--- | :--- |
| **`hk-b`** *(default)* | `11` | `5` pollutants + `6` ERA5 met | None | Primary Hong Kong benchmark config (**D01**); offline-reproducible without traffic archives |
| **`hk-a`** | `5` | `pm25, pm10, no2, so2, o3` | None | Pollution-only comparative baseline (**D02**) |
| **`hk-c`** | `13` | `hk-b` + `traffic_speed, traffic_congestion` | `hk-traffic-double-aggregation-fix-v1` (`/2.0` on 36 doubled timestamps) | Optional traffic-ablation config (**D03/D04**); note 6-link harbour-tunnel proxy caveat (**D05**) |
| **`hk-c-local-mask-v1`** | `13` | `hk-c` with `>10 km` station mask | `hk-traffic-double-aggregation-fix-v1` + `hk-local-radius-traffic-mask-v1` | Experimental sensitivity variant masking 5 remote stations (`69, 70, 76, 78, 82`) to `NaN / mask=0` |
| **`hk-v1.0-raw`** | `13` | Raw Dataset v1.0 view | None | **Audit-only** historical view retaining unmodified 2.0x traffic doubling |

---

## 3. Splits, Synchronized Geometry & Normalization

- **Synchronized Groups (`D09`)**:
  - `train`: **`18,385`** synchronized groups (`294,160` sliding windows, `2019-01-01 00:00`–`2021-02-05 23:00`)
  - `val`: **`3,913`** synchronized groups (`62,608` sliding windows, `2021-02-07 00:00`–`2021-07-20 23:00`)
  - `test`: **`3,889`** synchronized groups (`62,224` sliding windows, `2021-07-22 00:00`–`2021-12-31 23:00`)
  - Purged gap buffers (`2021-02-06` and `2021-07-21`): `752 + 752 = 1,504` excluded windows (`418,992` active + `1,504` buffer = **`420,496` total windows**).
- **Canonical Station Ordering (`D09`)**: Sorted ascending integer IDs `[66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]`, matching `(16, 16)` Haversine distance matrix `configs/hk_spatial_contract_v1.json`.
- **Canonical Normalization (`configs/hk_normalization_stats_v1.json`)**:
  - Fitted strictly on deduplicated unique `train` station-hours (`294,528` station-hours).
  - Primary scaling: `norm_mode="z_score"` (`norm_mode="log1p"` supported for rainfall ablation; `normalize=False` returns unnormalized physical units).
  - Denormalizing predicted pollutant tensors back to physical units (`ug/m3`):

```python
from src.dataset import load_configuration_normalizer

normalizer = load_configuration_normalizer("hk-b")
# pred_norm has shape [B, 16, 24, 5] for pollutants only:
pred_phys = normalizer.denormalize(
    pred_norm,
    mode="z_score",
    channels=["pm25", "pm10", "no2", "so2", "o3"],
)
```

---

## 4. Official Benchmark Mask Scenarios (`test`)

Pass any of the `12` frozen scenarios via `benchmark_scenario=...` on `split="test"`:
- Point MCAR: `mcar_10`, `mcar_30`, `mcar_50`, `mcar_70`
- Temporal Block MAR: `block_10`, `block_30`, `block_50`, `block_70`
- Spatial Station Outage: `station_outage_1`, `station_outage_2`, `station_outage_4`, `station_outage_full`

For dynamic training/validation masks, supply `custom_evaluation_mask` of shape `(N_windows, 24, 5)` or `(N_windows, 24, C)` (or call `ds.set_custom_evaluation_mask(mask)` between epochs).

---

## 5. Key Artifact Locations

- Master machine-readable contract: [hong_kong_dataset_contract.json](../../configs/hong_kong_dataset_contract.json)
- Spatial network contract: [hk_spatial_contract_v1.json](../../configs/hk_spatial_contract_v1.json)
- Config-specific train-only stats: [hk_normalization_stats_v1.json](../../configs/hk_normalization_stats_v1.json)
- Traffic month-boundary anomaly spec (`S02`): [hk_traffic_anomaly_timestamps_v1.json](../../configs/hk_traffic_anomaly_timestamps_v1.json)
- Corrected analytical overview notebook: [hong_kong_dataset_overview_corrected.ipynb](Analysis/hong_kong_dataset_overview_corrected.ipynb)
