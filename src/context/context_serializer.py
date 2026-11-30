"""Deterministic, versioned context serialization for Small Language Model conditioning.

Implements Step I of Phase 4B-R.5:
- Fixed field ordering, explicit configuration & template identifiers, canonical physical
  units (`degC`, `%`, `hPa`, `mm` preceding-hour accumulation, `m/s` wind speed, `deg`
  coming-from azimuth), and explicit representation of excluded or unavailable features.
- Neutral, evidence-bound scientific language free of invented causal attributions.
- Supports `narrative` (primary), `key_value` (compact ablation), and `json` formats across
  both station-window contexts and 16-station synchronized contexts.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping

from src.context.contract import CONTEXT_SCHEMA_VERSION, CONTEXT_TEMPLATE_VERSION


MAX_SERIALIZED_CHARS = 2048


def _format_meteorology_narrative(met: Mapping[str, Any], config_id: str) -> str:
    status = str(met.get("status", ""))
    if not met.get("available", True):
        if status.startswith("excluded_by_configuration"):
            return f"Meteorology: Excluded in configuration {config_id}."
        return "Meteorology: Observations unavailable across this 24-hour window."

    parts: List[str] = []
    if met.get("mean_temp_c") is not None:
        parts.append(
            f"{str(met['temp_descriptor']).capitalize()} temperature "
            f"(mean {met['mean_temp_c']:.1f}°C, min {met['min_temp_c']:.1f}°C, max {met['max_temp_c']:.1f}°C)"
        )
    else:
        parts.append("Temperature unavailable")

    if met.get("mean_rh_pct") is not None:
        parts.append(f"{met['rh_descriptor']} relative humidity (mean {met['mean_rh_pct']:.0f}%)")
    else:
        parts.append("relative humidity unavailable")

    if met.get("mean_pressure_hpa") is not None:
        parts.append(f"surface pressure {met['mean_pressure_hpa']:.1f} hPa")
    else:
        parts.append("surface pressure unavailable")

    thermo_str = "; ".join(parts) + "."

    rain_tot = met.get("rain_total_mm")
    rain_max = met.get("rain_max_hourly_mm")
    if rain_tot is None or rain_max is None:
        rain_str = "Preceding-hour accumulated rainfall: unavailable."
    elif rain_tot >= 0.1:
        rain_str = (
            f"Preceding-hour accumulated rainfall: {met['rain_descriptor']} "
            f"({rain_tot:.1f} mm 24h total, max hourly {rain_max:.1f} mm/h)."
        )
    else:
        rain_str = "Preceding-hour accumulated rainfall: no measurable rain (0.0 mm 24h total)."

    ws = met.get("mean_wind_speed_ms")
    wd = met.get("mean_wind_dir_deg")
    r_len = met.get("wind_resultant_length")
    ws_desc = met.get("wind_speed_descriptor", "unavailable")
    wd_desc = met.get("wind_direction_descriptor", "unavailable")
    regime = met.get("synoptic_regime", "unavailable")
    ambig = bool(met.get("is_wind_direction_ambiguous", False))

    if ws is None and wd is None:
        wind_str = "Wind: observations unavailable."
    else:
        sp_txt = f"{ws_desc} ({ws:.1f} m/s)" if ws is not None else "speed unavailable"
        if ambig or wd is None or wd_desc in ("variable", "calm / variable", "unavailable"):
            r_txt = f", R={r_len:.2f}" if r_len is not None else ""
            wind_str = f"Wind: {sp_txt}, direction {wd_desc}{r_txt}; regime: {regime}."
        else:
            r_txt = f", R={r_len:.2f}" if r_len is not None else ""
            wind_str = (
                f"Wind: {sp_txt} coming from {wd_desc} ({wd:.0f}°{r_txt}); "
                f"directional regime: {regime}."
            )

    return f"Meteorology: {thermo_str} {rain_str} {wind_str}"


def _format_traffic_narrative(traf: Mapping[str, Any], config_id: str) -> str:
    status = str(traf.get("status", ""))
    if not traf.get("available", False):
        if status.startswith("excluded_by_configuration"):
            return f"Traffic Proxy: Excluded in configuration {config_id}."
        if status == "unavailable_outside_10km_harbour_proxy_radius":
            return (
                "Traffic Proxy: Unavailable at this station "
                "(>10 km outside 6-link harbour-tunnel proxy radius)."
            )
        return "Traffic Proxy: Observations unavailable in this 24-hour window."

    spd = traf.get("mean_speed_kmh")
    cng = traf.get("mean_congestion_index")
    spd_txt = (
        f"{traf['traffic_speed_descriptor']} (mean {spd:.1f} km/h)"
        if spd is not None
        else "speed unavailable"
    )
    cng_txt = (
        f"{traf['traffic_congestion_descriptor']} (saturation index {cng:.2f})"
        if cng is not None
        else "saturation unavailable"
    )
    return f"Traffic Proxy (6-link harbour-tunnel IDW proxy, non-local): {spd_txt}, {cng_txt}."


def serialize_to_narrative(
    context: Mapping[str, Any],
    include_observed_aq: bool = False,
    *,
    template_version: str = CONTEXT_TEMPLATE_VERSION,
) -> str:
    """Format structured station-window context into a deterministic scientific prompt."""
    config_id = str(context.get("config_id", "hk-b"))
    schema_ver = str(context.get("schema_version", CONTEXT_SCHEMA_VERSION))
    temp = context["temporal"]
    spat = context["spatial"]
    met = context["meteorological"]
    traf = context["traffic"]
    miss = context["missingness"]

    end_ts = temp.get("end_timestamp")
    interval_str = f"{temp['start_timestamp']} to {end_ts}" if end_ts else str(temp["start_timestamp"])
    tz_str = temp.get("timezone", "Asia/Hong_Kong")
    dow_str = f", {temp['day_of_week']}" if "day_of_week" in temp else ""
    boundary_notes: List[str] = []
    if temp.get("crosses_season_boundary"):
        boundary_notes.append(f"transitions to {temp['end_season']}")
    elif temp.get("crosses_month_boundary"):
        boundary_notes.append("crosses month boundary")
    bound_suffix = f"; {', '.join(boundary_notes)}" if boundary_notes else ""

    st_id_prefix = f"ID {spat['station_id']} - " if "station_id" in spat else ""
    lines = [
        "[ENVIRONMENTAL CONTEXT: HONG KONG]",
        f"Contract: config={config_id} | schema={schema_ver} | template={template_version}",
        f"Station: {st_id_prefix}{spat['station_name']} ({spat['station_type']} Station, {spat['district']} District)",
        (
            f"Temporal Window: {interval_str} {tz_str} "
            f"(Calendar Season: {str(temp['season']).capitalize()}, Start Hour: {int(temp['start_hour']):02d}:00{dow_str}{bound_suffix})"
        ),
        _format_meteorology_narrative(met, config_id),
        _format_traffic_narrative(traf, config_id),
    ]

    if int(miss["missing_cells"]) == 0:
        obs_c = miss.get("observed_cells", miss["total_cells"])
        miss_line = (
            f"Observational Status: Complete target observation ({obs_c}/{miss['total_cells']} cells observed, "
            "0.0% missing across 5 target pollutants)."
        )
    else:
        aff_list = [f"{ch} ({cnt}h missing)" for ch, cnt in miss["affected_pollutants"]]
        aff_str = ", ".join(aff_list) if aff_list else "none"
        miss_line = (
            f"Observational Status: {str(miss['severity']).capitalize()} target missingness "
            f"({miss['missing_cells']}/{miss['total_cells']} cells unobserved, {miss['missing_pct']:.1f}% missing; "
            f"pattern: {miss['pattern']}). Affected pollutants: {aff_str}."
        )
    lines.append(miss_line)

    if include_observed_aq and "observed_air_quality" in context:
        obs_items: List[str] = []
        for pol, stats in context["observed_air_quality"].items():
            n_obs = int(stats.get("observed_hours", 0))
            if n_obs > 0:
                obs_items.append(
                    f"{pol.upper()} mean {stats['mean_observed']:.1f} ug/m3 ({n_obs}h observed)"
                )
            else:
                obs_items.append(f"{pol.upper()} unobserved (0h)")
        if obs_items:
            lines.append(f"Observed Target Pollutants: {'; '.join(obs_items)}.")

    prompt = "\n".join(lines)
    if len(prompt) > MAX_SERIALIZED_CHARS:
        prompt = prompt[:MAX_SERIALIZED_CHARS]
    return prompt


def serialize_to_key_value(
    context: Mapping[str, Any],
    *,
    include_observed_aq: bool = False,
    template_version: str = CONTEXT_TEMPLATE_VERSION,
) -> str:
    """Format structured context into a deterministic, token-compact key-value layout."""
    config_id = str(context.get("config_id", "hk-b"))
    temp = context["temporal"]
    spat = context["spatial"]
    met = context["meteorological"]
    traf = context["traffic"]
    miss = context["missingness"]

    if met.get("available", True):
        t_str = f"{met['mean_temp_c']:.1f}C ({met['temp_descriptor']})" if met.get("mean_temp_c") is not None else "unavailable"
        rh_str = f"{met['mean_rh_pct']:.0f}% ({met['rh_descriptor']})" if met.get("mean_rh_pct") is not None else "unavailable"
        p_str = f"{met['mean_pressure_hpa']:.1f}hPa" if met.get("mean_pressure_hpa") is not None else "unavailable"
        r_str = f"{met['rain_total_mm']:.1f}mm ({met['rain_descriptor']})" if met.get("rain_total_mm") is not None else "unavailable"
        ws_val = met.get("mean_wind_speed_ms")
        wd_val = met.get("mean_wind_dir_deg")
        ws_s = f"{ws_val:.1f}m/s" if ws_val is not None else "unavailable"
        wd_s = (
            f"{met['wind_direction_descriptor']} ({wd_val:.0f}deg)"
            if (wd_val is not None and not met.get("is_wind_direction_ambiguous", False))
            else str(met.get("wind_direction_descriptor", "unavailable"))
        )
        met_line = f"MET: Temp {t_str} | RH {rh_str} | Pres {p_str} | Rain_prev1h {r_str} | Wind {ws_s} {wd_s} ({met['synoptic_regime']})"
    else:
        met_line = f"MET: unavailable ({met.get('status', 'unavailable')})"

    if traf.get("available", False):
        spd_s = f"{traf['mean_speed_kmh']:.1f} km/h" if traf.get("mean_speed_kmh") is not None else "unavailable"
        cng_s = f"{traf['mean_congestion_index']:.2f}" if traf.get("mean_congestion_index") is not None else "unavailable"
        traf_line = (
            f"TRAFFIC_PROXY_HARBOUR6: Speed {spd_s} ({traf['traffic_speed_descriptor']}) | "
            f"Congestion {cng_s} ({traf['traffic_congestion_descriptor']})"
        )
    else:
        traf_line = f"TRAFFIC_PROXY_HARBOUR6: unavailable ({traf.get('status', 'unavailable')})"

    lines = [
        f"CONFIG: {config_id} | TEMPLATE: {template_version}",
        f"STATION: ID={spat.get('station_id', 'NA')} | NAME={spat['station_name']} | TYPE={spat['station_type']} | DISTRICT={spat['district']}",
        f"TIME: {temp['start_timestamp']} | TZ={temp.get('timezone', 'Asia/Hong_Kong')} | SEASON={temp['season']} | HOUR={int(temp['start_hour']):02d}",
        met_line,
        traf_line,
        f"MISSINGNESS: {miss['missing_cells']}/{miss['total_cells']} ({miss['missing_pct']:.1f}%) | Pattern: {miss['pattern']}",
    ]

    if include_observed_aq and "observed_air_quality" in context:
        aq_parts = [
            f"{pol}={st['mean_observed']:.1f}ug/m3({st['observed_hours']}h)"
            if int(st.get("observed_hours", 0)) > 0
            else f"{pol}=unobserved"
            for pol, st in context["observed_air_quality"].items()
        ]
        lines.append("OBS_AQ: " + " | ".join(aq_parts))

    return "\n".join(lines)


def serialize_to_json(context: Mapping[str, Any]) -> str:
    """Serialize structured context to deterministic sorted-key JSON."""
    return json.dumps(context, indent=2, sort_keys=True)


def serialize_context(
    context: Mapping[str, Any],
    format_type: str = "narrative",
    include_observed_aq: bool = False,
) -> str:
    """Universal dispatcher for station-window context serialization."""
    fmt = str(format_type).lower().strip()
    if fmt in ("narrative", "text", "prompt"):
        return serialize_to_narrative(context, include_observed_aq=include_observed_aq)
    if fmt in ("key_value", "kv", "dense"):
        return serialize_to_key_value(context, include_observed_aq=include_observed_aq)
    if fmt in ("json", "dict"):
        return serialize_to_json(context)
    raise ValueError(
        f"Unknown serialization format '{format_type}'. Expected 'narrative', 'key_value', or 'json'."
    )


def serialize_synchronized_context(
    sync_context: Mapping[str, Any],
    format_type: str = "narrative",
    include_observed_aq: bool = False,
) -> List[str]:
    """Serialize all 16 station contexts in canonical `station_ids` order."""
    if "stations" not in sync_context:
        raise KeyError("Expected synchronized context dictionary containing 'stations'.")
    return [
        serialize_context(st_ctx, format_type=format_type, include_observed_aq=include_observed_aq)
        for st_ctx in sync_context["stations"]
    ]


def serialize_regional_summary(
    sync_context: Mapping[str, Any],
    format_type: str = "narrative",
    *,
    template_version: str = CONTEXT_TEMPLATE_VERSION,
) -> str:
    """Serialize network-level regional summary for one synchronized 16-station sample."""
    fmt = str(format_type).lower().strip()
    if fmt in ("json", "dict"):
        return json.dumps(
            {
                "config_id": sync_context["config_id"],
                "station_ids": sync_context["station_ids"],
                "temporal": sync_context["temporal"],
                "regional_summary": sync_context["regional_summary"],
            },
            indent=2,
            sort_keys=True,
        )

    reg = sync_context["regional_summary"]
    temp = sync_context["temporal"]
    cfg_id = sync_context["config_id"]
    met_line = _format_meteorology_narrative(reg["regional_meteorological"], cfg_id)

    if fmt in ("key_value", "kv", "dense"):
        return "\n".join([
            f"CONFIG: {cfg_id} | GRANULARITY: synchronized_regional | TEMPLATE: {template_version}",
            f"TIME: {temp['start_timestamp']} | TZ={temp.get('timezone', 'Asia/Hong_Kong')} | SEASON={temp['season']}",
            f"NETWORK_STATIONS: {reg['total_stations']} | UNOBSERVED_STATIONS: {reg['completely_unobserved_station_count']}",
            f"NETWORK_MISSINGNESS: {reg['network_missing_target_cells']}/{reg['network_total_target_cells']} ({reg['network_missing_target_pct']:.1f}%)",
            met_line,
        ])

    return "\n".join([
        "[ENVIRONMENTAL CONTEXT: HONG KONG REGIONAL NETWORK]",
        f"Contract: config={cfg_id} | granularity=synchronized_regional | template={template_version}",
        f"Temporal Window: {temp['start_timestamp']} to {temp['end_timestamp']} {temp.get('timezone', 'Asia/Hong_Kong')} (Calendar Season: {str(temp['season']).capitalize()})",
        met_line,
        (
            f"Network Observational Status: {reg['total_stations']} stations synchronized; "
            f"{reg['network_missing_target_cells']}/{reg['network_total_target_cells']} target cells unobserved "
            f"({reg['network_missing_target_pct']:.1f}% missing; {reg['completely_unobserved_station_count']} completely unobserved stations)."
        ),
    ])
