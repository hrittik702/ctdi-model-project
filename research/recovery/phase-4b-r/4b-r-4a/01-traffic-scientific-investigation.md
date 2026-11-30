# 01 — Traffic Scientific Investigation (`S01`, `S02`, `S03`)

## 1. Executive Summary of Findings

All three traffic-domain scientific anomalies (`S01`: `6/632` links, `S02`: speeds `>111 km/h`, `S03`: global vs local `10 km` IDW) stem from a combination of missing public road-link coordinate tables in decommissioned 1st-Generation TD Speedmap metadata and a subtle aggregation/projection bug across monthly Parquet partitions. Crucially, **`S02` has now been solved with 100% mathematical precision** using read-only forensics on Frozen Dataset `v1.0`.

![Traffic Network Coverage and Station Proximity](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/figures/fig01_traffic_network_and_idw_coverage.png)

---

## 2. Issue `S01` — Road-Link Coverage Collapse (`6 / 632` Links)

### 2.1 Verified Raw Inventory
- **Active Speedmap Network (`speedmap.xml`)**: Local raw XML samples (`historical_td_speedmap_*.xml`) confirm `607` links (`2019-01-01`), `590` links (`2020-01-01`), `608` links (`2021-01-01`, `2021-12-31`), and **`632` unique `LINK_ID`s** across the 3-year union (`590` invariant core links per `2026-09-17_phase_1_1.md`).
- **Georeferenced Metadata (`data/raw/traffic/traffic-speed-info.csv`)**: Contains **exactly `6` links** (`0.95%` of union), comprising the two traffic directions of Hong Kong's **3 harbour crossings**:
  - Cross-Harbour Tunnel (`4651-4631`, `46319-46512`)
  - Eastern Harbour Crossing (`4650-3651`, `36511-46502`)
  - Western Harbour Crossing (`4652-4633`, `46332-46522`)
