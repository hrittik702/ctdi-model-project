# Phase 4B-R.4B — Feature Configurations, Temporal Alignment & Units (`D01–D03`, `D06`, `D07`)

## 1. Configuration Registry (`src/dataset/configurations.py`)
`resolve_configuration(config_id=None)` anchors every configuration directly against frozen `data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/channel_schema.csv` and resolves `None` strictly to **`hk-b`** (`DEFAULT_CONFIGURATION_ID = "hk-b"`):

| `config_id` | Channels | Channel List | Default | Experimental / Audit | Runtime Transforms |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **`hk-b`** | `11` | `pm25, pm10, no2, so2, o3, pressure, relative_humidity, temperature, rainfall, wind_direction, wind_speed` | **Yes (`D01`)** | No | None |
| **`hk-a`** | `5` | `pm25, pm10, no2, so2, o3` | No (`D02`) | No | None |
| **`hk-c`** | `13` | `hk-b` + `traffic_speed, traffic_congestion` | No (`D03`) | No (ablation) | `hk-traffic-double-aggregation-fix-v1` |
| **`hk-c-local-mask-v1`** | `13` | `hk-b` + `traffic_speed, traffic_congestion` | No (`D05`) | **Yes (`is_experimental_variant`)** | `S02` + `hk-local-radius-traffic-mask-v1` |
| **`hk-v1.0-raw`** | `13` | `hk-b` + `traffic_speed, traffic_congestion` | No (`D10`) | **Yes (`is_historical_unmodified`)** | None (unfixed v1.0 audit view) |

---

## 2. Canonical Physical Units (`D07`)
- `EXPECTED_SOURCE_UNITS["wind_speed"] = "m/s"` is enforced across `configurations.py`, `normalization.py`, `configs/hk_normalization_stats_v1.json`, `configs/hong_kong_dataset_contract.json`, and updated research specs/notebooks.
- No `x 3.6` scaling is performed on stored or runtime tensors.
- `rainfall` (Channel `8`, `mm`) preserves explicit documentation that it serves as ERA5 wet-scavenging substitute for irrecoverable public HKO visibility.

---

## 3. Temporal Join Policy (`D06`)
`TEMPORAL_ALIGNMENT_CONTRACT` defines `policy_name = "zero_hour_exact_join_v1"` with `join_shift_hours = 0` (`Asia/Hong_Kong`, `UTC+8`), explicitly revoking the historical 2026-09-14 blanket `+1h` mandate:
- HKEPD `HOUR - 1` and TD Speedmap hourly floor strings both index `[t, t+1h)` interval starts (`0h` shift).
- ERA5 meteorology provides instantaneous surface states at `t` (`pressure, relative_humidity, temperature, wind_direction, wind_speed`) and preceding-hour precipitation `[t-1h, t]` (`rainfall`), retained at `lag=0h` as antecedent scavenging context without causal shift inside symmetric `24h` retrospective windows.
- `research/Checkpoints/2026-09-14.md` carries a prominent Partial Supersession Notice preserving diurnal findings (`Sections 1–3`) while revoking `Section 4`.
