# 04 — Station Inventory, Split Boundaries & Spatial Contract (`S08`, `S09`, `S10`)

## 1. Issue `S08` — Authoritative 18-Station EPD Registry & Exclusion Verification

Inspection of [`data/raw/station_metadata/air_quality_stations.csv`](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/station_metadata/air_quality_stations.csv) and [`clean_air_quality.parquet`](file:///home/hrittik702/Desktop/ctdi-model-project/data/interim/air_quality/clean_air_quality.parquet) (`420,864` rows) verifies all `16` included stations (`66..83`, sorted by `station_id` matching NPZ storage) and exact missingness totaling **`55,876` natural NaNs**:

| `station_id` | Code | Station Name | Type | Lat (°N) | Lon (°E) | Height | `pm25` NaN | `pm10` NaN | `no2` NaN | `so2` NaN | `o3` NaN | Total NaN |
| :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `66` | `SSP` | Sham Shui Po | General | `22.3304` | `114.1591` | `17.0 m` | `839` | `693` | `917` | `772` | `985` | `4,206` |
| `69` | `TP` | Tai Po | General | `22.4508` | `114.1644` | `28.0 m` | `554` | `552` | `577` | `534` | `272` | `2,489` |
| `70` | `YL` | Yuen Long | General | `22.4450` | `114.0227` | `25.0 m` | `638` | `586` | `1,073` | `901` | `941` | `4,139` |
| `71` | `CB` | Causeway Bay | Roadside | `22.2801` | `114.1855` | `3.0 m` | `897` | `897` | `638` | `695` | `545` | `3,672` |
| `72` | `KC` | Kwai Chung | General | `22.3569` | `114.1293` | `13.0 m` | `575` | `565` | `625` | `581` | `815` | `3,161` |
| `73` | `E` | Eastern | General | `22.2831` | `114.2190` | `15.0 m` | `1,106` | `1,016` | `508` | `493` | `489` | `3,612` |
| `74` | `KT` | Kwun Tong | General | `22.3107` | `114.2312` | `15.0 m` | `558` | `1,613` | `623` | `629` | `780` | `4,203` |
| `75` | `ST` | Sha Tin | General | `22.3764` | `114.1846` | `25.0 m` | `1,265` | `1,300` | `801` | `601` | `792` | `4,759` |
| **`76`** | **`TMN`** | **Tap Mun** | **General (Rural)** | `22.4757` | `114.3619` | `11.0 m` | `594` | `635` | `1,174` | `1,077` | `1,098` | `4,578` |
| `77` | `TW` | Tsuen Wan | General | `22.3715` | `114.1146` | `17.0 m` | `491` | `491` | `1,051` | `973` | `974` | `3,980` |
| `78` | `TC` | Tung Chung | General | `22.2885` | `113.9431` | `28.0 m` | `486` | `483` | `1,023` | `1,005` | `1,021` | `4,018` |
| `79` | `C` | Central | Roadside | `22.2802` | `114.1606` | `4.5 m` | `862` | `862` | `502` | `518` | `192` | `2,936` |
| `80` | `CW` | Central / Western | General | `22.2848` | `114.1441` | `16.0 m` | `303` | `306` | `605` | `688` | `486` | `2,388` |
| `81` | `MK` | Mong Kok | Roadside | `22.3225` | `114.1685` | `3.0 m` | `272` | `272` | `760` | `689` | `767` | `2,760` |
| `82` | `TM` | Tuen Mun | General | `22.3911` | `113.9768` | `27.0 m` | `714` | `636` | `350` | `368` | `497` | `2,565` |
| `83` | `TKO` | Tseung Kwan O | General | `22.3173` | `114.2596` | `16.0 m` | `503` | `488` | `424` | `532` | `463` | `2,410` |
| **Total** | — | **16 CTDI Stations** | `13 Gen + 3 Road` | — | — | — | **`10,657`** | **`11,395`** | **`11,651`** | **`11,056`** | **`11,117`** | **`55,876`** |

- **Excluded Stations (`in_ctdi_study = False`)**: **`84` Southern (`S`, `22.2472, 114.1603`)** and **`85` North (`N`, `22.4969, 114.1283`)**, both commissioned `2020-07-10` (missing first 18 months).
- **Documentation Bug Resolved**: `Phase 4C Training Data Manifest.md:40` falsely wrote `13. North (NT) - General` instead of **`Tap Mun (#76)`**.

---

## 2. Issue `S09` — Window Count, Split Boundaries & Missingness Reconciliation

### 2.1 Exact Window Arithmetic
- Aligned Cartesian hourly grid: `16 stations × 26,304 hours = 420,864 station-hours`.
- 24-hour sliding windows (`stride = 1`, zero cross-station overlap): `16 × (26,304 − 24 + 1) = 16 × 26,281 =` **`420,496` windows** (never `419,496`, which arose from subtracting `1,368` instead of `16 × 23 = 368` in `Phase 4C Training Data Manifest.md:50`).
- Partition decomposition verified directly against `metadata/window_metadata.parquet` & `.npz` shapes:

| Partition | Window Count | Share (%) | `start_timestamp` Range | `end_timestamp` Range | Unique Split Station-Hours | Retained Missing Pollutant Cells (`M_nat=0`) |
| --- | :---: | :---: | :--- | :--- | :---: | :---: |
| **`train`** | `294,160` | `69.96%` | `2019-01-01 00:00` .. `2021-02-05 00:00` | `2019-01-01 23:00` .. `2021-02-05 23:00` | `294,528` (`18,408h`) | `908,181 / 35,299,200` (`2.5728%`) |
| **`buffer_train_val`** | `752` | `0.18%` | `2021-02-05 01:00` .. `2021-02-06 23:00` | `2021-02-06 00:00` .. `2021-02-07 22:00` | *(purged)* | *(excluded from splits)* |
| **`val`** | `62,608` | `14.89%` | `2021-02-07 00:00` .. `2021-07-20 00:00` | `2021-02-07 23:00` .. `2021-07-20 23:00` | `62,976` (`3,936h`) | `222,054 / 7,512,960` (`2.9556%`) |
| **`buffer_val_test`** | `752` | `0.18%` | `2021-07-20 01:00` .. `2021-07-21 23:00` | `2021-07-21 00:00` .. `2021-07-22 22:00` | *(purged)* | *(excluded from splits)* |
| **`test`** | `62,224` | `14.80%` | `2021-07-22 00:00` .. `2021-12-31 00:00` | `2021-07-22 23:00` .. `2021-12-31 23:00` | `62,592` (`3,912h`) | `205,488 / 7,466,880` (`2.7520%`) |
| **Active Retained** | **`418,992`** | **`99.64%`** | `2019-01-01 00:00` .. `2021-12-31 00:00` | `2019-01-01 23:00` .. `2021-12-31 23:00` | **`420,096`** (`26,256h`) | **`1,335,723 / 50,279,040`** (`2.6566%`) |
| **Total Corpus** | **`420,496`** | **`100.00%`** | `2019-01-01 00:00` .. `2021-12-31 00:00` | `2019-01-01 23:00` .. `2021-12-31 23:00` | `420,864` (`26,304h`) | *(55,876 raw hourly NaNs)* |

- **Purge Verification**: Physical separation between `train` end (`2021-02-05 23:00`) and `val` start (`2021-02-07 00:00`), and `val` end (`2021-07-20 23:00`) and `test` start (`2021-07-22 00:00`), is strictly **`25.0` hours** (`0` shared timestamps across any active split).

---

## 3. Issue `S10` — Spatial Distance Matrix Alignment & Packaging Omission

![Station Missingness and 16x16 Spatial Distance Matrix](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/figures/fig05_station_missingness_and_distance_matrix.png)

1. **Omission from Frozen Package**: `src/dataset/build_final_package.py` omitted `data/interim/spatial_distance_matrix.npy` when assembling `data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/`. Thus Phase 4C spatial graph/CNN models (`System Architecture.md`: `[B, 16, 24, 13]`) cannot retrieve station distances from `data/final/` alone without copying or recomputing from coordinates.
2. **Row-Order Trap (`[80, 73, 74, ...]` vs `[66..83]`)**:
   - `metadata/station_metadata.csv` rows preserve original raw CSV order: **`[80, 73, 74, 66, 72, 77, 83, 70, 82, 78, 69, 75, 76, 71, 79, 81]`**.
   - Conversely, **`X_{train,val,test}.npz` station blocks AND `data/interim/spatial_distance_matrix.npy` use ascending sorted `station_id` order `[66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]`** (`max_abs_diff = 0.0` verified between `spatial_distance_matrix.npy` and recomputed Haversine matrix in `[66..83]` order).
   - **Hazard**: Any model indexing graph adjacency directly by `pd.read_csv("metadata/station_metadata.csv")` row order without sorting by `station_id` will permute all `16` station nodes relative to synchronized `[B, 16, 24, 13]` tensor slices!
3. **Synchronized `[B, 16, 24, 13]` Collation Feasibility**: Across all three retained splits, every retained timestamp appears across **all `16` stations simultaneously** (`294,160 / 16 = 18,385` train steps; `62,608 / 16 = 3,913` val steps; `62,224 / 16 = 3,889` test steps — exact integer multiples!). Thus reshaping or grouping by `start_timestamp` sorted by ascending `station_id` gives exact synchronized network tensors `(N_t, 16, 24, 13)` deterministically.
