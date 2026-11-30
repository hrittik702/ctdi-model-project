# 04 — Dataset, Preprocessing & Frozen Package v1.0 Audit

---

## 1. Raw Data Layer Audit (`data/raw/`)

### 1.1 Cryptographic & Structural Verification
Direct inspection on `2026-11-29` verified the core raw source files and their exact SHA-256 digests against [Raw Data Integrity Manifest.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Raw%20Data%20Integrity%20Manifest.md) and [source_manifest.json](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/source_manifest.json):

| Raw Artifact | Observed Rows / Shape | Observed SHA-256 (`2026-11-29`) | Manifest Match | Status |
| :--- | :--- | :--- | :---: | :---: |
| `epd_air_quality_2019_2021_hourly.csv` | `420,864` rows x `10` cols (`station_id` 16 unique; `2019-01-01 00:00` to `2021-12-31 23:00`) | `f2b1b46a9c8e69e2f18077fac4c4d4f664cb24162523dc978219d82c225b57b2` | Exact | `VERIFIED` |
| `hourly_meteorology_16stations_2019_2021.csv` | `420,864` rows x `9` cols (`rainfall`, `wind_speed` max `17.35 m/s`, `2019-01-01 00:00` to `2021-12-31 23:00`) | `e2e7849675a6856286ff92c63334d2d6cae010d409446043c3a4b8a147fa47a3` | Exact | `VERIFIED` |
| `air_quality_stations.csv` | `18` station rows (`16` included + `#84 Southern`, `#85 North` excluded) | `30bb17250da7174bec73123570ee2bc2730faab2d5d126cb3141c180892186cb` | Exact | `VERIFIED` |
| `speedmap.xsd` | XML Schema definition | `769b86e4664d511b08a05d68ec622c6936b09f161952947d7a2d3b2b1fb27a2d` | Exact | `VERIFIED` |
| `traffic-speed-info.csv` | **6 links only** (CHT, EHC, WHC directions) with WGS84 coordinates | N/A | N/A | `VERIFIED` |
| 4 XML samples (`samples/historical_td_speedmap_*.xml`) | `607` (`2019`), `590` (`2020`), `608` (`2021-01`), `608` (`2021-12`) links; speeds in `[3.0, 109.0] km/h` | N/A | N/A | `VERIFIED` |

