# 05 — Exploratory Data Analysis & Unique Station-Hour Statistics

To eliminate artificial `24×` inflation from overlapping 1h-stride sliding windows (`418,992 × 24 = 10,055,808` window steps), all descriptive statistics below were computed strictly after **de-windowing** Frozen Dataset `v1.0` back to the **`420,096` unique active station-hours** (`294,528` train + `62,976` val + `62,592` test; `0.0` overlap discrepancy verified) and correcting the `36` doubled month-boundary traffic timestamps (`÷ 2.0`).

---

## 1. De-Windowed Distribution Across All 13 Channels (`N = 420,096` Active Station-Hours)

| Index | Channel | Unit | Valid Hours | Missing | Mean | Std | Min | Q05 | Median | Q95 | Max |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0` | `pm25` | `µg/m³` | `409,448` | `10,648` | `17.4695` | `12.0294` | `0.00` | `3.00` | `15.00` | `39.00` | `167.00` |
| `1` | `pm10` | `µg/m³` | `408,712` | `11,384` | `29.6666` | `19.3156` | `0.00` | `7.00` | `26.00` | `65.00` | `241.00` |
| `2` | `no2` | `µg/m³` | `408,469` | `11,627` | `42.8134` | `31.0699` | `0.00` | `8.00` | `36.00` | `103.00` | `366.00` |
| `3` | `so2` | `µg/m³` | `409,063` | `11,033` | `4.8515` | `2.9459` | `0.00` | `1.00` | `4.00` | `10.00` | `81.00` |
| `4` | `o3` | `µg/m³` | `409,007` | `11,089` | `50.8046` | `38.6136` | `0.00` | `5.00` | `42.00` | `121.00` | `422.00` |
| `5` | `pressure` | `hPa` | `420,096` | `0` | `1010.5143` | `6.6386` | `986.50` | `999.70` | `1010.40` | `1021.00` | `1029.90` |
| `6` | `relative_humidity` | `%` | `420,096` | `0` | `81.5353` | `14.7116` | `13.00` | `51.00` | `86.00` | `98.00` | `100.00` |
| `7` | `temperature` | `°C` | `420,096` | `0` | `23.1436` | `4.9668` | `2.90` | `14.30` | `24.10` | `29.60` | `35.60` |
| `8` | `rainfall` | `mm` | `420,096` | `0` | `0.2396` | `1.0105` | `0.00` | `0.00` | `0.00` | `1.20` | `61.80` |
| `9` | `wind_direction` | `°` | `420,096` | `0` | `120.3407` | `81.0924` | `0.00` | `14.00` | `97.00` | `265.00` | `360.00` |
| `10` | `wind_speed` | `m/s` | `420,096` | `0` | `3.5439` | `1.7151` | `0.00` | `1.14` | `3.37` | `6.54` | `17.35` |
| `11` | `traffic_speed` *(S02 clean)* | `km/h` | `417,680` | `2,416` | `62.1412` | `5.3613` | `34.76` | `52.39` | `62.70` | `70.35` | `77.91` |
| `12` | `traffic_congestion` *(S02 clean)* | `[0, 1]` | `417,680` | `2,416` | `0.1175` | `0.0639` | `0.00` | `0.0281` | `0.1067` | `0.2306` | `0.5367` |

*(Note why `Train` means differ slightly from 3-year means: Train spans 25 months including two full winters `2019-Q1, 2020-Q1, 2021-Q1` and two summers, whereas Val spans Feb–Jul and Test Jul–Dec; `rainfall` across all `420,096` unique hours is heavily zero-inflated: **`68.16%` exact zeros**, skewness **`14.88`**.)*

---

## 2. Spatial Gradient Across Urban Roadside vs Rural Island Stations

From [s08_station_inventory_and_missingness.csv](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/s08_station_inventory_and_missingness.csv) (`420,864` raw AQ rows):
- **Roadside Urban Canyons (`CB #71`, `C #79`, `MK #81`)**:
  - High primary traffic emissions: `NO2` means `73.43`, `71.95`, `73.94 µg/m³`; `PM2.5` means `24.38`, `19.61`, `20.19 µg/m³`.
  - Strong local NOx titration suppresses ozone: `O3` means drop to **`29.09–34.12 µg/m³`**.
- **Rural Coastal Background (`Tap Mun #76`)**:
  - Lowest primary `NO2` (`9.60 µg/m³`, `-87%` vs Mong Kok) and lowest `PM2.5` (`14.90 µg/m³`).
  - Highest ozone due to minimal local NOx titration + regional transport: **`O3 = 75.11 µg/m³`** (`2.58×` Causeway Bay).
- **Diurnal Timing**: `NO2` peaks at `08:00` (`46.71`) and `18:00` (`58.57`), `O3` and `temperature` peak at `14:00` (`69.57 µg/m³` and `25.47°C`), while nocturnal calibration peaks remain strictly conserved at nominal Hours `1`, `4`, and `12`.

---

## 3. Natural Missingness & Test Benchmark Mask Coverage

- **Natural Pollutants (`55,876` raw hourly NaNs; `2.655%` across `2,104,320` cells)**: Missingness varies from `1.82%` (`CW #80`, `2,388` cells) to `3.62%` (`ST #75`, `4,759` cells) and `3.48%` (`Tap Mun #76`, `4,578` cells).
- **Natural Traffic (`2,416` archive NaNs; `0.575%` of `420,096` split hours)**: Preserved cleanly inside `M_natural[:, :, 11:13] == 0`.
- **Test Benchmark Masks (`12` scenarios across `62,224` windows, `7,261,392` eligible target cells)**:
  - `MCAR` `{10, 30, 50, 70}%`: Empirical `10.07%`, `29.95%`, `49.96%`, `70.03%`.
  - `Temporal Block` `{10, 30, 50, 70}%`: Empirical `10.07%`, `29.95%`, `49.96%`, `70.03%`.
  - `Station Outage` `{1, 2, 4, full}` stations: Exact `6.25%` (`453,636`), `12.50%` (`907,691`), `25.00%` (`1,815,340`), `100.00%` (`7,261,392`) — **`0` overlap with `M_natural == 0`** (`100%` target firewall verified).
