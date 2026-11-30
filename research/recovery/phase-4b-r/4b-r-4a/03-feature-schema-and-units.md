# 03 — Feature Schema, Units & Documentation Audit (`S05`, `S06`, `S07`)

## 1. Canonical 13-Channel Schema (Verified On Disk)

Direct inspection of `data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/channel_schema.csv`, `metadata/normalization_stats.json`, and `train/X_train.npz` confirms the authoritative channel contract on disk:

| Index | Column Name | Domain | Unit On Disk | Stored Scale On Disk | Train Mean (`μ`) | Train Std (`σ`) | Train Min | Train Max |
| :---: | :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| `0` | `pm25` | Air Quality | `µg/m³` | Unnormalized physical | `18.4007` | `12.5468` | `0.00` | `167.00` |
| `1` | `pm10` | Air Quality | `µg/m³` | Unnormalized physical | `31.1885` | `20.0397` | `0.00` | `241.00` |
| `2` | `no2` | Air Quality | `µg/m³` | Unnormalized physical | `43.7296` | `32.0178` | `0.00` | `366.00` |
| `3` | `so2` | Air Quality | `µg/m³` | Unnormalized physical | `4.8857` | `2.9916` | `0.00` | `81.00` |
| `4` | `o3` | Air Quality | `µg/m³` | Unnormalized physical | `51.4587` | `39.3490` | `0.00` | `422.00` |
| `5` | `pressure` | Meteorology | `hPa` | Unnormalized physical | `1010.9061` | `6.6221` | `988.80` | `1029.40` |
| `6` | `relative_humidity` | Meteorology | `%` | Unnormalized physical | `81.2846` | `15.0711` | `13.00` | `100.00` |
| `7` | `temperature` | Meteorology | `°C` | Unnormalized physical | `22.7707` | `5.0677` | `2.90` | `35.60` |
| `8` | `rainfall` | Meteorology | `mm` | Unnormalized physical | `0.2320` | `1.0006` | `0.00` | `61.80` |
| `9` | `wind_direction` | Meteorology | `°` | Unnormalized physical | `116.8105` | `80.0363` | `1.00` | `360.00` |
| `10` | `wind_speed` | Meteorology | **`m/s`** | Unnormalized physical | `3.5634` | `1.7061` | `0.00` | `17.35` |
| `11` | `traffic_speed` | Traffic | `km/h` | Unnormalized physical | `62.0280` | `5.7545` | `34.76` | `146.66` *(S02)* |
| `12` | `traffic_congestion` | Traffic | `[0, 1]` | Unnormalized physical | `0.1196` | `0.0626` | `0.00` | `0.7959` *(S02)* |

*(Note: Frozen NPZ tensors use key `['X', 'window_id', 'station_id']` for features and `['M_natural', 'window_id', 'station_id']` for natural masks — NOT `['data']`.)*

---

## 2. Issue `S05` — Wind Speed Units (`m/s` vs `km/h`) & Circular Wind Defects

![Circular Wind Defect and Overview Double-Denormalization](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/figures/fig04_wind_direction_and_overview_bug.png)

### 2.1 `wind_speed` Storage Unit vs CTDI Literature
- **On-disk reality**: Raw ERA5 (`hourly_meteorology_16stations_2019_2021.csv`), `clean_meteorology.py`, `channel_schema.csv`, `normalization_stats.json`, `datasetContract.js:110`, and **`src/context/context_features.py:117-153`** (`describe_wind`) ALL operate natively in **`m/s`** (train mean `3.5634 m/s`, max `17.35 m/s`; conversion to `km/h` = `m/s * 3.6`, yielding mean `12.83 km/h`, max `62.46 km/h`).
- **Stale docs claiming `km/h`**: `CTDI Paper Exhaustive Analysis.md:31`, `CTDIDataset Specifications.md:100`, `CTDI 13-Channel Specification.md:21`, `CTDI Dataset Consistency Matrix.md:48` (falsely marked `[IMPLEMENTED]` with `* 3.6`), `Dataset Provenance & Specifications.md:136`, `Phase 2 - Spatio-Temporal Alignment Report.md:58`, and `Phase 3 - 24 Hour Window Construction.md:52` (which simultaneously writes `km/h` AND `Range [0.0, 17.35]`).
- **Impact**: Linear invariance holds for Z-scored neural inputs ($\frac{3.6 x - 3.6 \mu}{3.6 \sigma} \equiv \frac{x - \mu}{\sigma}$), so ML training dynamics are unaffected under normalization. Confusion arises only if researchers compare raw unscaled values or feed wrong units to `context_features.py`.

### 2.2 Quantified Impact of Circular Wind Defect in `src/context/context_features.py`
[`src/context/context_features.py:393`](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L393) computes arithmetic `np.nanmean(wd)` instead of circular vector averaging `arctan2(mean(sin), mean(cos))`. Auditing all **`294,160` real training windows** empirically reveals:
- **`45,791` windows (`15.57%`)** suffer angular errors **`> 15°`**.
- **`29,949` windows (`10.18%`)** suffer angular errors **`> 30°`**.
- **`8,716` windows (`2.96%`)** suffer severe directional reversals **`> 90°`** (up to `180.0°`).
- **`16,479` windows (`5.60%`)** completely **flip synoptic monsoon classification** (e.g., classifying winter Pearl River Delta `continental outflow` around `359°`/`1°` as clean `maritime inflow` from `180°`).
- Additionally, `context_features.py` currently lacks Z-score guards, `start_timestamp` fallback when `month=0`, and mixed block+point outage detection (`np.all(np.diff == 1)`).

