# 06 — Feature Configuration Study: Config A vs Config B vs Config C

## 1. Configuration Taxonomy

| Configuration | Channel Count & Subset | Indices in Frozen `v1.0` | Exogenous Signals Included | Scientific Role |
| --- | --- | :---: | :--- | :--- |
| **Config A** | **`5` channels** (Pollutants Only) | `0..4` (`pm25..o3`) | None | Mirrors CTDI Paper **Dataset A** (purely endogenous spatial-temporal AQ baseline) |
| **Config B** | **`11` channels** (AQ + Meteorology) | `0..10` (`pm25..wind_speed`) | Complete, verified `0`-NaN ERA5 meteorology at all 16 coords | **Primary Unconfounded Multimodal HK Baseline** (`100%` clean offline reproducible, immune to `S01`–`S03` traffic defects) |
| **Config C (Raw)** | **`13` channels** (As Frozen in `v1.0`) | `0..12` (unmodified) | Met + 6-link global IDW harbour traffic *(with `36` doubled hours)* | Exact bit-for-bit anchor for Frozen `v1.0` parity |
| **Config C (Clean)** | **`13` channels** (`S02` + optional `S03` runtime repair) | `0..12` with `/2.0` on `36` timestamps (+ optional local `<=10km` mask) | Met + cleaned harbour traffic *(ablation arm matching CTDI Dataset AU)* | **Recommended Dataset AU Imputation Configuration** |

![Multimodal Correlation Matrix and Roadside vs Tap Mun Signal](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/figures/fig06_multimodal_correlation_and_config_abc.png)

---

## 2. Empirical Correlation & Signal-to-Artifact Assessment

From the de-windowed `420,096` unique station-hour correlation matrix ([config_c_correlation_matrix.csv](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/config_c_correlation_matrix.csv)):
- **Strong Pollutant–Pollutant Couplings (Config A)**: `PM2.5–PM10` (`r = +0.91`), `PM2.5–NO2` (`+0.50`), `NO2–SO2` (`+0.33`), `NO2–O3` (`-0.29`, photochemical titration).
- **Strong Meteorology Couplings Added by Config B (`+6` channels)**:
  - `O3` vs `relative_humidity`: `r = -0.34`; `PM10` vs `relative_humidity`: `-0.41`; `PM10` vs `pressure`: `+0.39`; `PM10` vs `temperature`: `-0.32`; `NO2` vs `wind_speed`: `-0.22`; `PM10` vs `rainfall`: `-0.14` (and `ΔO3` vs `ΔTemp` = `+0.2679`).
  - Zero missing values (`0` NaNs across `420,096` hours) and `100%` exact offline reproducibility.
- **Marginal Value & Limitations of Traffic in Config C (`+2` channels)**:
  - Globally across all `16` stations: `NO2` vs `traffic_speed` = `-0.22`, `NO2` vs `traffic_congestion` = `+0.20`, `PM10` vs `traffic_speed` = `-0.12`.
  - **Crucial Spatial Stratification**:
    - On urban **Roadside stations (`CB, C, MK`)**, traffic correlates physically with vehicle pollutants (`r(NO2, speed)` = `-0.32` to `-0.42`, `r(NO2, cong)` = `+0.18` to `+0.23`).
    - On the **`5` remote stations (`>10 km`)** like **Tap Mun (`#76`)**, harbour congestion has **`r(NO2, cong) = +0.0023`** (`r(NO2, speed) = -0.0178`), while carrying `median r = 0.9401` covariance with urban stations.

---

## 3. Normalization Impact Across Configs A, B, and C (`S02` / `S03`)

From [config_abc_normalization_comparison.csv](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/config_abc_normalization_comparison.csv) fitted strictly on Training unique station-hours (`294,528`):

| Channel | Config A (`5ch`) | Config B (`11ch`) | Config C Raw (`v1.0`) | Config C `S02` Halved | Config C `S02` + `S03` (`<=10km` Train Mean/Std) |
| --- | :---: | :---: | :---: | :---: | :---: |
| Channels `0..4` (AQ) | Exact `v1.0` | Exact `v1.0` | Exact `v1.0` | **Unchanged (`0.0` diff)** | **Unchanged (`0.0` diff)** |
| Channels `5..10` (Met) | *(excluded)* | Exact `v1.0` | Exact `v1.0` | **Unchanged (`0.0` diff)** | **Unchanged (`0.0` diff)** |
| `traffic_speed` (`μ / σ / max`) | *(excluded)* | *(excluded)* | `62.0280 / 5.7545 / 146.66` | **`61.9383 / 5.2141 / 77.86`** | `61.9325 / 5.7953` |
| `traffic_congestion` (`μ / σ / max`) | *(excluded)* | *(excluded)* | `0.1196 / 0.0626 / 0.7959` | **`0.1194 / 0.0622 / 0.5367`** | `0.1188 / 0.0699` |

- Note the **`S02` Z-score spike risk**: Under uncleaned `v1.0` stats (`σ = 5.7545`), `2021-11-30 23:00` (`154.54 km/h`) becomes **`z = +16.08σ`**, and `2021-04-30 23:00` (`0.8351` congestion) becomes **`z = +11.43σ`**. Applying the deterministic `/2.0` correction pulls max Z-scores cleanly back into `+3.0σ / +6.7σ`!
- **Tensor Shapes & Conditioning Notes**: Config A -> `(B, 16, 24, 5)` (or `(N, 24, 5)`), Config B -> `(B, 16, 24, 11)`, Config C -> `(B, 16, 24, 13)`. Evaluation metrics (`MAE`, `RMSE`, `MAPE`, `CRPS`) always score strictly the `5` criteria pollutant channels (`0..4`) over `M_target[:, :, :5]`, making **Config A vs Config B vs Config C directly apples-to-apples comparable on the exact same `7,261,392` test cells**!
