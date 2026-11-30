# Phase 4B-R.5 — Scientific Context Corrections (`Steps C, D, E, F, N`)

## 1. Circular Wind Direction Extraction & Production Impact (`Step C`)
- **Estimator (`compute_circular_wind_stats()`)**: Meteorological coming-from angles $\theta \in [0^\circ, 360^\circ]$ clockwise from True North are aggregated via unit-vector components $\bar{s} = \frac{1}{N}\sum \sin\theta_i$, $\bar{c} = \frac{1}{N}\sum \cos\theta_i$, resultant concentration $R = \sqrt{\bar{s}^2 + \bar{c}^2} \in [0, 1]$, and $\bar{\theta} = \operatorname{atan2}(\bar{s}, \bar{c}) \bmod 360^\circ$.
- **Degenerate, Ambiguous, Calm & Missing Regimes (`describe_wind()`)**:
  - Missing wind (`0` observed hours) emits `"unavailable"` — never `"calm"`.
  - Calm wind (`< 1.5 m/s`) emits `"calm"` and `"stagnant air mass with weak dispersion"` (`< 0.5 m/s` sets direction `"calm / variable"`).
  - Degenerate opposing/uniform directions ($R < 10^{-6}$) set `mean_wind_dir_deg = None`, `dir_desc = "variable"`, `regime = "variable multi-directional flow"`.
  - Weakly concentrated shifting winds ($10^{-6} \le R < 0.25$) set `is_direction_ambiguous = True`, `dir_desc = "variable"`, `regime = "variable shifting atmospheric flow"`, preventing unstable monsoon claims.
- **Empirical Audit Across All `294,160` Hong Kong Training Windows (`analysis/wind_circular_vs_arithmetic_summary.json`)**:
  - Angular error $|\Delta\theta|$: mean `9.67°`, median `0.18°`, p90 `30.01°`, p95 `60.86°`, p99 `142.13°`, max `180.00°`.
  - `> 15°` error: **`45,791` windows (`15.57%`)**; `> 30°` error: **`29,949` windows (`10.18%`)** — exact match to the historical Phase 4B-R.4A reference (`29,949`); `> 90°` error: **`8,716` windows (`2.96%`)**.
  - Pure circular vs arithmetic (`R=1.0`): **`43,509`** sector changes and **`16,477`** synoptic regime flips (within `2` float-precision boundary ties at `112.5°/292.5°` of the `16,479` historical reference, where `0.0/360.0` snapping in float64 resolves boundary rounding cleanly).
  - With the new `R < 0.25` ambiguity guard (`3,786` windows total = `1.29%`, including **`2,536`** non-calm shifting-wind windows): **`44,224`** direction descriptors and **`17,179`** synoptic regime descriptions are corrected relative to legacy arithmetic averaging.

---

## 2. Temporal & Seasonal Corrections (`Step D`)
- `extract_temporal_context()` localizes naive timestamps and converts timezone-aware timestamps (e.g. UTC `Z`) strictly to `Asia/Hong_Kong` (`UTC+8`).
- Explicit calendar metadata conflicting with `start_timestamp` (including `month=0`) raises `ValueError`; omitted fields derive directly from `start_timestamp`.
- Across the `294,160` training windows (`winter: 82,960`, `spring: 70,656`, `summer: 70,656`, `autumn: 69,888`), **`224,272` non-autumn windows (`76.24%`)** were rescued from silent `month=0 -> "autumn"` misclassification when using minimal window metadata.
- Multi-hour boundary flags record `281,888` cross-midnight, `9,200` cross-month, `2,944` cross-season, and `736` cross-year training windows.

---

## 3. Physical-Unit Meteorology & Normalization Safety (`Step E`)
- Canonical `wind_speed` unit is enforced as **`m/s`** (`EXPECTED_SOURCE_UNITS`), with `MeteorologicalThresholds` separating statutory HKO warning bounds from configurable comfort heuristics.
- `resolve_model_visible_physical_array()` rejects unflagged standardized tensors via physical plausibility bounds (`pressure=0.0 hPa < 850 hPa` raises `ValueError`), supports explicit `representation="normalized"` (`z_score`, `log1p`, `min_max`, `robust`) via `FeatureNormalizer.denormalize()` (reversing `expm1` on `rainfall`), and wipes `model_observation_mask == 0` to `np.nan` immediately after denormalization.
- Preceding-hour accumulation (`[t-1h, t]`) is preserved for `rainfall`; all-missing rainfall emits `"unavailable"` rather than `np.nansum([]) -> 0.0 mm`.

---

## 4. Non-Exclusive Missingness-Pattern Analysis (`Step F`)
- `describe_missingness()` performs run-length decomposition on `model_observation_mask` over target pollutants (`120` cells/window), recording `contiguous_block_count` (`>= 2h`), `longest_contiguous_gap_hours`, `isolated_missing_count` (`1h`), `completely_missing_channels`, `is_mixed_pattern`, and `auxiliary_availability` without causal attribution.
- Across `294,160` natural training windows (`analysis/temporal_and_missingness_summary.json`): `147,340` complete, `83,556` pure isolated, `34,381` pure block, and **`28,883` mixed block+isolated windows** — including **`13,332` windows** where legacy `np.all(np.diff == 1)` missed every contiguous block across all 5 channels.