---

## 3. Issue `S06` — Double-Denormalization Bug in Frozen `overview.ipynb`

Inspection and exact deterministic reproduction (`seed=42`, `N=10,000` training windows = `240,000` hourly steps) of `data/final/CTDI_AirPollution_TrainingDataset_v1.0/overview.ipynb` proves:
- **Root error (`Cell 20` markdown)**: Falsely asserts *"Values in X are z-score normalized ($z = (x - \mu)/\sigma$), not raw physical units."* In reality, `X_{train,val,test}.npz` are **unnormalized physical units** (`DATASET_CARD.md:70`).
- **Distortions observed**:
  - **Cell 23**: Checks sample mean against theoretical `(0, 1)`, emitting `[ACCEPTABLE_DEVIATION]` while printing `PM2.5 Observed μ = +18.3557, σ = 12.5792` (which IS the physical train mean/std!).
  - **Cell 27, 29, 31**: Re-applies `x * std + mean` (`PM2.5` inflates from `18.3557` to **`248.7064`**, `O3` from `51.2319` to **`2,067.3835`**, `wind_direction` to **`9,432.35°`**, `traffic_speed` to **`418.76 km/h`**).
  - **Cell 29 Rainfall Zero-Inflation False Conclusion**: Adding `+0.2320` mean on zero rainfall shifts every `0.0 mm` hour to `+0.232 mm`, printing **`Zero Rainfall Timesteps: 0 (0.00%)`** when true zero-rainfall rate in that exact sample is **`68.63%` (`164,704 / 240,000`)**.

*(Full 13-channel reproduction table saved in [s06_overview_double_denorm.csv](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/s06_overview_double_denorm.csv).)*

---

## 4. Issue `S07` — Complete Documentation & Contract Contradiction Register

| Source File & Lines | Documented Claim (Incorrect / Stale) | Ground Truth Verified in Code / Data |
| --- | --- | --- |
| `research/Dataset/Final Training Dataset v1.0.md:47-59` | Channels `PM2.5, PM10, SO2, NO2, CO` + `temp, pressure, humidity, rain, wind_speed, wind_dir, traffic_speed, traffic_flow` | Canonical order (`channel_schema.csv`): `pm25, pm10, no2, so2, o3, pressure, relative_humidity, temperature, rainfall, wind_direction, wind_speed, traffic_speed, traffic_congestion` (`NO` `CO` or `traffic_flow`) |
| `research/Dataset/Final Training Dataset v1.0.md:124-136` | `PM2.5 μ=15.6888, σ=10.9702`, `CO μ=566.27`, `Traffic Speed μ=50.81` | Actual `normalization_stats.json`: `PM2.5 μ=18.4007, σ=12.5468`, `O3 μ=51.4587`, `traffic_speed μ=62.0280` |
| `research/Dataset/Final Training Dataset v1.0.md:195-196` | Example loader reads `npz_x["data"]`, `npz_m["data"]` & claims tensors are Z-scored | Actual keys are `["X", "window_id", "station_id"]` and `["M_natural", ...]`, stored **unnormalized** |
| `research/Dataset/Final Training Dataset v1.0.md:245` | *"across 632 georeferenced road links"* | Only **`6` harbour links** are georeferenced; `626` lack coordinates |
| `research/Dataset/Phase 4C Training Data Manifest.md:40` | Station `13` listed as `North (NT) - General` | Station `13` (`station_id=76`) is **`Tap Mun (TMN)`**; North `#85` is excluded |
| `research/Dataset/Phase 4C Training Data Manifest.md:50,62`, `datasetContract.js:27`, `SettingsView.jsx:451`, `Frontend Current State Audit.md:21,154,219`, `Alignment.md:16,35,66` | Total windows = `419,496` | `420,864 - 16*23 =` **`420,496`** (`294,160 + 752 + 62,608 + 752 + 62,224`; `418,992` retained) |
| `Phase 2 Report:58`, `Phase 3 Report:52`, `Consistency Matrix:48`, `Provenance:136` | `wind_speed` stored/scaled to `km/h` | Raw, interim, frozen tensors, and `context_features.py` use **`m/s`** |
| `overview.ipynb` Cells `20, 23, 27, 29, 31` | Treats `X_*.npz` as Z-scores & runs `* std + mean` | `X_*.npz` is **unnormalized** (`v1.0` immutable; fix via doc erratum or `v1.1`) |
| `research/Experiments/Experimental Training Protocol.md:8-10,18,23` | No purge buffers (`02-05 03:00` split), batch `[32,16,24,13]`, seeds `[42,123,999]` | Frozen package uses 24h buffers (`25h` gap), flattened `(N, 24, 13)`, seeds `[42,123,2026]` |
| `research/Architecture/Loss Functions & Objectives.md:11,21,25` | `M_eval` (`0=hidden`), `ReLU(-x_hat_0)^2` on normalized inputs | Package uses `M_target` (`1=hidden target`), Z-scores allow valid negative numbers -> must denormalize inside `L_nonneg`/`L_photo` |
| `research/Architecture/System Architecture.md:53` vs `slm_encoder.py:28` | `d_diff = 512` vs `d_diff = 128` | Unreconciled Phase 4C spec mismatch (`d_diff` must match trainer/AdaLN) |
