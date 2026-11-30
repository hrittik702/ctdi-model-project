# Phase 4B-R.4B — Machine-Readable Dataset Contract (`D08`, `D10`)

## 1. Contract Generator & Validator (`src/dataset/contract.py`)
`build_hong_kong_dataset_contract()` generates `configs/hong_kong_dataset_contract.json` (`1.0.0`, `32,961` bytes, SHA-256 `c2dcf011ce16b0d0e4d8dcb63033d7be63c9837ac690a7621d43969e8f6cd71a`) alongside all three companion versioned artifacts in `configs/`:
1. `configs/hk_traffic_anomaly_timestamps_v1.json`
2. `configs/hk_spatial_contract_v1.json`
3. `configs/hk_normalization_stats_v1.json`

`validate_hong_kong_dataset_contract()` verifies:
- `default_configuration == "hk-b"`
- Presence and channel counts of all `5` configurations (`hk-a=5, hk-b=11, hk-c=13, hk-c-local-mask-v1=13, hk-v1.0-raw=13`)
- Canonical `physical_units["wind_speed"] == "m/s"`
- `temporal_contract["join_shift_hours"] == 0`
- Synchronized split groups: `train = 18,385`, `val = 3,913`, `test = 3,889` (`26,187` active groups)
- Window accounting totals: `418,992` active split windows + `1,504` purge buffer windows = `420,496` calendar sliding windows
- Presence of all `12` official frozen benchmark scenarios
- Exact byte-level SHA-256 checksum agreement for every referenced companion config artifact.

---

## 2. Synchronized vs. Raw Accounting Reconciliation

| Split / Boundary | Temporal Span | Raw Windows | Synchronized Groups `[16, 24, C]` | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **`train`** | `2019-01-01 00:00`–`2021-02-05 23:00` | `294,160` | `18,385` | Strict normalization & model fit split |
| **`buffer_train_val`** | Purge day `2021-02-06` (`24h` / `25h` gap) | `752` | Excluded | Zero 24h overlap leakage into `val` |
| **`val`** | `2021-02-07 00:00`–`2021-07-20 23:00` | `62,608` | `3,913` | Early stopping & ablation tuning |
| **`buffer_val_test`** | Purge day `2021-07-21` (`24h` / `25h` gap) | `752` | Excluded | Zero 24h overlap leakage into `test` |
| **`test`** | `2021-07-22 00:00`–`2021-12-31 23:00` | `62,224` | `3,889` | Final held-out benchmark evaluation |
| **Active Total** | — | **`418,992`** | **`26,187`** | Modeling dataset rows |
| **Full Calendar Total** | `2019-01-01 00:00`–`2021-12-31 23:00` | **`420,496`** | `26,281` | Active + `1,504` buffer windows |
