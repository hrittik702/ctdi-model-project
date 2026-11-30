# Phase 4B-R.5 — Context Schema & Deterministic Serialization (`Steps I & L`)

## 1. Versioned Schema & Template Policy
- **Machine-Readable Contract**: `configs/hk_context_contract_v1.json` (`HongKongSemanticContextContract`, `context_schema_version = "2.0.0"`, `serialization_template_version = "hk-semantic-v2.0"`, `context_extractor_version = "2.0.0"`).
- **Supported Formats (`src/context/context_serializer.py`)**:
  1. `narrative` (default): Grammatically concise, deterministic English text with fixed line ordering (`Header`, `Contract`, `Station`, `Temporal Window`, `Meteorology`, `Traffic Proxy`, `Observational Status`, and optional `Observed Target Pollutants`), bounded by `MAX_SERIALIZED_CHARS = 2048` (`~112`–`124` words mean across `hk-b`/`hk-c`, well within the `512`-token ceiling).
  2. `key_value`: Compact pipe-delimited structure (`CONFIG`, `STATION`, `TIME`, `MET`, `TRAFFIC_PROXY_HARBOUR6`, `MISSINGNESS`, optional `OBS_AQ`) for token-efficiency ablations.
  3. `json`: Canonical `sort_keys=True` JSON representation of the extracted dictionary.

---

## 2. Numerical Precision, Units & Missing-Field Representation
- **Fixed Precision & Units**:
  - `temperature`: `.1f °C` (`mean`, `min`, `max`)
  - `relative_humidity`: `.0f %` (`mean`)
  - `pressure`: `.1f hPa` (`mean`)
  - `rainfall`: `.1f mm` 24h preceding-hour accumulation total & `.1f mm/h` peak hourly accumulation
  - `wind_speed`: `.1f m/s` (canonical **D07** unit)
  - `wind_direction`: `.0f°` coming-from circular mean + `R=.2f` concentration (or `direction variable` when `R < 0.25`)
  - `traffic_speed` / `traffic_congestion`: `.1f km/h` and `.2f` saturation index, explicitly prefixed `Traffic Proxy (6-link harbour-tunnel IDW proxy, non-local)`
- **Explicit Excluded / Unavailable Policy**:
  - Excluded by config (`hk-a` met/traffic, `hk-b` traffic): `"Excluded in configuration <config_id>."`
  - Masked outside `10 km` (`hk-c-local-mask-v1` stations `69, 70, 76, 78, 82`): `"Unavailable at this station (>10 km outside 6-link harbour-tunnel proxy radius)."`
  - Unobserved window values: `"Observations unavailable..."` (never fabricated `0.0` or `"calm"` or `"no rain"`).
- **Neutral Scientific Language**: Describes observed run topology (`continuous missing block gap (max Lh) and isolated missing points (K single-hour gaps)`) with zero causal claims (`sensor failure`, `maintenance`, `storm blackout` prohibited).

---

## 3. Verified Production Example (`hk-b`, Train Window `2871`, Boundary Wind Reversal)
- **Legacy arithmetic output**: Averaged northerly winds across `0°/360°` to `169.8°` -> `"southerly"`, `"maritime inflow bringing clean oceanic air"`.
- **Corrected `hk-semantic-v2.0` output**:
```text
[ENVIRONMENTAL CONTEXT: HONG KONG]
Contract: config=hk-b | schema=2.0.0 | template=hk-semantic-v2.0
Station: ID 66 - Sham Shui Po (General Station, Sham Shui Po District)
Temporal Window: 2019-04-30 15:00:00 to 2019-05-01 14:00:00 Asia/Hong_Kong (Calendar Season: Spring, Start Hour: 15:00, Tuesday; crosses month boundary)
Meteorology: Mild temperature (mean 24.0°C, min 21.3°C, max 26.7°C); humid relative humidity (mean 90%); surface pressure 1006.8 hPa. Preceding-hour accumulated rainfall: moderate rain (12.0 mm 24h total, max hourly 3.8 mm/h). Wind: light breeze (3.3 m/s) coming from northerly (341°, R=0.64), consistent with continental outflow bringing regional inland air.
Traffic Proxy: Excluded in configuration hk-b.
Observational Status: Complete target observation (120/120 cells observed, 0.0% missing across 5 target pollutants).
```
