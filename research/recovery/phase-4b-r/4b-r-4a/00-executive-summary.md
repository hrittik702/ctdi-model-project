# Phase 4B-R.4A — Executive Summary

## 1. Investigation Mandate & Integrity Guardrail

Phase 4B-R.4A conducted a strictly **non-destructive, empirical scientific investigation** of Hong Kong air pollution, meteorological, and traffic data across `data/raw/`, `data/interim/`, `data/final/CTDI_AirPollution_TrainingDataset_v1.0/`, `src/`, `tests/`, `api.py`, `frontend/`, and `research/`. No dataset binary, checksum, raw file, source module, test file, or git history state outside `research/recovery/phase-4b-r/4b-r-4a/` was altered.

---

## 2. Headline Scientific Verdict on Frozen Dataset `v1.0`

**Verdict**: **Scientifically USABLE for Phase 4C ONLY with mandatory Config B / Config C ablation, deterministic runtime traffic de-doubling & spatial-matrix loader helpers, `context_features.py` repairs, and comprehensive documentation errata** (`NO-GO` for unpatched naive ingestion). Specifically:

1. **Air Quality (Channels `0..4`) & Meteorology (Channels `5..10`) are CLEAN and EXACT**:
   - Reproduce bit-for-bit across all `418,992` retained windows (`max_abs_diff = 0.0`).
   - Preserve all `55,876` raw hourly natural pollutant NaNs (`1,335,723` window cells across retained splits) with `0` target-mask firewall violations across all `12` test scenarios (`7,261,392` eligible test cells).
2. **Traffic Channels (`11..12`) Have Three Distinct, Quantified Structural Defects (`S01`–`S03`)**:
   - **Root cause solved for `S02` (`>111 km/h` and `0.8351` max congestion)**: Contrary to prior guesses about raw XML glitches or missing clips, empirical deduplication across `420,096` unique split station-hours proves that **raw Speedmap speeds really stayed in `[0, 111] km/h`**, and the super-physical spikes (`94.59`–`154.54 km/h` and congestion up to `0.8351`) were injected artificially during **Phase 2.2/2.3** (`traffic_hourly_aggregation.py` concatenated monthly aggregations without post-concat `(link_id, hourly_timestamp)` deduplication, and `traffic_spatial_mapping.py` summed weights without normalizing by total realized weight). Exactly **`36` unique timestamps** (`35` month-end `23:00:00` transitions `2019-01`..`2021-11` plus `2020-09-30 13:00:00`, totaling **`576` station-hours = `0.1379%`** of valid traffic hours) were **exactly doubled (`2.0x`)**. Outside those `36` hours, max traffic speed is **`77.91 km/h`** (`min 34.76`) and max congestion is **`0.5367`**.
   - **Spatial Proxy Collapse (`S01` & `S03`)**: Only `6 / 632` links (`0.95%`, all Cross-Harbour/Eastern/Western harbour tunnel links) have coordinates; `INTERSECTION.kmz` (`27,320` GIS nodes) shares `0 / 632` JTIS link endpoints. Applying global IDW blends the exact same `6` tunnel links onto all `16` stations, yielding a median inter-station speed correlation of **`r = 0.9401`** and assigning downtown harbour tunnel speeds to car-free rural **Tap Mun (`#76`, `24.74 km` away)** where `r(NO2, congestion) = +0.0023` (vs `+0.2341` at Mong Kok `#81`).
3. **Temporal Alignment `+1h` Mandate (`S04`) Should NOT Be Applied Blindly**:
   - HKEPD AQ and TD Speedmap traffic both use **interval-start** timestamps (`[t, t+1h)`), confirmed by co-peaking `18:00` evening rush (`NO2` & traffic congestion) and peak first-difference correlation at **`lag = 0h`** (`ΔNO2` vs `ΔTraffic_Speed`: `-0.1130` at `0h`; shifting `+1h` collapses `ΔNO2` vs `ΔTraffic_Congestion` from `+0.0421` to `-0.0012`).
   - Open-Meteo ERA5 uses **instantaneous `t` state** for `P, RH, T, wd, ws` (`ΔO3` vs `ΔT` peaks at `+0.26785` at `lag = 0h`, dropping to `+0.19012` at `+1h`, with `08:00/20:00 HKT = 00/12 UTC` analysis drops) and **preceding-hour accumulation `[t-1h, t]`** for `rainfall` (`09:00/21:00 HKT = 01/13 UTC` ERA5 spin-up jumps). A blanket `+1h` shift worsens daily HKO validation across rainfall/RH/temperature/wind, drops `16` trailing rows (`2021-12-31 23:00`), and leaks across split boundaries.
4. **Physical Units & Code/Notebook Hazards (`S05`, `S06`, `S10`)**:
   - Frozen data stores **`wind_speed` in `m/s`** (matching `context_features.py` Beaufort bounds and `channel_schema.csv`); only prose documentation erroneously says `km/h`.
   - `context_features.py` has critical bugs verified across `294,160` real training windows: naive `np.nanmean(wd)` flips **synoptic monsoon regimes in `16,479` (`5.60%`) windows** and produces `>30°` error in `29,949` (`10.18%`).
   - `overview.ipynb` Cells `23–31` double-denormalize already unnormalized tensors (`PM2.5 μ = +18.36 -> +248.7`, false `0.00%` zero rainfall vs true `68.63%` in sample).
   - Frozen `metadata/station_metadata.csv` rows follow `[80, 73, 74, ..., 81]`, whereas `X_*.npz` station blocks and `data/interim/spatial_distance_matrix.npy` use **sorted `station_id` `[66..83]`** (`0.0` Haversine diff).

---

## 3. Recommended Strategy & Readiness Summary

| Strategic Axis | Recommendation |
| --- | --- |
| **Dataset Version** | **Retain Frozen `v1.0` (`46` SHA256SUMS intact) as canonical benchmark anchor**, paired with a tested `src/dataset/` **Loader & Transform Wrapper** (runtime `/2.0` correction on the `36` doubled timestamps, Config `A`/`B`/`C` channel selection, `16x16` spatial distance loading in `[66..83]` order, Z-score transform, optional local-`10 km` traffic mask) AND a full **documentation errata pass**. Reserve optional `v1.1` only if full external 36-month Speedmap XML + coordinate enrichment or clean materialized tensors are later required. |
| **Feature Config** | Mandate **Config B (11-ch AQ+Met)** as clean unconfounded Hong Kong baseline alongside **Config C (13-ch AQ+Met+S02-Cleaned Traffic)** and **Config A (5-ch AQ-only)** as paper reference ablation. |
| **Next Phase (`4B-R.4B`)** | Implement code fixes (`context_features.py`, `api.py` NaN & buffer timestamps, `datasetContract.js` & `SettingsView.jsx` `420,496` count, `src/dataset/` loader/spatial utilities), update docs (`Final Training Dataset v1.0.md`, `Phase 4C Training Data Manifest.md`, alignment addendum), and expand unit/scientific contract tests **without mutating `v1.0` SHA256SUMS**. |
