"""Scientific feature extraction and physical thresholding for Hong Kong context synthesis.

Implements Steps C, D, E, F, G, H, and J of Phase 4B-R.5:
- Circular wind direction statistics (`atan2(mean(sin), mean(cos)) % 360`) with resultant
  vector concentration `R` and ambiguity / calm / missing separation (never classifying
  missing wind as calm or unstable directions as confident monsoon regimes).
- Canonical `Asia/Hong_Kong` timestamp parsing and meteorological calendar season mapping
  with explicit conflict detection when optional metadata disagrees with timestamps.
- Strict physical-unit thresholding (`wind_speed` in `m/s`, preceding-hour `rainfall` in `mm`,
  `temperature` in `degC`, `relative_humidity` in `%`, `pressure` in `hPa`) and explicit
  inverse normalization support (including `log1p` rainfall) via `src.context.contract`.
- Non-exclusive missingness-pattern analysis over `model_observation_mask` (capturing mixed
  contiguous blocks + isolated single-hour gaps without unsupported causal attributions).
- Configuration-aware feature isolation (`hk-a`, `hk-b` default, `hk-c`, `hk-c-local-mask-v1`).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import numpy as np
import pandas as pd

from src.context.contract import (
    CANONICAL_TIMEZONE,
    CONTEXT_EXTRACTOR_VERSION,
    CONTEXT_SCHEMA_VERSION,
    DEFAULT_METEOROLOGICAL_THRESHOLDS,
    MeteorologicalThresholds,
    SafeSynchronizedContextInput,
    resolve_model_visible_physical_array,
)
from src.dataset.configurations import (
    DEFAULT_CONFIGURATION_ID,
    EXPECTED_SOURCE_CHANNEL_NAMES,
    FeatureConfiguration,
    resolve_configuration,
)
from src.dataset.normalization import FeatureNormalizer


# Legacy 13-channel constants preserved for backward compatibility
CHANNEL_NAMES = list(EXPECTED_SOURCE_CHANNEL_NAMES)
POLLUTANT_INDICES = [0, 1, 2, 3, 4]
MET_INDICES = [5, 6, 7, 8, 9, 10]
TRAFFIC_INDICES = [11, 12]


# ==============================================================================
# 1. PHYSICAL-UNIT DESCRIPTOR & CIRCULAR STATISTICS FUNCTIONS
# ==============================================================================


def describe_temperature(
    temp_c: Optional[float],
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> str:
    """Categorize ambient temperature in degrees Celsius (`degC`).

    Statutory HKO references: Cold Weather Warning (<= 12.0 degC), Very Hot (>= 33.0 degC).
    Intermediate comfort bins are documented heuristics configurable via `MeteorologicalThresholds`.
    """
    if temp_c is None or np.isnan(temp_c):
        return "unavailable"
    val = float(temp_c)
    if val < -45.0 or val > 60.0:
        raise ValueError(f"Physically implausible ambient temperature {val} degC.")
    if val < thresholds.intensely_cold_c:
        return "intensely cold"
    if val <= thresholds.cold_c:
        return "cold"
    if val < thresholds.cool_c:
        return "cool"
    if val < thresholds.mild_c:
        return "mild"
    if val < thresholds.warm_c:
        return "warm"
    if val < thresholds.hot_c:
        return "hot"
    return "very hot"


def describe_humidity(
    rh_pct: Optional[float],
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> str:
    """Categorize relative humidity percentage (`%` in `[0, 100]`)."""
    if rh_pct is None or np.isnan(rh_pct):
        return "unavailable"
    val = float(rh_pct)
    if val < 0.0 or val > 105.0:
        raise ValueError(f"Physically invalid relative humidity {val}% (expected [0, 100]%).")
    if val < thresholds.very_dry_rh_pct:
        return "very dry"
    if val < thresholds.dry_rh_pct:
        return "dry"
    if val < thresholds.comfortable_rh_pct:
        return "comfortable"
    if val < thresholds.humid_rh_pct:
        return "humid"
    return "very humid"


def describe_rainfall(
    rain_total_mm: Optional[float],
    rain_max_hourly: Optional[float],
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> str:
    """Categorize preceding-hour accumulated rainfall (`mm`) over window total and peak hour."""
    if (
        rain_total_mm is None
        or rain_max_hourly is None
        or np.isnan(rain_total_mm)
        or np.isnan(rain_max_hourly)
    ):
        return "unavailable"
    tot = float(rain_total_mm)
    mx = float(rain_max_hourly)
    if tot < 0.0 or mx < 0.0:
        raise ValueError(f"Negative rainfall ({tot} mm total, {mx} mm/h max) is physically invalid.")
    if tot < thresholds.measurable_rain_mm:
        return "no rain"
    if mx >= thresholds.torrential_rain_hourly_mm or tot >= thresholds.torrential_rain_total_mm:
        return "torrential downpour"
    if mx >= thresholds.heavy_rain_hourly_mm or tot >= thresholds.heavy_rain_total_mm:
        return "heavy rain"
    if mx >= thresholds.moderate_rain_hourly_mm or tot >= thresholds.moderate_rain_total_mm:
        return "moderate rain"
    return "light rain"


def compute_circular_wind_stats(
    wind_dir_deg: Sequence[float],
    wind_speed_ms: Optional[Sequence[float]] = None,
    *,
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> Dict[str, Any]:
    """Compute circular mean wind direction and directional concentration `R` (Step C).

    Meteorological convention:
        Angles in `[0, 360]` degrees clockwise from True North represent the direction
        **from which** the wind blows (`0/360` = northerly from North, `90` = easterly
        from East, `180` = southerly from South, `270` = westerly from West).

    Uses unweighted unit-vector circular averaging as the primary directional estimator:
        mean_sin = mean(sin(theta)), mean_cos = mean(cos(theta))
        R = hypot(mean_sin, mean_cos) in [0, 1]
        mean_direction = degrees(atan2(mean_sin, mean_cos)) % 360
    When `R < 1e-6` (opposing/uniform directions), directional mean is undefined (`None`).
    When `R < min_directional_resultant_length`, `is_direction_ambiguous` is flagged `True`.
    """
    wd_arr = np.asarray(wind_dir_deg, dtype=np.float64)
    if np.any(np.isinf(wd_arr)):
        raise ValueError("Infinite values encountered in wind_direction.")
    finite_wd_mask = np.isfinite(wd_arr)
    valid_wd = wd_arr[finite_wd_mask]

    if valid_wd.size > 0 and (np.any(valid_wd < 0.0) or np.any(valid_wd > 360.0)):
        raise ValueError(
            f"Wind direction out of valid [0, 360] degree bounds: "
            f"[{float(valid_wd.min()):.2f}, {float(valid_wd.max()):.2f}]."
        )

    mean_ws: Optional[float] = None
    observed_ws_hours = 0
    vec_weighted_dir: Optional[float] = None

    if wind_speed_ms is not None:
        ws_arr = np.asarray(wind_speed_ms, dtype=np.float64)
        if np.any(np.isinf(ws_arr)):
            raise ValueError("Infinite values encountered in wind_speed.")
        finite_ws_mask = np.isfinite(ws_arr)
        valid_ws = ws_arr[finite_ws_mask]
        if valid_ws.size > 0:
            if np.any(valid_ws < 0.0):
                raise ValueError(f"Negative wind speed {float(valid_ws.min()):.4f} m/s is invalid.")
            mean_ws = float(np.mean(valid_ws))
            observed_ws_hours = int(valid_ws.size)

        # Supplementary speed-weighted vector direction where both speed & direction are observed
        if ws_arr.shape == wd_arr.shape:
            joint = finite_wd_mask & finite_ws_mask & (ws_arr > 0.0)
            if np.any(joint):
                th_j = np.deg2rad(wd_arr[joint])
                sp_j = ws_arr[joint]
                w_sin = float(np.sum(sp_j * np.sin(th_j)))
                w_cos = float(np.sum(sp_j * np.cos(th_j)))
                if np.hypot(w_sin, w_cos) >= 1e-6 * float(np.sum(sp_j)):
                    v_deg = float(np.rad2deg(np.arctan2(w_sin, w_cos)) % 360.0)
                    vec_weighted_dir = 0.0 if np.isclose(v_deg, 360.0, atol=1e-6) else v_deg

    if valid_wd.size == 0:
        return {
            "available": mean_ws is not None,
            "direction_available": False,
            "speed_available": mean_ws is not None,
            "observed_direction_hours": 0,
            "observed_speed_hours": observed_ws_hours,
            "mean_wind_speed_ms": mean_ws,
            "mean_sin": None,
            "mean_cos": None,
            "resultant_length": None,
            "circular_variance": None,
            "mean_wind_dir_deg": None,
            "vector_weighted_dir_deg": None,
            "is_calm": bool(mean_ws is not None and mean_ws < thresholds.calm_wind_ms),
            "is_direction_ambiguous": False,
            "ambiguity_reason": None,
            "direction_convention": "coming_from_degrees_clockwise_from_north",
        }

    theta = np.deg2rad(valid_wd)
    mean_sin = float(np.mean(np.sin(theta)))
    mean_cos = float(np.mean(np.cos(theta)))
    r_len = float(np.clip(np.hypot(mean_sin, mean_cos), 0.0, 1.0))
    circ_var = float(1.0 - r_len)

    if r_len < 1e-6:
        mean_dir = None
        is_ambiguous = True
        ambig_reason = "degenerate_opposing_or_uniform_directions"
    else:
        raw_deg = float(np.rad2deg(np.arctan2(mean_sin, mean_cos)) % 360.0)
        if np.isclose(raw_deg, 360.0, atol=1e-6) or np.isclose(raw_deg, 0.0, atol=1e-6):
            raw_deg = 0.0
        mean_dir = raw_deg
        is_ambiguous = bool(r_len < thresholds.min_directional_resultant_length)
        ambig_reason = "weak_directional_concentration" if is_ambiguous else None

    return {
        "available": True,
        "direction_available": True,
        "speed_available": mean_ws is not None,
        "observed_direction_hours": int(valid_wd.size),
        "observed_speed_hours": observed_ws_hours,
        "mean_wind_speed_ms": mean_ws,
        "mean_sin": mean_sin,
        "mean_cos": mean_cos,
        "resultant_length": r_len,
        "circular_variance": circ_var,
        "mean_wind_dir_deg": mean_dir,
        "vector_weighted_dir_deg": vec_weighted_dir,
        "is_calm": bool(mean_ws is not None and mean_ws < thresholds.calm_wind_ms),
        "is_direction_ambiguous": is_ambiguous,
        "ambiguity_reason": ambig_reason,
        "direction_convention": "coming_from_degrees_clockwise_from_north",
    }


def _compass_sector(deg: float) -> Tuple[str, str]:
    d = float(deg) % 360.0
    if 22.5 <= d < 67.5:
        return "northeasterly", "NE"
    if 67.5 <= d < 112.5:
        return "easterly", "E"
    if 112.5 <= d < 157.5:
        return "southeasterly", "SE"
    if 157.5 <= d < 202.5:
        return "southerly", "S"
    if 202.5 <= d < 247.5:
        return "southwesterly", "SW"
    if 247.5 <= d < 292.5:
        return "westerly", "W"
    if 292.5 <= d < 337.5:
        return "northwesterly", "NW"
    return "northerly", "N"


def describe_wind(
    speed_ms: Optional[float],
    direction_deg: Optional[float],
    *,
    resultant_length: Optional[float] = 1.0,
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> Tuple[str, str, str]:
    """Categorize wind speed (`m/s`), coming-from compass direction, and HK synoptic regime.

    Strictly distinguishes:
    - Missing wind (`None`/`NaN`) -> `'unavailable'` (never `'calm'`).
    - Calm wind (`speed_ms < 1.5 m/s`) -> `'calm'` / `'stagnant air mass with weak dispersion'`.
    - Ambiguous / opposing wind (`resultant_length < min_directional_resultant_length`) ->
      `'variable'` / `'variable shifting atmospheric flow'` (avoids unstable monsoon labels).
    """
    speed_missing = speed_ms is None or np.isnan(speed_ms)
    dir_missing = direction_deg is None or np.isnan(direction_deg)

    if not speed_missing:
        sp = float(speed_ms)
        if sp < 0.0:
            raise ValueError(f"Negative wind speed {sp} m/s is physically invalid.")
        if sp < thresholds.calm_wind_ms:
            speed_desc = "calm"
        elif sp < thresholds.light_breeze_ms:
            speed_desc = "light breeze"
        elif sp < thresholds.moderate_breeze_ms:
            speed_desc = "moderate breeze"
        elif sp < thresholds.fresh_wind_ms:
            speed_desc = "fresh wind"
        elif sp < thresholds.strong_wind_ms:
            speed_desc = "strong wind"
        else:
            speed_desc = "gale force wind"
    else:
        sp = np.nan
        speed_desc = "unavailable"

    if not dir_missing:
        dg = float(direction_deg)
        if dg < 0.0 or dg > 360.0:
            raise ValueError(f"Wind direction {dg} deg outside valid [0, 360] bounds.")
    else:
        dg = np.nan

    is_degenerate = resultant_length is not None and not np.isnan(resultant_length) and resultant_length < 1e-6
    is_weak_r = (
        resultant_length is not None
        and not np.isnan(resultant_length)
        and resultant_length < thresholds.min_directional_resultant_length
    )

    # 1. Near-standstill calm speed (< 0.5 m/s) renders wind vane direction physically indeterminate
    if not speed_missing and sp < thresholds.calm_direction_cutoff_ms:
        return speed_desc, "calm / variable", "stagnant air mass with weak dispersion"

    # 2. Direction degenerate or weakly concentrated
    if is_degenerate:
        dir_desc = "variable"
        regime = (
            "stagnant air mass with weak dispersion"
            if (not speed_missing and sp < thresholds.calm_wind_ms)
            else "variable multi-directional flow"
        )
        return speed_desc, dir_desc, regime

    if is_weak_r:
        dir_desc = "variable"
        regime = (
            "stagnant air mass with weak dispersion"
            if (not speed_missing and sp < thresholds.calm_wind_ms)
            else "variable shifting atmospheric flow"
        )
        return speed_desc, dir_desc, regime

    # 3. Missing direction (not caused by R=0 degeneracy)
    if dir_missing:
        regime = (
            "stagnant air mass with weak dispersion"
            if (not speed_missing and sp < thresholds.calm_wind_ms)
            else "unavailable"
        )
        return speed_desc, "unavailable", regime

    # 4. Concentrated valid direction (neutral sector description; climatological label marked heuristic)
    dir_desc, sector = _compass_sector(dg)
    if not speed_missing and sp < thresholds.calm_wind_ms:
        regime = "stagnant air mass with weak dispersion"
    elif sector in ("N", "NE", "E", "NW"):
        regime = (
            "northerly-to-easterly sector flow "
            "(heuristic continental outflow climatology; air-mass source unverified)"
        )
    elif sector in ("S", "SW", "SE"):
        regime = (
            "southerly sector flow "
            "(heuristic maritime inflow climatology; air-mass source unverified)"
        )
    else:
        regime = "westerly sector flow (transitional directional regime; air-mass source unverified)"

    return speed_desc, dir_desc, regime


def describe_traffic(
    mean_speed: Optional[float],
    mean_congestion: Optional[float],
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> Tuple[str, str]:
    """Categorize 6-link harbour-tunnel proxy speed (`km/h`) and saturation (`[0, 1]`)."""
    if mean_speed is None or np.isnan(mean_speed):
        speed_cat = "unavailable"
    else:
        sp = float(mean_speed)
        if sp < 0.0:
            raise ValueError(f"Negative traffic speed {sp} km/h is invalid.")
        if sp < thresholds.heavy_traffic_speed_kmh:
            speed_cat = "heavy corridor congestion"
        elif sp < thresholds.moderate_traffic_speed_kmh:
            speed_cat = "moderate vehicular flow"
        else:
            speed_cat = "smooth free-flow traffic"

    if mean_congestion is None or np.isnan(mean_congestion):
        cong_cat = "unavailable"
    else:
        cg = float(mean_congestion)
        if cg < 0.0 or cg > 1.0:
            raise ValueError(f"Traffic congestion index {cg} outside valid [0, 1] bounds.")
        if cg < thresholds.low_congestion_index:
            cong_cat = "low saturation"
        elif cg < thresholds.moderate_congestion_index:
            cong_cat = "moderate saturation"
        else:
            cong_cat = "severe saturation"

    return speed_cat, cong_cat


# ==============================================================================
# 2. TEMPORAL & SEASONAL EXTRACTION (STEP D)
# ==============================================================================


def _month_to_season(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    if month in (9, 10, 11):
        return "autumn"
    raise ValueError(f"Invalid calendar month: {month} (expected 1..12).")


def _hour_to_time_of_day(hour: int) -> str:
    if 0 <= hour < 6:
        return "night"
    if 6 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "afternoon"
    return "evening"


def _parse_hk_timestamp(ts_value: Any, *, field_name: str) -> pd.Timestamp:
    if ts_value is None or (isinstance(ts_value, str) and not ts_value.strip()):
        raise ValueError(f"Missing required timestamp '{field_name}'.")
    try:
        ts = pd.Timestamp(ts_value)
    except Exception as exc:
        raise ValueError(f"Invalid timestamp '{ts_value}' in '{field_name}': {exc}") from exc
    if pd.isna(ts):
        raise ValueError(f"Unparseable NaT timestamp in '{field_name}'.")
    if ts.tzinfo is not None:
        return ts.tz_convert(CANONICAL_TIMEZONE)
    return ts.tz_localize(CANONICAL_TIMEZONE)


def extract_temporal_context(
    metadata: Mapping[str, Any],
    *,
    window_hours: int = 24,
) -> Dict[str, Any]:
    """Derive verified temporal and seasonal context in canonical `Asia/Hong_Kong` timezone."""
    raw_start = metadata.get("start_timestamp", metadata.get("window_start"))
    start_hk = _parse_hk_timestamp(raw_start, field_name="start_timestamp")
    expected_end_hk = start_hk + pd.Timedelta(hours=int(window_hours) - 1)

    raw_end = metadata.get("end_timestamp", metadata.get("window_end"))
    if raw_end is not None and str(raw_end).strip() != "":
        end_hk = _parse_hk_timestamp(raw_end, field_name="end_timestamp")
        if end_hk != expected_end_hk:
            raise ValueError(
                f"Conflicting end_timestamp {end_hk.strftime('%Y-%m-%d %H:%M:%S')} vs expected "
                f"{expected_end_hk.strftime('%Y-%m-%d %H:%M:%S')} for {window_hours}h window starting "
                f"{start_hk.strftime('%Y-%m-%d %H:%M:%S')}."
            )
    else:
        end_hk = expected_end_hk

    # Validate any explicitly supplied calendar fields against start_hk (rejecting month=0 or conflicts)
    explicit_checks = (
        ("year", start_hk.year),
        ("month", start_hk.month),
        ("day", start_hk.day),
        ("start_hour", start_hk.hour),
    )
    for key, expected_val in explicit_checks:
        if key in metadata and metadata[key] is not None:
            provided_val = int(metadata[key])
            if provided_val != expected_val:
                raise ValueError(
                    f"Explicit metadata '{key}={provided_val}' conflicts with timestamp "
                    f"'{start_hk.strftime('%Y-%m-%d %H:%M:%S')}' ({CANONICAL_TIMEZONE} {key}={expected_val})."
                )

    mid_hk = start_hk + pd.Timedelta(hours=int(window_hours) // 2)
    start_season = _month_to_season(start_hk.month)
    end_season = _month_to_season(end_hk.month)
    start_weekend = bool(start_hk.day_of_week >= 5)
    end_weekend = bool(end_hk.day_of_week >= 5)

    return {
        "start_timestamp": start_hk.strftime("%Y-%m-%d %H:%M:%S"),
        "end_timestamp": end_hk.strftime("%Y-%m-%d %H:%M:%S"),
        "midpoint_timestamp": mid_hk.strftime("%Y-%m-%d %H:%M:%S"),
        "timezone": CANONICAL_TIMEZONE,
        "window_hours": int(window_hours),
        "anchor_policy": "window_start_with_interval_boundary_flags",
        "year": int(start_hk.year),
        "month": int(start_hk.month),
        "day": int(start_hk.day),
        "start_hour": int(start_hk.hour),
        "end_hour": int(end_hk.hour),
        "day_of_week": start_hk.day_name(),
        "is_weekend": start_weekend,
        "start_time_of_day": _hour_to_time_of_day(start_hk.hour),
        "covers_full_diurnal_cycle": bool(window_hours == 24),
        "season": start_season,
        "end_season": end_season,
        "season_definition": "nh_meteorological_calendar_djf_mam_jja_son",
        "crosses_midnight": bool(start_hk.date() != end_hk.date()),
        "crosses_weekend_boundary": bool(start_weekend != end_weekend),
        "crosses_month_boundary": bool(start_hk.month != end_hk.month),
        "crosses_year_boundary": bool(start_hk.year != end_hk.year),
        "crosses_season_boundary": bool(start_season != end_season),
    }


# ==============================================================================
# 3. MISSINGNESS-PATTERN ANALYSIS (STEP F)
# ==============================================================================


def _compute_missing_run_lengths(obs_col_1d: np.ndarray) -> List[int]:
    """Compute lengths of contiguous unobserved (`0`) runs along a 1D binary mask."""
    miss = (np.asarray(obs_col_1d) == 0).astype(np.int8)
    if miss.size == 0 or not np.any(miss):
        return []
    padded = np.concatenate(([0], miss, [0]))
    diffs = np.diff(padded)
    starts = np.where(diffs == 1)[0]
    ends = np.where(diffs == -1)[0]
    return [int(e - s) for s, e in zip(starts, ends)]


def describe_missingness(
    mask_24h: np.ndarray,
    pollutant_indices: Sequence[int] = POLLUTANT_INDICES,
    *,
    feature_names: Optional[Sequence[str]] = None,
    contiguous_block_min_hours: int = 2,
) -> Dict[str, Any]:
    """Analyze model-visible missingness patterns without exclusive category bias or causal claims."""
    arr = np.asarray(mask_24h)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D window mask (T, C), got shape {arr.shape}")
    t_len, c_dim = arr.shape
    names = list(feature_names) if feature_names is not None else CHANNEL_NAMES[:c_dim]
    if len(names) != c_dim:
        raise ValueError(f"feature_names length ({len(names)}) != mask columns ({c_dim})")

    pol_idx = [int(i) for i in pollutant_indices]
    pol_mask = (arr[:, pol_idx] > 0).astype(np.uint8)
    total_cells = int(pol_mask.size)
    observed_cells = int(np.sum(pol_mask))
    missing_cells = int(total_cells - observed_cells)
    missing_pct = float((missing_cells / total_cells) * 100.0) if total_cells > 0 else 0.0

    affected_pollutants: List[Tuple[str, int]] = []
    per_pollutant: Dict[str, Any] = {}
    completely_missing_channels: List[str] = []
    total_block_runs = 0
    total_isolated_points = 0
    longest_gap = 0

    for local_i, col_idx in enumerate(pol_idx):
        ch_name = names[col_idx]
        col = pol_mask[:, local_i]
        ch_obs = int(np.sum(col))
        ch_miss = int(t_len - ch_obs)
        runs = _compute_missing_run_lengths(col)
        blocks = [r for r in runs if r >= contiguous_block_min_hours]
        isolated = sum(1 for r in runs if r < contiguous_block_min_hours)
        ch_longest = max(runs) if runs else 0

        if ch_miss > 0:
            affected_pollutants.append((ch_name, ch_miss))
        if ch_obs == 0:
            completely_missing_channels.append(ch_name)

        total_block_runs += len(blocks)
        total_isolated_points += int(isolated)
        longest_gap = max(longest_gap, ch_longest)

        per_pollutant[ch_name] = {
            "observed_hours": ch_obs,
            "missing_hours": ch_miss,
            "missing_pct": round((ch_miss / t_len) * 100.0, 2) if t_len > 0 else 0.0,
            "run_lengths": runs,
            "contiguous_block_runs": blocks,
            "isolated_missing_hours": int(isolated),
            "longest_contiguous_gap_hours": int(ch_longest),
            "is_completely_missing": bool(ch_obs == 0),
        }

    has_blocks = total_block_runs > 0
    has_isolated = total_isolated_points > 0
    is_mixed = has_blocks and has_isolated
    is_all_missing = missing_cells == total_cells and total_cells > 0

    pattern_tags: List[str] = []
    if missing_cells == 0:
        severity = "none"
        pattern = "complete observation"
        pattern_tags.append("complete_observation")
    elif is_all_missing:
        severity = "extreme"
        pattern = "completely unobserved target window"
        pattern_tags.extend(["completely_unobserved_station_window", "contiguous_block"])
    else:
        if missing_pct < 10.0:
            severity = "minor"
        elif missing_pct <= 50.0:
            severity = "moderate"
        else:
            severity = "severe"

        if has_blocks:
            pattern_tags.append("contiguous_block")
        if has_isolated:
            pattern_tags.append("isolated_points")
        if is_mixed:
            pattern_tags.append("mixed_block_and_point_gaps")
        if completely_missing_channels:
            pattern_tags.append("complete_channel_missing")

        if is_mixed:
            pattern = (
                f"mixed pattern with continuous missing block gap (max {longest_gap}h) "
                f"and isolated missing points ({total_isolated_points} single-hour gaps)"
            )
        elif has_blocks:
            pattern = f"continuous missing block gap (max {longest_gap}h)"
        else:
            pattern = f"isolated single-hour missing points ({total_isolated_points} gaps)"

    # Auxiliary covariate availability (kept strictly distinct from target pollutant cells)
    aux_indices = [i for i in range(c_dim) if i not in set(pol_idx)]
    auxiliary_availability: Dict[str, Any] = {}
    for ai in aux_indices:
        ch_name = names[ai]
        aux_obs = int(np.sum(arr[:, ai] > 0))
        auxiliary_availability[ch_name] = {
            "observed_hours": aux_obs,
            "missing_hours": int(t_len - aux_obs),
            "available": bool(aux_obs > 0),
        }

    return {
        "missing_cells": missing_cells,
        "observed_cells": observed_cells,
        "total_cells": total_cells,
        "missing_pct": round(missing_pct, 4),
        "severity": severity,
        "pattern": pattern,
        "pattern_tags": pattern_tags,
        "has_contiguous_blocks": has_blocks,
        "has_isolated_points": has_isolated,
        "is_mixed_pattern": is_mixed,
        "is_complete_window_unobserved": is_all_missing,
        "contiguous_block_count": int(total_block_runs),
        "longest_contiguous_gap_hours": int(longest_gap),
        "isolated_missing_count": int(total_isolated_points),
        "completely_missing_channels": completely_missing_channels,
        "affected_pollutants": affected_pollutants,
        "per_pollutant": per_pollutant,
        "auxiliary_availability": auxiliary_availability,
    }


# ==============================================================================
# 4. CONFIGURATION-AWARE WINDOW & SYNCHRONIZED CONTEXT EXTRACTION
# ==============================================================================


def _extract_met_context_from_visible(
    phys_2d: np.ndarray,
    mask_2d: np.ndarray,
    idx_map: Mapping[str, int],
    *,
    config_id: str,
    thresholds: MeteorologicalThresholds,
) -> Dict[str, Any]:
    met_channels = ("pressure", "relative_humidity", "temperature", "rainfall", "wind_direction", "wind_speed")
    if not all(ch in idx_map for ch in met_channels):
        return {
            "available": False,
            "status": f"excluded_by_configuration_{config_id}",
            "mean_temp_c": None,
            "min_temp_c": None,
            "max_temp_c": None,
            "temp_descriptor": "unavailable",
            "mean_rh_pct": None,
            "min_rh_pct": None,
            "max_rh_pct": None,
            "rh_descriptor": "unavailable",
            "mean_pressure_hpa": None,
            "rain_total_mm": None,
            "rain_max_hourly_mm": None,
            "rain_observed_hours": 0,
            "rain_accumulation_semantics": "preceding_hour_t_minus_1h_to_t",
            "rain_descriptor": "unavailable",
            "mean_wind_speed_ms": None,
            "wind_speed_unit": "m/s",
            "mean_wind_dir_deg": None,
            "wind_resultant_length": None,
            "is_wind_direction_ambiguous": False,
            "wind_speed_descriptor": "unavailable",
            "wind_direction_descriptor": "unavailable",
            "synoptic_regime": "unavailable",
        }

    def _obs_vals(ch_name: str) -> np.ndarray:
        ci = idx_map[ch_name]
        v = phys_2d[:, ci]
        m = mask_2d[:, ci] == 1
        return v[m & np.isfinite(v)]

    pres_v = _obs_vals("pressure")
    rh_v = _obs_vals("relative_humidity")
    temp_v = _obs_vals("temperature")
    rain_v = _obs_vals("rainfall")

    wd_col = np.where(mask_2d[:, idx_map["wind_direction"]] == 1, phys_2d[:, idx_map["wind_direction"]], np.nan)
    ws_col = np.where(mask_2d[:, idx_map["wind_speed"]] == 1, phys_2d[:, idx_map["wind_speed"]], np.nan)
    wind_stats = compute_circular_wind_stats(wd_col, ws_col, thresholds=thresholds)

    mean_temp = float(np.mean(temp_v)) if temp_v.size > 0 else None
    min_temp = float(np.min(temp_v)) if temp_v.size > 0 else None
    max_temp = float(np.max(temp_v)) if temp_v.size > 0 else None

    mean_rh = float(np.mean(rh_v)) if rh_v.size > 0 else None
    min_rh = float(np.min(rh_v)) if rh_v.size > 0 else None
    max_rh = float(np.max(rh_v)) if rh_v.size > 0 else None

    mean_pres = float(np.mean(pres_v)) if pres_v.size > 0 else None
    rain_tot = float(np.sum(rain_v)) if rain_v.size > 0 else None
    rain_max = float(np.max(rain_v)) if rain_v.size > 0 else None

    temp_desc = describe_temperature(mean_temp, thresholds=thresholds)
    rh_desc = describe_humidity(mean_rh, thresholds=thresholds)
    rain_desc = describe_rainfall(rain_tot, rain_max, thresholds=thresholds)
    ws_desc, wd_desc, regime = describe_wind(
        wind_stats["mean_wind_speed_ms"],
        wind_stats["mean_wind_dir_deg"],
        resultant_length=wind_stats["resultant_length"],
        thresholds=thresholds,
    )

    any_obs = any(arr.size > 0 for arr in (pres_v, rh_v, temp_v, rain_v)) or wind_stats["available"]
    return {
        "available": bool(any_obs),
        "status": "observed" if any_obs else "completely_missing",
        "mean_temp_c": round(mean_temp, 1) if mean_temp is not None else None,
        "min_temp_c": round(min_temp, 1) if min_temp is not None else None,
        "max_temp_c": round(max_temp, 1) if max_temp is not None else None,
        "temp_observed_hours": int(temp_v.size),
        "temp_descriptor": temp_desc,
        "mean_rh_pct": round(mean_rh, 1) if mean_rh is not None else None,
        "min_rh_pct": round(min_rh, 1) if min_rh is not None else None,
        "max_rh_pct": round(max_rh, 1) if max_rh is not None else None,
        "rh_observed_hours": int(rh_v.size),
        "rh_descriptor": rh_desc,
        "mean_pressure_hpa": round(mean_pres, 1) if mean_pres is not None else None,
        "pressure_observed_hours": int(pres_v.size),
        "rain_total_mm": round(rain_tot, 2) if rain_tot is not None else None,
        "rain_max_hourly_mm": round(rain_max, 2) if rain_max is not None else None,
        "rain_observed_hours": int(rain_v.size),
        "rain_accumulation_semantics": "preceding_hour_t_minus_1h_to_t",
        "rain_descriptor": rain_desc,
        "mean_wind_speed_ms": round(wind_stats["mean_wind_speed_ms"], 2)
        if wind_stats["mean_wind_speed_ms"] is not None
        else None,
        "wind_speed_unit": "m/s",
        "mean_wind_dir_deg": round(wind_stats["mean_wind_dir_deg"], 1)
        if wind_stats["mean_wind_dir_deg"] is not None
        else None,
        "wind_vector_weighted_dir_deg": round(wind_stats["vector_weighted_dir_deg"], 1)
        if wind_stats["vector_weighted_dir_deg"] is not None
        else None,
        "wind_resultant_length": round(wind_stats["resultant_length"], 4)
        if wind_stats["resultant_length"] is not None
        else None,
        "wind_circular_variance": round(wind_stats["circular_variance"], 4)
        if wind_stats["circular_variance"] is not None
        else None,
        "wind_observed_direction_hours": wind_stats["observed_direction_hours"],
        "wind_observed_speed_hours": wind_stats["observed_speed_hours"],
        "is_wind_calm": wind_stats["is_calm"],
        "is_wind_direction_ambiguous": wind_stats["is_direction_ambiguous"],
        "wind_ambiguity_reason": wind_stats["ambiguity_reason"],
        "wind_direction_convention": wind_stats["direction_convention"],
        "wind_speed_descriptor": ws_desc,
        "wind_direction_descriptor": wd_desc,
        "synoptic_regime": regime,
    }


def _extract_traffic_context_from_visible(
    phys_2d: np.ndarray,
    mask_2d: np.ndarray,
    idx_map: Mapping[str, int],
    *,
    config_id: str,
    thresholds: MeteorologicalThresholds,
) -> Dict[str, Any]:
    if "traffic_speed" not in idx_map or "traffic_congestion" not in idx_map:
        return {
            "available": False,
            "status": f"excluded_by_configuration_{config_id}",
            "is_harbour_tunnel_proxy": False,
            "proxy_scope_note": f"Traffic features excluded in configuration '{config_id}'.",
            "mean_speed_kmh": None,
            "mean_congestion_index": None,
            "observed_speed_hours": 0,
            "observed_congestion_hours": 0,
            "traffic_speed_descriptor": "unavailable",
            "traffic_congestion_descriptor": "unavailable",
        }

    si = idx_map["traffic_speed"]
    ci = idx_map["traffic_congestion"]
    spd_v = phys_2d[:, si][(mask_2d[:, si] == 1) & np.isfinite(phys_2d[:, si])]
    cng_v = phys_2d[:, ci][(mask_2d[:, ci] == 1) & np.isfinite(phys_2d[:, ci])]

    mean_spd = float(np.mean(spd_v)) if spd_v.size > 0 else None
    mean_cng = float(np.mean(cng_v)) if cng_v.size > 0 else None
    spd_cat, cng_cat = describe_traffic(mean_spd, mean_cng, thresholds=thresholds)

    avail = spd_v.size > 0 or cng_v.size > 0
    if not avail:
        status = (
            "unavailable_outside_10km_harbour_proxy_radius"
            if config_id == "hk-c-local-mask-v1"
            else "unavailable_in_window"
        )
    else:
        status = "observed_harbour_tunnel_proxy"

    return {
        "available": bool(avail),
        "status": status,
        "is_harbour_tunnel_proxy": True,
        "proxy_scope_note": (
            "Regional 6-link Cross-Harbour/Eastern/Western tunnel IDW proxy; "
            "not verified station-local street traffic intensity."
        ),
        "mean_speed_kmh": round(mean_spd, 1) if mean_spd is not None else None,
        "mean_congestion_index": round(mean_cng, 2) if mean_cng is not None else None,
        "observed_speed_hours": int(spd_v.size),
        "observed_congestion_hours": int(cng_v.size),
        "traffic_speed_descriptor": spd_cat,
        "traffic_congestion_descriptor": cng_cat,
    }


def extract_window_features(
    window_data: np.ndarray,
    mask_data: np.ndarray,
    metadata: Mapping[str, Any],
    eval_mask: Optional[np.ndarray] = None,
    *,
    config_id: Optional[str] = None,
    representation: str = "model_visible_physical",
    normalization_mode: Optional[str] = None,
    normalizer: Optional[FeatureNormalizer] = None,
    physical_units: Optional[Mapping[str, str]] = None,
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> Dict[str, Any]:
    """Extract structured leakage-safe environmental context from one station 24h window `(T, C)`.

    Enforces:
    - Default configuration `hk-b` (`11` channels) when `config_id` is `None`.
    - Hard mask wipe (`phys[effective_mask == 0] = np.nan`) BEFORE computing any statistics so
      hidden ground truth at `effective_mask == 0` can never influence any feature or summary.
    - Explicit physical-unit and representation checks (`normalized` inputs undergo verified
      denormalization including `log1p` rainfall reversal before physical interpretation).
    """
    w_raw = np.asarray(window_data)
    m_raw = np.asarray(mask_data)
    if w_raw.ndim != 2 or m_raw.ndim != 2:
        raise ValueError(f"Expected 2D (T, C) arrays, got window {w_raw.shape} and mask {m_raw.shape}")

    cfg: FeatureConfiguration = resolve_configuration(config_id)
    effective_mask_in = np.asarray(eval_mask) if eval_mask is not None else m_raw
    if effective_mask_in.shape != w_raw.shape:
        raise ValueError(
            f"Mask shape {effective_mask_in.shape} does not match window_data shape {w_raw.shape}."
        )

    # Combine natural mask and eval_mask conservatively (`1` = visible to model)
    combined_visible_mask = ((m_raw > 0) & (effective_mask_in > 0)).astype(np.uint8)

    # Pre-mask hidden entries to NaN if representation is physical so NaNs inside mask==0 never trip mask==1 check
    if representation in ("model_visible_physical", "transformed_physical"):
        w_input = np.where(combined_visible_mask == 1, w_raw.astype(np.float32), np.nan)
    else:
        w_input = w_raw

    phys_2d, clean_mask, resolved_units = resolve_model_visible_physical_array(
        w_input,
        combined_visible_mask,
        config=cfg,
        representation=representation,
        normalization_mode=normalization_mode,
        normalizer=normalizer,
        physical_units=physical_units,
    )

    t_len = phys_2d.shape[0]
    idx_map = {name: i for i, name in enumerate(cfg.feature_names)}

    # 1. Verified Temporal & Seasonal Context (Asia/Hong_Kong)
    temporal_ctx = extract_temporal_context(metadata, window_hours=t_len)

    # 2. Spatial Context (static station identity only — zero target leakage)
    if "station_id" not in metadata or metadata["station_id"] is None:
        raise ValueError("Window metadata must specify explicit 'station_id'.")
    station_id = int(metadata["station_id"])
    spatial_ctx: Dict[str, Any] = {
        "station_id": station_id,
        "station_code": str(metadata.get("station_code", "")),
        "station_name": str(metadata.get("station_name", f"Station {station_id}")),
        "station_type": str(metadata.get("station_type", "General")),
        "district": str(metadata.get("district", "Hong Kong")),
    }
    if "latitude" in metadata and metadata["latitude"] is not None:
        spatial_ctx["latitude"] = round(float(metadata["latitude"]), 5)
    if "longitude" in metadata and metadata["longitude"] is not None:
        spatial_ctx["longitude"] = round(float(metadata["longitude"]), 5)
    if "sampling_height_m" in metadata and metadata["sampling_height_m"] is not None:
        spatial_ctx["sampling_height_m"] = round(float(metadata["sampling_height_m"]), 1)

    # 3. Configuration-aware Meteorological Context
    met_ctx = _extract_met_context_from_visible(
        phys_2d,
        clean_mask,
        idx_map,
        config_id=cfg.config_id,
        thresholds=thresholds,
    )

    # 4. Configuration-aware Traffic Proxy Context
    traffic_ctx = _extract_traffic_context_from_visible(
        phys_2d,
        clean_mask,
        idx_map,
        config_id=cfg.config_id,
        thresholds=thresholds,
    )

    # 5. Model-Visible Missingness Context
    missingness_ctx = describe_missingness(
        clean_mask,
        pollutant_indices=cfg.target_indices,
        feature_names=cfg.feature_names,
    )

    # 6. Strictly Observed-Only Pollutant Summary (derived purely from phys_2d where clean_mask == 1)
    obs_aq_summary: Dict[str, Any] = {}
    for ch_name, col_idx in zip(cfg.target_pollutant_names, cfg.target_indices):
        col_mask = clean_mask[:, col_idx] == 1
        obs_vals = phys_2d[:, col_idx][col_mask]
        n_obs = int(obs_vals.size)
        if n_obs > 0:
            obs_aq_summary[ch_name] = {
                "observed_hours": n_obs,
                "unit": resolved_units[ch_name],
                "min_observed": round(float(np.min(obs_vals)), 1),
                "mean_observed": round(float(np.mean(obs_vals)), 1),
                "max_observed": round(float(np.max(obs_vals)), 1),
                "std_observed": round(float(np.std(obs_vals, ddof=0)), 1) if n_obs > 1 else 0.0,
            }
        else:
            obs_aq_summary[ch_name] = {
                "observed_hours": 0,
                "unit": resolved_units[ch_name],
                "status": "completely unobserved",
            }

    return {
        "schema_version": CONTEXT_SCHEMA_VERSION,
        "extractor_version": CONTEXT_EXTRACTOR_VERSION,
        "config_id": cfg.config_id,
        "applied_transformations": list(cfg.applied_transformations),
        "feature_names": list(cfg.feature_names),
        "physical_units": resolved_units,
        "source_representation": representation,
        "temporal": temporal_ctx,
        "spatial": spatial_ctx,
        "meteorological": met_ctx,
        "traffic": traffic_ctx,
        "missingness": missingness_ctx,
        "observed_air_quality": obs_aq_summary,
    }


def extract_synchronized_sample_context(
    safe_input: SafeSynchronizedContextInput,
    *,
    batch_index: Optional[int] = None,
    thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
) -> Dict[str, Any]:
    """Extract station-aligned contexts and leakage-safe regional summary for `[16, 24, C]` (Step H)."""
    if safe_input.is_batched:
        if batch_index is None:
            raise ValueError("safe_input is batched; specify batch_index or iterate over batch items.")
        phys_3d = safe_input.x_physical_visible[int(batch_index)]
        mask_3d = safe_input.model_observation_mask[int(batch_index)]
        w_start = safe_input.window_starts[int(batch_index)]
        w_end = safe_input.window_ends[int(batch_index)]
    else:
        phys_3d = safe_input.x_physical_visible
        mask_3d = safe_input.model_observation_mask
        w_start = safe_input.window_starts[0]
        w_end = safe_input.window_ends[0]

    station_contexts: List[Dict[str, Any]] = []
    completely_unobserved_stations: List[int] = []
    total_missing_cells = 0
    total_target_cells = 0

    for s_pos, sid in enumerate(safe_input.station_ids):
        st_meta = dict(safe_input.station_metadata_by_id[sid])
        st_meta["station_id"] = int(sid)
        st_meta["start_timestamp"] = w_start
        if w_end is not None:
            st_meta["end_timestamp"] = w_end

        ctx_s = extract_window_features(
            window_data=phys_3d[s_pos],
            mask_data=mask_3d[s_pos],
            metadata=st_meta,
            config_id=safe_input.config_id,
            representation="model_visible_physical",
            physical_units=safe_input.physical_units,
            thresholds=thresholds,
        )
        station_contexts.append(ctx_s)
        m_info = ctx_s["missingness"]
        total_missing_cells += int(m_info["missing_cells"])
        total_target_cells += int(m_info["total_cells"])
        if m_info["is_complete_window_unobserved"]:
            completely_unobserved_stations.append(int(sid))

    # Leakage-safe network-wide regional summary computed strictly over model_observation_mask == 1
    cfg = resolve_configuration(safe_input.config_id)
    idx_map = {name: i for i, name in enumerate(cfg.feature_names)}
    regional_met = _extract_met_context_from_visible(
        phys_3d.reshape(-1, phys_3d.shape[-1]),
        mask_3d.reshape(-1, mask_3d.shape[-1]),
        idx_map,
        config_id=cfg.config_id,
        thresholds=thresholds,
    )

    network_missing_pct = (
        round((total_missing_cells / total_target_cells) * 100.0, 2) if total_target_cells > 0 else 0.0
    )

    return {
        "schema_version": CONTEXT_SCHEMA_VERSION,
        "extractor_version": CONTEXT_EXTRACTOR_VERSION,
        "granularity": "synchronized_sample",
        "config_id": safe_input.config_id,
        "applied_transformations": list(safe_input.applied_transformations),
        "station_ids": list(safe_input.station_ids),
        "num_stations": len(safe_input.station_ids),
        "temporal": station_contexts[0]["temporal"],
        "stations": station_contexts,
        "regional_summary": {
            "total_stations": len(safe_input.station_ids),
            "completely_unobserved_station_ids": completely_unobserved_stations,
            "completely_unobserved_station_count": len(completely_unobserved_stations),
            "network_missing_target_cells": total_missing_cells,
            "network_total_target_cells": total_target_cells,
            "network_missing_target_pct": network_missing_pct,
            "regional_meteorological": regional_met,
        },
    }