- **Dropped Links**: **`626 / 632` (`99.05%`)** links lack public geographic coordinates and were silently excluded in [`src/preprocessing/traffic_spatial_mapping.py:170-186`](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/traffic_spatial_mapping.py#L170-L186).

### 2.2 Forensic Check of Other Local Spatial Files (`INTERSECTION.kmz`, `ATC_STATION_PT.kmz`, `traffic_detectors.csv`)
To verify whether any unexploited local spatial file could recover coordinates for the `626` missing links:
- `INTERSECTION.kmz` (`27,320` Placemarks): Uses TD Road Network `INT_ID` identifiers (`10002..`), whereas `speedmap.xml` uses JTIS strategic node IDs (`4651-4631`, etc.). Cross-matching all `609` unique node strings from the `632` `LINK_ID`s yielded **`0 / 632` dual-endpoint link matches** (and `0 / 109` 4-digit prefix matches; only `3 / 609` accidental numeric token collisions on single endpoints; `0/12` harbour link nodes appeared in `INT_ID`).
- `ATC_STATION_PT.kmz` (`1,694` Placemarks) & `traffic_detectors.csv` (`76` detector locations): Index Annual Traffic Census stations (`105584..`) and vehicle-classification detectors (`TCS01101-1..`), containing **`0` JTIS `LINK_ID` references**.
- Meanwhile, live `city_dashboard` feeds (`live_city_dashboard_traffic_speed.csv`, captured `2026-06-11`) switched to single integer segment IDs (`105057`, `2905`) after the 1st-Gen `speedmap.xml` system was retired. Thus, missing historical coordinates are genuinely absent from all local assets and retired open endpoints.

### 2.3 Empirical Distortion: Spatial Collapse & Spurious Island Signal
Because all `16` AQ stations take different convex combinations of the **exact same 6 harbour tunnel links**:
- **Cross-Station Rank Collapse**: Across all $\binom{16}{2} = 120$ station pairs (after cleaning `S02`), inter-station Pearson correlation is **`r_median = 0.9401`** (`mean = 0.8717`, `min = 0.4113`) for `traffic_speed` and **`r_median = 0.9405`** (`mean = 0.8678`, `min = 0.3679`) for `traffic_congestion`. Rural island **Tap Mun (`#76`, `24.74 km` away)** correlates at **`r = 0.9262`** with Tseung Kwan O (`#83`) and **`r = 0.8856`** with Causeway Bay (`#71`).
- **Physical Signal Divergence (`NO2` vs Traffic)**:
  - **Urban Roadside**: Mong Kok (`#81`, `r(NO2, speed) = -0.4227`, `r(NO2, cong) = +0.2341`), Central (`#79`, `-0.3756` / `+0.1839`), Causeway Bay (`#71`, `-0.3214` / `+0.1801`).
  - **Rural Island Background (`Tap Mun #76`)**: `r(NO2, speed) = -0.0178`, `r(NO2, cong) = +0.0023` (and spurious negative `r(SO2, cong) = -0.14` driven by diurnal/maritime cycles). Note also Eastern (`#73`) and Kwun Tong (`#74`) show slight negative `r(NO2, cong)` (`-0.1220`, `-0.0995`), reflecting that `EHC` congestion dynamics (`top-2 weight 0.8717`) differ from local street canyon traffic.

![Traffic Inter-Station Redundancy and Month-End Anomalies](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/figures/fig02_traffic_interstation_redundancy_and_anomalies.png)

---

## 3. Issue `S02` — Root Cause of `traffic_speed > 111 km/h` and `0.8351` Congestion

### 3.1 Reconciling `Phase 1.1` vs `Phase 2` Paradox
Previously, two verified reports appeared contradictory:
- `Phase 1 - Source-Specific Cleaning Report.md:94` and `2026-09-17_phase_1_1.md:88` reported all `466,829,497` raw Speedmap records had speeds strictly in **`[0.0, 111.0] km/h`**.
- Yet Frozen Dataset `v1.0` contained **`9,480` train window cells** (max `146.66`), **`1,752` val cells** (max `147.38`), and **`1,824` test cells** (max `154.54`) exceeding `111.0 km/h`, plus max congestion `0.8351`.
Mathematically, any convex combination ($\sum_j w_{ij} = 1, w_{ij} \ge 0$) of hourly link means $\le 111.0\text{ km/h}$ can **never** exceed `111.0 km/h`.

### 3.2 Complete Deterministic Proof
Deduplicating overlapping 24-hour sliding windows back to the **`420,096` unique split station-hours** (`294,528` train + `62,976` val + `62,592` test; overlap spread `= 0.0`, `417,680` valid + `2,416` natural archive NaNs) reveals:

1. **Exact Temporal Fingerprint**: Every single hour `> 111.0 km/h` occurs **exclusively** on **`36` unique timestamps**:
   - **All `35` calendar month-end `23:00:00` hours** from `2019-01-31 23:00:00` through `2021-11-30 23:00:00` (note `2021-12-31 23:00:00`, which has no `2022-01` archive, sits normally at `58.68–74.66 km/h`!).
   - **Plus `2020-09-30 13:00:00`** (`min 112.13, max 137.80 km/h`).
   - Across those `36` timestamps (`36 x 16 = 576` station-hours, **`0.1379%`** of valid traffic station-hours), **`544` station-hours exceed `111.0 km/h`**, while **`32` station-hours** (e.g., congested evenings on `2021-04-30 23:00` at `94.59 km/h`) were **also doubled (`1.90x–2.27x` vs adjacent hours)** yet remained `<= 111.0 km/h`!
   - **Outside those `36` timestamps (`417,104` unaffected station-hours)**:
     - **`traffic_speed` strictly spans `[34.76, 77.91] km/h`** (mean `62.1399`, std `5.3619`) — **ZERO hours `> 77.91 km/h`** (`0` anomalies anywhere else!).
     - **`traffic_congestion` strictly spans `[0.0000, 0.5367]`** (mean `0.1175`) — whereas the three global split maxima recorded in `normalization_stats.json` / `datasetContract.js` (**`0.7959` train**, **`0.8351` val**, **`0.6869` test**) all occurred on doubled month-end `23:00` hours (`2020-09-30 23:00`, `2021-04-30 23:00`, `2021-10-31 23:00`)!
2. **Exact Two-Stage Code Bug**:
   - **Bug 1 (`src/preprocessing/traffic_hourly_aggregation.py:87-99`)**: `process_month(mf)` groups by `["link_id", "hourly_timestamp"]` inside each monthly Parquet separately, then `pd.concat(all_monthly_aggs)` concatenates them **without a post-concat `.groupby(["link_id", "hourly_timestamp"])` deduplication**. Because DATA.GOV.HK monthly Speedmap ZIPs contain boundary rollover snapshots on the `35` month-end `23:00` hours (plus `2020-09-30 13:00`), each of the `6` harbour links appeared **twice** for those `36` timestamps.
   - **Bug 2 (`src/preprocessing/traffic_spatial_mapping.py:192-197`)**: Spatial projection computes `weighted_speed_global = traffic_speed_hourly * idw_weight_global` and calls `.agg(traffic_speed_station_hourly=("weighted_speed_global", "sum"), traffic_congestion_station_hourly=("weighted_congestion_global", "sum"))` **without dividing by `sum(idw_weight_global)`**. Consequently, duplicated link-hour rows summed weights to **`2.0`**, silently doubling **both** speed and congestion (`halved_all_speed_max = 77.91 km/h`, `halved_all_cong_max = 0.5367`).

*(Complete 36-timestamp audit table saved in [s02_doubled_timestamps.csv](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/s02_doubled_timestamps.csv).)*

---

## 4. Issue `S03` — Global vs Local IDW (`<= 10 km`) Weight Mismatch

[`src/preprocessing/traffic_spatial_mapping.py:120-128,183-197`](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/traffic_spatial_mapping.py#L120-L197) computes **both** `idw_weight_global` and `idw_weight_local` (`LOCAL_RADIUS_KM = 10.0`), flags the `5` remote stations, and then **completely ignores `idw_weight_local`** during projection (`weighted_speed_global`).

| Confidence Class | Stations (`station_code (#id)`) | Nearest Link Range | Links Within 10 km | Current Proxy Behavior |
| --- | --- | --- | :---: | --- |
| **`HIGH_URBAN` (`<=5 km`)** | `E (#73)`, `CB (#71)`, `CW (#80)`, `C (#79)`, `KT (#74)`, `MK (#81)`, `SSP (#66)`, `TKO (#83)` (`8` stations) | `1.322–4.617 km` | `4–6` links | Strong harbour proximity (`top-2 weight 0.47–0.87`) |
| **`MODERATE_SUBURBAN` (`5–10 km`)** | `KC (#72)`, `TW (#77)`, `ST (#75)` (`3` stations) | `7.095–9.290 km` | `2–6` links | Weakened local link proxy; near-equal blending of distant tunnels |
| **`REMOTE_BACKGROUND` (`>10 km`)** | `TP (#69)`, `TM (#82)`, `YL (#70)`, `TC (#78)`, `TMN (#76)` (`5` stations) | `17.177–24.737 km` | **`0` links** | Zero local roads within `10 km`; Tap Mun island receives `100%` downtown harbour tunnel traffic (`max_w ≈ 0.20`) |

*(Full 16-station proximity metrics saved in [s01_s03_station_traffic_proximity.csv](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/s01_s03_station_traffic_proximity.csv).)*

---

## 5. Upstream Traffic Recovery Options Evaluated

| Option | Feasibility | Effort / Blockers | Scientific Fidelity |
| --- | --- | --- | --- |
| **A. Deterministic `/2.0` Runtime Repair on `36` Doubled Timestamps** | **Immediate Offline (`100%` local)** | Zero network download; exact inverse of `2.0x` sum bug | Eliminates all `576` super-physical spikes (`max 77.91 km/h`, `cong 0.5367`) cleanly |
| **B. Run Config B (11-ch AQ+Met) Alongside Cleaned Config C (13-ch)** | **Immediate Offline** | Pure tensor slicing / masking | Isolates whether 6-link harbour traffic helps or hurts Phase 4C models (`CTDI / Diffusion / SLM`) |
| **C. Optional Local-IDW (`<=10 km`) Spatial Masking** | **Immediate Offline** | Requires decision on masking `5` remote stations (`0.0` vs mean vs channel mask) | Removes spurious island harbour proxy on Tap Mun & New Territories |
| **D. Re-run Full 36-Month Archive + External TD Road Coordinates** | **Blocked / Uncertain** | Requires external HTTP download of `774,686` XMLs AND unverified historical JTIS node-coordinate lookup outside repo (`speedmap.xml` retired) | Ideal if external JTIS geometry obtained, otherwise still capped at `6` harbour links unless upstream links geolocated |