### 1.2 Observed Missingness Counts & File-Count Discrepancy
- **Air Quality Missingness (`epd_air_quality_2019_2021_hourly.csv`)**: Direct CSV scan counted `pm25=10,657`, `pm10=11,395`, `no2=11,651`, `o3=11,117`, `so2=11,056` — summing to **`55,876`** (CTDI paper Section IV-B reports `55,875`), plus `nox=37,447`, `co=190,788`.
- **Raw File Count Drift (`682` actual vs `683` asserted vs `678` documented)**: Direct traversal counted **682** files (`629` in `atc_2019_2021/`, `4` `.gitkeep`, `1` `.ipynb_checkpoints/generate-checkpoint.ipynb`, `48` data/metadata/notebook files). Commit `4e6a72d` deleted `Untitled.ipynb` and `Untitled-checkpoint.ipynb` from `data/raw/air_quality/` (after `5792172` had added them), breaking the hardcoded `== 683` check in [validate_final_dataset.py:331](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/validate_final_dataset.py#L331) and [test_experimental_dataset.py:181](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_experimental_dataset.py#L181).

---

## 2. Scientific & Methodological Audit of Preprocessing (`src/preprocessing/`)

### 2.1 Critical Traffic Spatial Proxy Flaw (6 Harbour Links vs 632 Roads)
- **What Docs Claim**: Phase 1.1 extracted `632` unique road links (`466.8M` records across `774,686` snapshots) and Phase 2 mapped road traffic to 16 air stations via IDW ($p=2$).
- **What Code Actually Does**: In [traffic_spatial_mapping.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/traffic_spatial_mapping.py#L108-L187), only **6 links** in `traffic-speed-info.csv` have coordinates (the 3 Cross-Harbour Tunnels). The other **626/632 links (~99%) were silently dropped** before IDW.
- Furthermore, `traffic_spatial_mapping.py` computes `idw_weight_local` with `LOCAL_RADIUS_KM = 10.0` (`lines 111–117, 146`), then **ignores it on lines 179–180** and applies `idw_weight_global` everywhere. As a result, all 16 stations—including isolated rural Tap Mun (`station_id=76`, `24.74 km` away) and Tung Chung (`78`, Lantau)—receive traffic speed/congestion synthesized solely from 6 downtown Harbour Tunnel links. **Note**: Treating this proxy as faithful to CTDI's 607-link territory-wide road network is scientifically invalid for spatial traffic attribution.

### 2.2 Unexplained Traffic Speed Range Mismatch (`> 111 km/h`)
- Phase 1.1 reports ([Phase 1 - Source-Specific Cleaning Report.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Reports/Phase%201%20-%20Source-Specific%20Cleaning%20Report.md#L94)) assert speed lies strictly in **`[0.0, 111.0] km/h`**.
- **Direct NPZ Verification Disproves This**: An arithmetic mean / IDW average of speeds $\le 111.0$ cannot exceed `111.0`, yet frozen tensors contain thousands of values above `111 km/h`:
  - `X_train.npz`: **`9,480`** entries `> 111 km/h`, max **`146.66 km/h`** (e.g., `146.66`, `146.53`, `146.51`).
  - `X_val.npz`: **`1,752`** entries `> 111 km/h`, max **`147.38 km/h`**.
  - `X_test.npz`: **`1,824`** entries `> 111 km/h`, max **`154.54 km/h`**.
  - Because `data/interim/traffic/monthly/` and `traffic_hourly_link_data.parquet` are missing from disk, the exact raw archive snapshots causing `>111 km/h` (or whether Phase 1.1 misstated raw max speed) cannot be re-verified without re-downloading all 36 months.

### 2.3 Omitted `+1h` Temporal Alignment Rule
- [2026-09-14.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Checkpoints/2026-09-14.md#L57-L62) (`MASTER_RESEARCH_DOCUMENT.md` Finding 6) explicitly mandated aligning raw interval-start EPD timestamps (`t_aq`, representing `[00:00, 01:00)`) with interval-end weather/traffic via **`t_met = t_aq + 1h`** and **`t_traffic = t_aq + 1h`**.
- **Actual Code Behavior**: Both [temporal_alignment.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/temporal_alignment.py#L81-L90) and `build_aligned_dataset.py` merge on exact equality of `timestamp` (`2019-01-01 00:00:00`), and `traffic_hourly_aggregation.py:49` buckets `00:00–00:59` into `00:00:00` (so traffic *is* interval-start `[00:00, 01:00)`!). Raw Open-Meteo `hourly_meteorology_16stations_2019_2021.csv` also starts at `2019-01-01 00:00:00` (`8.6°C`). Either the `+1h` doc rule was outdated for binned sub-hourly traffic and hourly ERA5 timestamps, or meteorology alignment was left unverified.

### 2.4 Meteorology Reanalysis & Unit Divergence
- **Source**: ECMWF ERA5 reanalysis (`0` NaNs across `420,864` rows) with `rainfall` (`mm/h`, `68.75%`–`69.80%` zeros across splits) instead of CTDI Table I's 47-station HKO AWS IDW + `visibility` (`km`). This is transparently documented (`Decision D07`).
- **Silent Unit Divergence**: CTDI Table I specifies `wind_speed` in **`km/h`**, and `Phase 2` reports claim `km/h` (`m/s * 3.6`), **yet the actual frozen tensors and [channel_schema.csv](file:///home/hrittik702/Desktop/ctdi-model-project/data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/channel_schema.csv#L12) store `wind_speed` in unscaled `m/s`** (`train` max `17.35`, mean `3.5626`).

### 2.5 Missing & Stale Artifacts in `data/interim/`
- Only `spatial_distance_matrix.npy` (`(16, 16) float32`, `diag_max=0.0`, `sym_err=0.0`), 3 validation JSONs, `.gitkeep`, and **`aligned_hourly_features.parquet`** remain.
- Tail inspection of `aligned_hourly_features.parquet` (`pyarrow 25.0.1`, `pandas 3.0.5`) revealed its schema contains **`traffic_volume`** (`float32`), NOT `traffic_congestion` — proving it is an obsolete pre-Phase-2 file left on disk.

---

## 3. Frozen Package v1.0 (`CTDI_AirPollution_TrainingDataset_v1.0/`) Verification

### 3.1 Binary Integrity, Shapes, Keys, and Physical Values (`VERIFIED`, `High` Evidence)
Running `sha256sum -c checksums/SHA256SUMS` passed **46/46 (`OK`)**. Direct inspection via `/usr/bin/python3` (`numpy==2.3.5`) confirmed:

| Split File | NPZ Keys (Verified!) | Shape & Dtype | NaN Counts (`X == NaN <=> M == 0`) | Observed Unnormalized Sample Values |
| :--- | :--- | :--- | :--- | :--- |
| `train/X_train.npz`, `M_natural_train.npz` | `X`, `M_natural`, `window_id`, `station_id` | `(294160, 24, 13)` `float32` / `uint8` | Total `1,022,613` (`908,181` pol + `114,432` traffic NaNs); **`NaN==M0: True`** | `pm25` mean `18.40`, `rain` max `61.80`, `wind_speed` max `17.35 m/s`, `traffic_speed` `[34.76, 146.66]` |
| `validation/X_val.npz`, `M_natural_val.npz` | `X`, `M_natural`, `window_id`, `station_id` | `(62608, 24, 13)` `float32` / `uint8` | Total `222,054` (`222,054` pol + `0` traffic NaNs); **`NaN==M0: True`** | `pm25` mean `14.02`, `rain` max `34.40`, `wind_speed` max `11.41 m/s`, `traffic_speed` `[37.12, 147.38]` |
| `test/X_test.npz`, `M_natural_test.npz` | `X`, `M_natural`, `window_id`, `station_id` | `(62224, 24, 13)` `float32` / `uint8` | Total `207,024` (`205,488` pol + `1,536` traffic NaNs); **`NaN==M0: True`** | `pm25` mean `16.51`, `rain` max `39.40`, `wind_speed` max `14.66 m/s`, `traffic_speed` `[38.02, 154.54]` |

- **Station Layout**: All three splits store contiguous station blocks in ascending `station_id` order `[66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83]` (`18,385` train, `3,913` val, `3,889` test windows per station).
- **12 Evaluation Masks (`masks/*/*.npz`)**: Each stores `M_target (62224, 24, 13)`, `M_target_pollutants (62224, 24, 5)`, `window_id`, `station_id`. Directly verified against `7,261,392` eligible test pollutant cells:
  - Overlap with `M_natural == 0`: **0** across all 12 scenarios.
  - Non-pollutant cells masked (`ch >= 5`): **0** across all 12 scenarios.
  - Masked cell counts match [masking_statistics.json](file:///home/hrittik702/Desktop/ctdi-model-project/data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/masking_statistics.json) exactly (`mcar_{10,30,50,70}` = `731,326 / 2,174,824 / 3,627,817 / 5,085,285`; `block_{10..70}` identical counts; `station_outage_{1,2,4,full}` = `453,636 / 907,691 / 1,815,340 / 7,261,392`).
- **Missing Spatial Adjacency in Frozen Package**: `spatial_distance_matrix.npy` (`data/interim/`) was **not packaged** inside `data/final/CTDI_AirPollution_TrainingDataset_v1.0/` (`Station_metadata.csv` has lat/lon, so spatial graph layers must either copy `spatial_distance_matrix.npy` or recompute Haversine in matching sorted-ID order `[66..83]`, whereas `station_metadata.csv` rows are ordered `[80, 73, 74, 66, ...]`).

### 3.2 Serious Defects in Package Notebook & Accompanying Dataset Docs

1. **[overview.ipynb](file:///home/hrittik702/Desktop/ctdi-model-project/data/final/CTDI_AirPollution_TrainingDataset_v1.0/overview.ipynb) Double-Denormalization Bug**:
   - Cells 23–31 assume `X_train.npz` / `X_test.npz` store Z-scores! Cell 23 literally printed `[ACCEPTABLE_DEVIATION] Ch 00 (pm25): Observed μ = +18.3557, σ = 12.5792` (because tensors on disk are unnormalized!), yet Cells 23, 25, 27, 29, and 31 call `test_win_z * std + mean`, generating double-denormalized physical plots and labeling physical matrices `"z-score"`.
2. **[Final Training Dataset v1.0.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Final%20Training%20Dataset%20v1.0.md)** (`Medium`/`High` evidence):
   - Wrong pollutant list (`CO` included / `O3` omitted in places), wrong `normalization_stats` (`PM2.5 mean=15.6888` vs actual `18.4007`), wrongly states tensors on disk are Z-score normalized, cites `np.load(...)['data']` (actual key is `'X'`), and claims all `632` traffic links were georeferenced.
3. **[Phase 4C Training Data Manifest.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Phase%204C%20Training%20Data%20Manifest.md)**:
   - Line 40 lists **`13. North (NT) - General`** among the 16 included stations and omits **Tap Mun (`TMN`, #76)** (`North #85` is excluded!).
   - Lines 50 & 62 write **`$420,864 - 16 \times (24 - 1) = 419,496$`** (actual arithmetic result is **`420,496`**, matching the sum `294,160 + 752 + 62,608 + 752 + 62,224 = 420,496`).
   - Line 217 cites non-existent test files (`test_dataset_v1.py`, `test_missingness.py`, `test_overview_notebook.py`).
