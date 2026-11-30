"""Read-only scientific dataset investigation engine for Phase 4B-R.4A.

Computes verified statistics, empirical hypothesis tests, and publication-ready
figures across Issues S01-S10 and Feature Configurations A/B/C without mutating
any repository source file, test file, or frozen/interim/raw dataset artifact.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


PROJECT_ROOT = Path(__file__).resolve().parents[5]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
INTERIM_DIR = PROJECT_ROOT / "data" / "interim"
FINAL_PKG_DIR = PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0"
ANALYSIS_DIR = Path(__file__).resolve().parent
FIGURES_DIR = ANALYSIS_DIR / "figures"

CANONICAL_CHANNELS = [
    "pm25",
    "pm10",
    "no2",
    "so2",
    "o3",
    "pressure",
    "relative_humidity",
    "temperature",
    "rainfall",
    "wind_direction",
    "wind_speed",
    "traffic_speed",
    "traffic_congestion",
]
POLLUTANT_CHANNELS = CANONICAL_CHANNELS[:5]
MET_CHANNELS = CANONICAL_CHANNELS[5:11]
TRAFFIC_CHANNELS = CANONICAL_CHANNELS[11:13]


def circular_mean_deg(angles_deg: np.ndarray) -> float:
    """Compute circular mean angle in [0, 360) degrees."""
    valid = angles_deg[~np.isnan(angles_deg)]
    if len(valid) == 0:
        return float("nan")
    rad = np.radians(valid)
    s = float(np.mean(np.sin(rad)))
    c = float(np.mean(np.cos(rad)))
    return float(np.degrees(np.arctan2(s, c)) % 360.0)


def angular_diff_deg(a: float, b: float) -> float:
    """Smallest signed magnitude difference between two bearings in degrees."""
    diff = (a - b + 180.0) % 360.0 - 180.0
    return abs(float(diff))


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers using WGS-84 mean radius 6371 km."""
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    return 6371.0 * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_frozen_splits(
    meta_df: pd.DataFrame,
) -> Tuple[Dict[str, Dict[str, np.ndarray]], pd.DataFrame]:
    """Load X and M_natural NPZ tensors and deduplicate into unique split station-hours."""
    splits: Dict[str, Dict[str, np.ndarray]] = {}
    unique_parts: List[pd.DataFrame] = []
    meta_idx = meta_df.set_index("window_id")

    file_map = {
        "train": ("train/X_train.npz", "train/M_natural_train.npz"),
        "val": ("validation/X_val.npz", "validation/M_natural_val.npz"),
        "test": ("test/X_test.npz", "test/M_natural_test.npz"),
    }
    for split, (x_rel, m_rel) in file_map.items():
        x_npz = np.load(FINAL_PKG_DIR / x_rel)
        m_npz = np.load(FINAL_PKG_DIR / m_rel)
        X = x_npz["X"]
        M = m_npz["M_natural"]
        wids = x_npz["window_id"]
        sids = x_npz["station_id"]
        splits[split] = {"X": X, "M": M, "window_id": wids, "station_id": sids}

        starts = pd.to_datetime(meta_idx.loc[wids, "start_timestamp"].values)
        st_arr = np.repeat(sids, 24)
        offsets = np.tile(np.arange(24), len(wids))
        ts_arr = np.repeat(starts.values.astype("datetime64[h]"), 24) + offsets.astype("timedelta64[h]")

        cols: Dict[str, Any] = {"station_id": st_arr, "timestamp": ts_arr, "split": split}
        for ci, cname in enumerate(CANONICAL_CHANNELS):
            cols[cname] = X[:, :, ci].ravel()
        df_s = pd.DataFrame(cols).drop_duplicates(["station_id", "timestamp"])
        unique_parts.append(df_s)

    df_unique = (
        pd.concat(unique_parts, ignore_index=True)
        .sort_values(["station_id", "timestamp"])
        .reset_index(drop=True)
    )
    return splits, df_unique


def analyze_traffic_spatial_and_doubling(
    df_unique: pd.DataFrame,
    splits: Dict[str, Dict[str, np.ndarray]],
    df_stations_all: pd.DataFrame,
) -> Dict[str, Any]:
    """Investigate S01 (6/632 links), S02 (>111 km/h month-end doubling), and S03 (Global vs Local IDW)."""
    df_links = pd.read_csv(RAW_DIR / "traffic" / "traffic-speed-info.csv")
    df_links["mid_lat"] = (df_links["start_node_latitude"] + df_links["end_node_latitude"]) / 2.0
    df_links["mid_lon"] = (df_links["start_node_longitude"] + df_links["end_node_longitude"]) / 2.0

    st_16 = (
        df_stations_all[df_stations_all["in_ctdi_study"].astype(str).str.lower() == "true"]
        .sort_values("station_id")
        .reset_index(drop=True)
    )

    prox_rows = []
    weight_rows = []
    for _, st in st_16.iterrows():
        sid = int(st["station_id"])
        dists = np.array(
            [haversine_km(st["latitude"], st["longitude"], ln["mid_lat"], ln["mid_lon"]) for _, ln in df_links.iterrows()],
            dtype=np.float64,
        )
        raw_w = 1.0 / (dists ** 2)
        global_w = raw_w / raw_w.sum()
        local_mask = dists <= 10.0
        local_w = (raw_w * local_mask) / (raw_w * local_mask).sum() if local_mask.any() else np.zeros_like(raw_w)

        min_idx = int(np.argmin(dists))
        min_d = float(dists[min_idx])
        flag = "HIGH_URBAN" if min_d <= 5.0 else ("MODERATE_SUBURBAN" if min_d <= 10.0 else "REMOTE_BACKGROUND")
        prox_rows.append({
            "station_id": sid,
            "station_code": st["station_code"],
            "station_name": st["display_name"],
            "station_type": st["station_type"],
            "nearest_link_id": str(df_links.iloc[min_idx]["link_id"]),
            "nearest_link_km": round(min_d, 3),
            "farthest_harbour_link_km": round(float(dists.max()), 3),
            "links_within_5km": int((dists <= 5.0).sum()),
            "links_within_10km": int(local_mask.sum()),
            "max_global_weight": round(float(global_w.max()), 4),
            "top2_weight_sum": round(float(np.sort(global_w)[-2:].sum()), 4),
            "spatial_confidence": flag,
        })
        for li, (_, ln) in enumerate(df_links.iterrows()):
            weight_rows.append({
                "station_id": sid,
                "station_code": st["station_code"],
                "link_id": ln["link_id"],
                "distance_km": round(float(dists[li]), 4),
                "idw_weight_global": round(float(global_w[li]), 6),
                "idw_weight_local": round(float(local_w[li]), 6),
            })

    df_prox = pd.DataFrame(prox_rows).sort_values("nearest_link_km").reset_index(drop=True)
    df_weights = pd.DataFrame(weight_rows)

    # S02 Anomaly forensics on unique station-hours
    doubled_ts = sorted(df_unique.loc[df_unique["traffic_speed"] > 111.0, "timestamp"].unique())
    is_doubled = df_unique["timestamp"].isin(doubled_ts)
    n_valid = int(df_unique["traffic_speed"].notna().sum())
    n_nan = int(df_unique["traffic_speed"].isna().sum())

    # Count >111 and doubled across unique hours AND across windows
    win_gt_111 = {}
    for sp, d in splits.items():
        spd_arr = d["X"][:, :, 11]
        cng_arr = d["X"][:, :, 12]
        win_gt_111[sp] = {
            "cells_gt_111": int((spd_arr > 111.0).sum()),
            "windows_with_gt_111": int((spd_arr > 111.0).any(axis=1).sum()),
            "speed_min": round(float(np.nanmin(spd_arr)), 4),
            "speed_max": round(float(np.nanmax(spd_arr)), 4),
            "cong_min": round(float(np.nanmin(cng_arr)), 4),
            "cong_max": round(float(np.nanmax(cng_arr)), 4),
        }

    affected_df = df_unique[is_doubled]
    clean_df = df_unique[~is_doubled & df_unique["traffic_speed"].notna()]
    halved_speed = np.where(is_doubled, df_unique["traffic_speed"] / 2.0, df_unique["traffic_speed"])
    halved_cong = np.where(is_doubled, df_unique["traffic_congestion"] / 2.0, df_unique["traffic_congestion"])

    # Inter-station correlations (cleaned of 36 doubled hours)
    df_clean_all = df_unique.copy()
    df_clean_all.loc[is_doubled, ["traffic_speed", "traffic_congestion"]] = np.nan
    piv_spd = df_clean_all.pivot(index="timestamp", columns="station_id", values="traffic_speed")
    piv_cng = df_clean_all.pivot(index="timestamp", columns="station_id", values="traffic_congestion")
    corr_spd = piv_spd.corr()
    corr_cng = piv_cng.corr()
    tri_idx = np.triu_indices(16, 1)
    pair_r_spd = corr_spd.values[tri_idx]
    pair_r_cng = corr_cng.values[tri_idx]

    # Pollutant vs traffic correlation by station type
    st_type_map = st_16.set_index("station_id")["station_type"].to_dict()
    df_clean_all["station_type"] = df_clean_all["station_id"].map(st_type_map)
    no2_spd_corr_by_station = (
        df_clean_all.groupby("station_id")
        .apply(lambda g: g["no2"].corr(g["traffic_speed"]), include_groups=False)
        .round(4)
        .to_dict()
    )
    no2_cng_corr_by_station = (
        df_clean_all.groupby("station_id")
        .apply(lambda g: g["no2"].corr(g["traffic_congestion"]), include_groups=False)
        .round(4)
        .to_dict()
    )

    doubled_ts_summary = (
        affected_df.groupby("timestamp")
        .agg(
            split=("split", "first"),
            n_stations=("station_id", "count"),
            min_speed=("traffic_speed", "min"),
            max_speed=("traffic_speed", "max"),
            n_gt_111=("traffic_speed", lambda s: int((s > 111.0).sum())),
            min_cong=("traffic_congestion", "min"),
            max_cong=("traffic_congestion", "max"),
        )
        .reset_index()
    )
    doubled_ts_summary["timestamp"] = doubled_ts_summary["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")

    return {
        "prox_df": df_prox,
        "weights_df": df_weights,
        "corr_spd_matrix": corr_spd,
        "corr_cng_matrix": corr_cng,
        "doubled_summary_df": doubled_ts_summary,
        "s01_s03": {
            "georeferenced_links": 6,
            "total_links_union": 632,
            "unreferenced_links": 626,
            "unreferenced_pct": round(626 / 632 * 100.0, 2),
            "stations_within_5km": int((df_prox["links_within_5km"] > 0).sum()),
            "stations_5_to_10km": int(((df_prox["links_within_5km"] == 0) & (df_prox["links_within_10km"] > 0)).sum()),
            "stations_beyond_10km": int((df_prox["links_within_10km"] == 0).sum()),
            "tap_mun_nearest_km": float(df_prox.loc[df_prox["station_id"] == 76, "nearest_link_km"].iloc[0]),
            "interstation_speed_corr_min": round(float(pair_r_spd.min()), 4),
            "interstation_speed_corr_median": round(float(np.median(pair_r_spd)), 4),
            "interstation_speed_corr_mean": round(float(pair_r_spd.mean()), 4),
            "interstation_cong_corr_min": round(float(pair_r_cng.min()), 4),
            "interstation_cong_corr_median": round(float(np.median(pair_r_cng)), 4),
            "interstation_cong_corr_mean": round(float(pair_r_cng.mean()), 4),
            "tap_mun_vs_cb_speed_corr": round(float(corr_spd.loc[76, 71]), 4),
            "tap_mun_vs_tko_speed_corr": round(float(corr_spd.loc[76, 83]), 4),
            "no2_vs_traffic_speed_corr_by_station": no2_spd_corr_by_station,
            "no2_vs_traffic_cong_corr_by_station": no2_cng_corr_by_station,
        },
        "s02": {
            "unique_split_station_hours": int(len(df_unique)),
            "unique_valid_traffic_hours": n_valid,
            "unique_missing_traffic_hours": n_nan,
            "doubled_timestamps_count": len(doubled_ts),
            "doubled_month_end_23h_count": int(sum(1 for t in doubled_ts if t.hour == 23)),
            "doubled_other_timestamps": [t.strftime("%Y-%m-%d %H:%M:%S") for t in doubled_ts if t.hour != 23],
            "total_doubled_station_hours": int(is_doubled.sum()),
            "unique_station_hours_gt_111": int((df_unique["traffic_speed"] > 111.0).sum()),
            "doubled_but_le_111": int((is_doubled & (df_unique["traffic_speed"] <= 111.0)).sum()),
            "pct_of_valid_hours_doubled": round(float(is_doubled.sum()) / n_valid * 100.0, 4),
            "pct_of_valid_hours_gt_111": round(float((df_unique["traffic_speed"] > 111.0).sum()) / n_valid * 100.0, 4),
            "window_level_counts": win_gt_111,
            "unaffected_speed_min": round(float(clean_df["traffic_speed"].min()), 4),
            "unaffected_speed_max": round(float(clean_df["traffic_speed"].max()), 4),
            "unaffected_speed_mean": round(float(clean_df["traffic_speed"].mean()), 4),
            "unaffected_speed_std": round(float(clean_df["traffic_speed"].std()), 4),
            "unaffected_cong_min": round(float(clean_df["traffic_congestion"].min()), 4),
            "unaffected_cong_max": round(float(clean_df["traffic_congestion"].max()), 4),
            "unaffected_cong_mean": round(float(clean_df["traffic_congestion"].mean()), 4),
            "halved_all_speed_max": round(float(np.nanmax(halved_speed)), 4),
            "halved_all_cong_max": round(float(np.nanmax(halved_cong)), 4),
            "halved_all_speed_mean": round(float(np.nanmean(halved_speed)), 4),
            "halved_all_speed_std": round(float(np.nanstd(halved_speed, ddof=1)), 4),
        },
        "doubled_timestamps": doubled_ts,
    }


def _load_hko_daily() -> pd.DataFrame:
    hko_dir = RAW_DIR / "meteorology" / "hko_daily_reference"
    specs = [
        ("hko_daily_rainfall_2019_2021.csv", "hko_rain"),
        ("hko_daily_temperature_2019_2021.csv", "hko_temp"),
        ("hko_daily_relative_humidity_2019_2021.csv", "hko_rh"),
        ("hko_daily_pressure_2019_2021.csv", "hko_pres"),
        ("hko_daily_wind_speed_2019_2021.csv", "hko_ws"),
    ]
    merged = None
    for fname, col in specs:
        d = pd.read_csv(hko_dir / fname)
        d["date"] = pd.to_datetime(dict(year=d["年/Year"], month=d["月/Month"], day=d["日/Day"]))
        v = d["數值/Value"].astype(str).str.strip().replace({"Trace": "0.05", "***": np.nan})
        d[col] = pd.to_numeric(v, errors="coerce")
        sub = d[["date", col]].dropna(subset=["date"])
        merged = sub if merged is None else merged.merge(sub, on="date", how="outer")
    return merged.sort_values("date").reset_index(drop=True)


def analyze_temporal_alignment(df_unique: pd.DataFrame, doubled_ts: List[pd.Timestamp]) -> Dict[str, Any]:
    """Investigate S04: diurnal profiles, ERA5 spin-up signatures, HKO daily comparison, and hourly lag tests."""
    df_am = pd.read_parquet(INTERIM_DIR / "aligned" / "aligned_air_met_hourly.parquet")
    df_am["timestamp"] = pd.to_datetime(df_am["timestamp"])
    df_am = df_am.sort_values(["station_id", "timestamp"]).reset_index(drop=True)

    # Merge cleaned traffic onto df_am for traffic lag comparisons (NaN on 48 purge hours & 36 doubled hours)
    df_tr = df_unique[["station_id", "timestamp", "traffic_speed", "traffic_congestion"]].copy()
    df_tr.loc[df_tr["timestamp"].isin(doubled_ts), ["traffic_speed", "traffic_congestion"]] = np.nan
    df_full = df_am.merge(df_tr, on=["station_id", "timestamp"], how="left")
    df_full["hour"] = df_full["timestamp"].dt.hour

    diurnal = (
        df_full.groupby("hour")[
            ["pm25", "pm10", "no2", "so2", "o3", "temperature", "relative_humidity", "pressure", "rainfall", "wind_speed", "traffic_speed", "traffic_congestion"]
        ]
        .mean()
        .reset_index()
    )

    # HKO daily reference comparisons across shift -1h, 0h, +1h
    df_hko = _load_hko_daily()
    met_mean = (
        df_am.groupby("timestamp")[["temperature", "relative_humidity", "pressure", "rainfall", "wind_speed"]]
        .mean()
        .reset_index()
    )
    hko_rows = []
    for shift_h in [-1, 0, +1]:
        m = met_mean.copy()
        m["eval_date"] = (m["timestamp"] + pd.Timedelta(hours=shift_h)).dt.floor("D")
        day_cnt = m.groupby("eval_date").size()
        full_days = day_cnt[day_cnt == 24].index
        daily = (
            m[m["eval_date"].isin(full_days)]
            .groupby("eval_date")
            .agg(
                era_rain=("rainfall", "sum"),
                era_temp=("temperature", "mean"),
                era_rh=("relative_humidity", "mean"),
                era_pres=("pressure", "mean"),
                era_ws_kmh=("wind_speed", lambda s: (s * 3.6).mean()),
            )
            .reset_index()
            .rename(columns={"eval_date": "date"})
            .merge(df_hko, on="date", how="inner")
        )
        hko_rows.append({
            "shift_hours": shift_h,
            "label": {
                -1: "Shift -1h (Interval-Ending [t-1h, t] -> day D)",
                0: "Current 0h (00:00..23:00 -> day D)",
                1: "Shift +1h (t_met = t_aq + 1h -> day D)",
            }[shift_h],
            "complete_days": int(len(daily)),
            "rain_r": round(float(daily["era_rain"].corr(daily["hko_rain"])), 5),
            "rain_mae_mm": round(float((daily["era_rain"] - daily["hko_rain"]).abs().mean()), 4),
            "temp_r": round(float(daily["era_temp"].corr(daily["hko_temp"])), 5),
            "temp_mae_c": round(float((daily["era_temp"] - daily["hko_temp"]).abs().mean()), 4),
            "rh_r": round(float(daily["era_rh"].corr(daily["hko_rh"])), 5),
            "pres_r": round(float(daily["era_pres"].corr(daily["hko_pres"])), 5),
            "ws_r": round(float(daily["era_ws_kmh"].corr(daily["hko_ws"])), 5),
        })
    df_hko_comp = pd.DataFrame(hko_rows)

    # Hourly first-difference and level lag correlations
    lag_pairs = [
        ("o3", "temperature", "Instantaneous"),
        ("o3", "relative_humidity", "Instantaneous"),
        ("no2", "wind_speed", "Instantaneous"),
        ("pm25", "wind_speed", "Instantaneous"),
        ("pm10", "rainfall", "Accumulated"),
        ("pm25", "rainfall", "Accumulated"),
        ("no2", "traffic_speed", "Interval-Start"),
        ("no2", "traffic_congestion", "Interval-Start"),
    ]
    lag_records = []
    for aq_c, ex_c, sig_type in lag_pairs:
        d_aq = df_full.groupby("station_id")[aq_c].diff()
        row = {"aq": aq_c, "exog": ex_c, "exog_type": sig_type}
        for lag in [-2, -1, 0, +1, +2]:
            ex_shifted = df_full.groupby("station_id")[ex_c].shift(-lag)
            d_ex = ex_shifted.groupby(df_full["station_id"]).diff()
            row[f"level_lag_{lag:+d}h"] = round(float(df_full[aq_c].corr(ex_shifted)), 5)
            row[f"diff_lag_{lag:+d}h"] = round(float(d_aq.corr(d_ex)), 5)
        lag_records.append(row)
    df_lags = pd.DataFrame(lag_records)

    # ERA5 00/12 UTC cycle discontinuity diagnostics
    h_rain = diurnal.set_index("hour")["rainfall"]
    h_ws = diurnal.set_index("hour")["wind_speed"]

    return {
        "diurnal_df": diurnal,
        "hko_comp_df": df_hko_comp,
        "lags_df": df_lags,
        "summary": {
            "temp_peak_hour": int(diurnal.loc[diurnal["temperature"].idxmax(), "hour"]),
            "o3_peak_hour": int(diurnal.loc[diurnal["o3"].idxmax(), "hour"]),
            "rh_trough_hour": int(diurnal.loc[diurnal["relative_humidity"].idxmin(), "hour"]),
            "no2_am_peak_hour": int(diurnal.loc[diurnal["hour"].between(5, 11)].sort_values("no2", ascending=False)["hour"].iloc[0]),
            "no2_pm_peak_hour": int(diurnal.loc[diurnal["hour"].between(15, 22)].sort_values("no2", ascending=False)["hour"].iloc[0]),
            "traffic_pm_peak_cong_hour": int(diurnal.loc[diurnal["hour"].between(15, 22)].sort_values("traffic_congestion", ascending=False)["hour"].iloc[0]),
            "era5_rain_08h": round(float(h_rain.loc[8]), 4),
            "era5_rain_09h": round(float(h_rain.loc[9]), 4),
            "era5_rain_20h": round(float(h_rain.loc[20]), 4),
            "era5_rain_21h": round(float(h_rain.loc[21]), 4),
            "era5_ws_07h": round(float(h_ws.loc[7]), 4),
            "era5_ws_08h": round(float(h_ws.loc[8]), 4),
            "era5_ws_19h": round(float(h_ws.loc[19]), 4),
            "era5_ws_20h": round(float(h_ws.loc[20]), 4),
            "shift_plus1h_trailing_boundary_loss_rows": 16,
            "shift_plus1h_split_boundary_effect": "Using future t+1h across [2021-02-05 23:00] or [2021-07-20 23:00] draws Meteorology(00:00 of buffer day) into last hour of Train/Val.",
        },
    }


def analyze_units_wind_and_overview(
    df_unique: pd.DataFrame,
    splits: Dict[str, Dict[str, np.ndarray]],
) -> Dict[str, Any]:
    """Investigate S05 (wind_speed units + circular wind_direction) and S06 (overview.ipynb double-denorm bug)."""
    with open(FINAL_PKG_DIR / "metadata" / "normalization_stats.json", "r", encoding="utf-8") as f:
        norm_stats = json.load(f)

    # Wind speed distribution across splits in m/s vs km/h
    train_ws = df_unique.loc[df_unique["split"] == "train", "wind_speed"]
    ws_summary = {
        "stored_unit": "m/s",
        "train_mean_ms": round(float(train_ws.mean()), 4),
        "train_std_ms": round(float(train_ws.std()), 4),
        "train_min_ms": round(float(train_ws.min()), 4),
        "train_max_ms": round(float(train_ws.max()), 4),
        "train_mean_kmh": round(float((train_ws * 3.6).mean()), 4),
        "train_max_kmh": round(float((train_ws * 3.6).max()), 4),
        "norm_stats_mean": norm_stats["channels"]["wind_speed"]["mean"],
        "norm_stats_std": norm_stats["channels"]["wind_speed"]["std"],
    }

    # Circular vs naive linear wind direction mean across all 294,160 training windows
    wd_win = splits["train"]["X"][:, :, 9]  # (294160, 24)
    ws_win = splits["train"]["X"][:, :, 10]
    naive_mean = np.mean(wd_win, axis=1)
    rad = np.radians(wd_win)
    circ_mean = np.degrees(np.arctan2(np.mean(np.sin(rad), axis=1), np.mean(np.cos(rad), axis=1))) % 360.0
    ang_err = np.abs((naive_mean - circ_mean + 180.0) % 360.0 - 180.0)

    def _sector(deg_arr: np.ndarray, calm_mask: np.ndarray) -> np.ndarray:
        out = np.full(len(deg_arr), "other", dtype=object)
        # continental: NW/N/NE/E -> [0,112.5) or [292.5, 360)
        cont = (deg_arr < 112.5) | (deg_arr >= 292.5)
        mar = (deg_arr >= 112.5) & (deg_arr < 247.5)
        out[cont] = "continental"
        out[mar] = "maritime"
        out[calm_mask] = "calm"
        return out

    calm_mask = np.mean(ws_win, axis=1) < 1.5
    sec_true = _sector(circ_mean, calm_mask)
    sec_naive = _sector(naive_mean % 360.0, calm_mask)
    regime_flip = sec_true != sec_naive

    # Exact reproduction of overview.ipynb Cells 21, 23, 29, 31 on seed=42 sample of 10,000 train windows
    rng = np.random.RandomState(42)
    sample_idx = rng.choice(splits["train"]["X"].shape[0], size=10000, replace=False)
    X_s = splits["train"]["X"][sample_idx]
    M_s = splits["train"]["M"][sample_idx]

    overview_rows = []
    for ci, ch in enumerate(CANONICAL_CHANNELS):
        vals = X_s[:, :, ci][M_s[:, :, ci] == 1]
        mu = float(norm_stats["channels"][ch]["mean"])
        sd = float(norm_stats["channels"][ch]["std"])
        obs_mu = float(np.mean(vals))
        obs_sd = float(np.std(vals))
        double_vals = vals * sd + mu
        overview_rows.append({
            "index": ci,
            "channel": ch,
            "norm_stats_mean": round(mu, 4),
            "norm_stats_std": round(sd, 4),
            "actual_sample_mean": round(obs_mu, 4),
            "actual_sample_std": round(obs_sd, 4),
            "expected_if_z_scored_mean": round((obs_mu - mu) / sd, 4),
            "overview_buggy_double_mean": round(float(np.mean(double_vals)), 4),
            "overview_buggy_double_std": round(float(np.std(double_vals)), 4),
        })
    df_overview = pd.DataFrame(overview_rows)

    rain_phys_sample = X_s[:, :, 8].ravel()
    rain_buggy_double = np.clip(rain_phys_sample * norm_stats["channels"]["rainfall"]["std"] + norm_stats["channels"]["rainfall"]["mean"], 0.0, None)

    return {
        "wind_summary": ws_summary,
        "wind_circular_audit": {
            "total_train_windows": int(len(wd_win)),
            "err_gt_15_deg_count": int((ang_err > 15.0).sum()),
            "err_gt_15_deg_pct": round(float((ang_err > 15.0).mean() * 100.0), 2),
            "err_gt_30_deg_count": int((ang_err > 30.0).sum()),
            "err_gt_30_deg_pct": round(float((ang_err > 30.0).mean() * 100.0), 2),
            "err_gt_90_deg_count": int((ang_err > 90.0).sum()),
            "err_gt_90_deg_pct": round(float((ang_err > 90.0).mean() * 100.0), 2),
            "regime_flip_count": int(regime_flip.sum()),
            "regime_flip_pct": round(float(regime_flip.mean() * 100.0), 2),
            "max_err_deg": round(float(ang_err.max()), 2),
        },
        "ang_err_array": ang_err,
        "circ_mean_array": circ_mean,
        "naive_mean_array": naive_mean,
        "overview_df": df_overview,
        "overview_rainfall": {
            "actual_zero_count": int((rain_phys_sample == 0.0).sum()),
            "actual_zero_pct": round(float((rain_phys_sample == 0.0).mean() * 100.0), 2),
            "buggy_zero_count": int((rain_buggy_double == 0.0).sum()),
            "buggy_min_mm": round(float(rain_buggy_double.min()), 4),
            "buggy_max_mm": round(float(rain_buggy_double.max()), 4),
        },
    }


def analyze_station_contract_missingness_and_configs(
    df_unique: pd.DataFrame,
    splits: Dict[str, Dict[str, np.ndarray]],
    meta_df: pd.DataFrame,
    df_stations_all: pd.DataFrame,
    doubled_ts: List[pd.Timestamp],
) -> Dict[str, Any]:
    """Investigate S08-S10, EDA missingness, spatial matrix alignment, and Configs A/B/C."""
    # Station order comparison & 16x16 matrix check
    st_pkg = pd.read_csv(FINAL_PKG_DIR / "metadata" / "station_metadata.csv")
    dmat_interim = np.load(INTERIM_DIR / "spatial_distance_matrix.npy")
    st_sorted = st_pkg.sort_values("station_id").reset_index(drop=True)
    recomputed = np.zeros((16, 16), dtype=np.float32)
    for i in range(16):
        for j in range(16):
            if i != j:
                recomputed[i, j] = haversine_km(
                    st_sorted.loc[i, "latitude"],
                    st_sorted.loc[i, "longitude"],
                    st_sorted.loc[j, "latitude"],
                    st_sorted.loc[j, "longitude"],
                )
    dmat_max_diff = float(np.max(np.abs(dmat_interim - recomputed)))

    # Complete station-wise pollutant missingness & distributions across raw AQ CSV (420,864 rows)
    df_aq = pd.read_parquet(INTERIM_DIR / "air_quality" / "clean_air_quality.parquet")
    miss_tbl = df_aq.groupby("station_id")[POLLUTANT_CHANNELS].apply(lambda g: g.isna().sum()).reset_index()
    miss_tbl["total_missing_cells"] = miss_tbl[POLLUTANT_CHANNELS].sum(axis=1)
    miss_tbl["missing_pct"] = (miss_tbl["total_missing_cells"] / (26304 * 5) * 100.0).round(2)
    miss_tbl = st_sorted[["station_id", "station_code", "station_name", "station_type", "latitude", "longitude", "sampling_height_m"]].merge(
        miss_tbl, on="station_id"
    )
    poll_means = (
        df_aq.groupby("station_id")[["pm25", "no2", "o3"]]
        .mean()
        .round(2)
        .rename(columns={"pm25": "pm25_mean", "no2": "no2_mean", "o3": "o3_mean"})
        .reset_index()
    )
    miss_tbl = miss_tbl.merge(poll_means, on="station_id")

    # Split accounting & window missingness
    split_manifest = pd.read_csv(FINAL_PKG_DIR / "metadata" / "split_manifest.csv")
    buf_details = []
    for sp_name in ["train", "buffer_train_val", "val", "buffer_val_test", "test"]:
        sub = meta_df[meta_df["temporal_split"] == sp_name]
        buf_details.append({
            "split_name": sp_name,
            "window_count": int(len(sub)),
            "start_min": str(sub["start_timestamp"].min()),
            "start_max": str(sub["start_timestamp"].max()),
            "end_min": str(sub["end_timestamp"].min()),
            "end_max": str(sub["end_timestamp"].max()),
        })

    # Config A (5 ch), Config B (11 ch), Config C (13 ch): raw frozen vs traffic-cleaned
    is_dup = df_unique["timestamp"].isin(doubled_ts)
    train_u = df_unique[df_unique["split"] == "train"].copy()
    train_u_clean = train_u.copy()
    train_u_clean.loc[train_u_clean["timestamp"].isin(doubled_ts), ["traffic_speed", "traffic_congestion"]] = (
        train_u_clean.loc[train_u_clean["timestamp"].isin(doubled_ts), ["traffic_speed", "traffic_congestion"]] / 2.0
    )

    df_prox_local_mask = train_u_clean["station_id"].isin([66, 71, 72, 73, 74, 75, 77, 79, 80, 81, 83])  # 11 stations <=10 km

    config_norm_rows = []
    for ch in CANONICAL_CHANNELS:
        s_raw = train_u[ch].dropna()
        s_cln = train_u_clean[ch].dropna()
        row = {
            "channel": ch,
            "raw_frozen_mean": round(float(s_raw.mean()), 4),
            "raw_frozen_std": round(float(s_raw.std()), 4),
            "raw_frozen_max": round(float(s_raw.max()), 4),
            "s02_halved_mean": round(float(s_cln.mean()), 4),
            "s02_halved_std": round(float(s_cln.std()), 4),
            "s02_halved_max": round(float(s_cln.max()), 4),
        }
        if ch in TRAFFIC_CHANNELS:
            s_loc = train_u_clean.loc[df_prox_local_mask, ch].dropna()
            row["s03_local_10km_mean"] = round(float(s_loc.mean()), 4)
            row["s03_local_10km_std"] = round(float(s_loc.std()), 4)
        else:
            row["s03_local_10km_mean"] = row["s02_halved_mean"]
            row["s03_local_10km_std"] = row["s02_halved_std"]
        config_norm_rows.append(row)
    df_config_norm = pd.DataFrame(config_norm_rows)

    # 13x13 correlation on clean unique station-hours
    df_corr_src = df_unique.copy()
    df_corr_src.loc[is_dup, ["traffic_speed", "traffic_congestion"]] = (
        df_corr_src.loc[is_dup, ["traffic_speed", "traffic_congestion"]] / 2.0
    )
    corr_13 = df_corr_src[CANONICAL_CHANNELS].corr()

    # Rainfall stats
    rain_all = df_corr_src["rainfall"]
    # Test benchmark masks summary
    with open(FINAL_PKG_DIR / "metadata" / "masking_statistics.json", "r", encoding="utf-8") as f:
        mask_stats = json.load(f)

    return {
        "station_table_df": miss_tbl,
        "split_bounds_df": pd.DataFrame(buf_details),
        "config_norm_df": df_config_norm,
        "corr_13_df": corr_13,
        "dmat_interim": dmat_interim,
        "st_pkg_order": st_pkg["station_id"].tolist(),
        "st_sorted_order": st_sorted["station_id"].tolist(),
        "spatial_matrix_max_diff": round(dmat_max_diff, 8),
        "total_raw_aq_nans": int(miss_tbl["total_missing_cells"].sum()),
        "rainfall_zero_pct_unique": round(float((rain_all == 0.0).mean() * 100.0), 2),
        "rainfall_skewness": round(float(rain_all.skew()), 2),
        "mask_scenarios_count": len(mask_stats),
        "split_manifest_csv_rows": split_manifest.to_dict(orient="records"),
    }


def generate_figures(
    traffic_res: Dict[str, Any],
    temporal_res: Dict[str, Any],
    units_res: Dict[str, Any],
    contract_res: Dict[str, Any],
    df_stations_all: pd.DataFrame,
    df_unique: pd.DataFrame,
) -> List[str]:
    """Render all 6 analytical figures to analysis/figures/."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="notebook")
    generated: List[str] = []

    # ------------------------------------------------------------------
    # Fig 01: Hong Kong Spatial Proxy Audit (16+2 stations, 6 harbour links)
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1.15, 1.0]})
    links = pd.read_csv(RAW_DIR / "traffic" / "traffic-speed-info.csv")
    links["mid_lat"] = (links["start_node_latitude"] + links["end_node_latitude"]) / 2.0
    links["mid_lon"] = (links["start_node_longitude"] + links["end_node_longitude"]) / 2.0

    inc = df_stations_all[df_stations_all["in_ctdi_study"].astype(str).str.lower() == "true"]
    exc = df_stations_all[df_stations_all["in_ctdi_study"].astype(str).str.lower() != "true"]
    gen = inc[inc["station_type"].str.startswith("General")]
    rds = inc[inc["station_type"] == "Roadside"]

    ax1.scatter(gen["longitude"], gen["latitude"], s=90, c="#2563eb", edgecolor="black", label="Included General (13)", zorder=4)
    ax1.scatter(rds["longitude"], rds["latitude"], s=110, marker="s", c="#ea580c", edgecolor="black", label="Included Roadside (3)", zorder=5)
    ax1.scatter(exc["longitude"], exc["latitude"], s=90, marker="x", c="#64748b", linewidths=2, label="Excluded 2020 Stations (2)", zorder=4)
    ax1.scatter(links["mid_lon"], links["mid_lat"], s=130, marker="^", c="#dc2626", edgecolor="black", label="Georeferenced Harbour Links (6/632)", zorder=6)

    harbour_offsets = {
        "CW": (-42, -10),
        "C": (-12, -14),
        "CB": (-5, -14),
        "E": (8, -10),
        "KT": (-6, 8),
        "TKO": (7, 4),
        "SSP": (-15, 8),
        "MK": (7, 4),
    }
    for _, r in inc.iterrows():
        off = harbour_offsets.get(r["station_code"], (5, 4))
        ax1.annotate(f"{r['station_code']} (#{r['station_id']})", (r["longitude"], r["latitude"]),
                     textcoords="offset points", xytext=off, fontsize=7.8)
    for _, r in exc.iterrows():
        ax1.annotate(f"{r['station_code']} (#{r['station_id']})", (r["longitude"], r["latitude"]),
                     textcoords="offset points", xytext=(5, 4), fontsize=8, color="#475569")

    # 10 km radius ellipse centered on Cross-Harbour midpoint (corrected for cos(lat))
    c_lat, c_lon = float(links["mid_lat"].mean()), float(links["mid_lon"].mean())
    theta = np.linspace(0, 2 * np.pi, 200)
    r_lat = 10.0 / 111.32
    r_lon = 10.0 / (111.32 * math.cos(math.radians(c_lat)))
    ax1.plot(c_lon + r_lon * np.cos(theta), c_lat + r_lat * np.sin(theta), "--", color="#dc2626", alpha=0.6, label="10 km Local Radius around Harbour")
    ax1.set_title("S01/S03: Only 6 Harbour Links Georeferenced (626/632 Unlocated)", fontweight="bold")
    ax1.set_xlabel("Longitude (°E)")
    ax1.set_ylabel("Latitude (°N)")
    ax1.legend(loc="lower right", fontsize=8)

    prox = traffic_res["prox_df"].sort_values("nearest_link_km", ascending=True)
    bar_colors = ["#16a34a" if c == "HIGH_URBAN" else ("#f59e0b" if c == "MODERATE_SUBURBAN" else "#dc2626") for c in prox["spatial_confidence"]]
    y_pos = np.arange(len(prox))
    ax2.barh(y_pos, prox["nearest_link_km"], color=bar_colors, edgecolor="black", alpha=0.88)
    ax2.axvline(5.0, color="#16a34a", linestyle=":", linewidth=1.3, label="5 km High Urban")
    ax2.axvline(10.0, color="#dc2626", linestyle="--", linewidth=1.3, label="10 km Local Cutoff")
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([f"{r['station_code']} ({r['station_id']})" for _, r in prox.iterrows()], fontsize=8.5)
    for idx_b, dval in enumerate(prox["nearest_link_km"]):
        ax2.text(dval + 0.3, idx_b, f"{dval:.1f} km", va="center", fontsize=8)
    ax2.set_xlim(0, 29.0)
    ax2.set_xlabel("Nearest Georeferenced Harbour Link Distance (km)")
    ax2.set_title("Station-to-Nearest Harbour Link Distance (5 Stations > 10 km)", fontweight="bold")
    ax2.legend(loc="lower right", fontsize=8.5)

    plt.tight_layout()
    p1 = FIGURES_DIR / "fig01_traffic_network_and_idw_coverage.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    generated.append(p1.name)

    # ------------------------------------------------------------------
    # Fig 02: S01 Inter-Station Redundancy & S02 Month-End 23:00 Doubling
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1.05, 1.0]})
    st_codes = df_stations_all[df_stations_all["in_ctdi_study"].astype(str).str.lower() == "true"].sort_values("station_id")["station_code"].tolist()
    corr_spd = traffic_res["corr_spd_matrix"].copy()
    corr_spd.index = st_codes
    corr_spd.columns = st_codes
    sns.heatmap(corr_spd, ax=ax1, cmap="YlOrRd", vmin=0.5, vmax=1.0, annot=False, square=True, cbar_kws={"label": "Pearson r"})
    ax1.set_title(f"S01: Inter-Station Traffic Speed Correlation (Median r = {traffic_res['s01_s03']['interstation_speed_corr_median']:.3f})", fontweight="bold")

    # Right panel: Station 66 around 2020-09-30 (shows BOTH 13:00 and 23:00 spikes!) + comparison
    sub_sep = df_unique[(df_unique["station_id"] == 66) & (df_unique["timestamp"] >= "2020-09-29 12:00:00") & (df_unique["timestamp"] <= "2020-10-01 12:00:00")].sort_values("timestamp")
    ax2.plot(sub_sep["timestamp"], sub_sep["traffic_speed"], marker="o", ms=4, color="#1d4ed8", label="Frozen Dataset v1.0 Speed (km/h)")
    ax2.axhline(111.0, color="#dc2626", linestyle="--", linewidth=1.3, label="Documented Phase 1.1 Max (111.0 km/h)")
    ax2.axhline(77.91, color="#16a34a", linestyle=":", linewidth=1.3, label="True Unaffected Max (77.91 km/h)")
    spikes = sub_sep[sub_sep["traffic_speed"] > 111.0]
    ax2.scatter(spikes["timestamp"], spikes["traffic_speed"], s=90, c="#dc2626", zorder=6, label="Month-Archive Overlap Doubled Hours (2.0x Sum)")
    for _, r in spikes.iterrows():
        ax2.annotate(f"{r['timestamp'].strftime('%m-%d %H:%M')}\n{r['traffic_speed']:.1f} km/h\ncong={r['traffic_congestion']:.2f}",
                     (r["timestamp"], r["traffic_speed"]), textcoords="offset points", xytext=(-55, -28), fontsize=8,
                     bbox=dict(boxstyle="round,pad=0.2", fc="#fee2e2", ec="#dc2626"))
    ax2.set_title("S02: Month-End Archive Double-Counting Spike (Station 66, Sep–Oct 2020)", fontweight="bold")
    ax2.set_ylabel("Traffic Speed (km/h)")
    ax2.set_xlabel("Timestamp (HKT)")
    ax2.tick_params(axis="x", rotation=25)
    ax2.legend(loc="center left", fontsize=8)

    plt.tight_layout()
    p2 = FIGURES_DIR / "fig02_traffic_interstation_redundancy_and_anomalies.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    generated.append(p2.name)

    # ------------------------------------------------------------------
    # Fig 03: S04 Temporal Alignment Diurnal Physics & Lag Correlations
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.8))
    di = temporal_res["diurnal_df"]
    def _minmax(s):
        return (s - s.min()) / (s.max() - s.min())

    ax1.plot(di["hour"], _minmax(di["o3"]), "-o", ms=4, label="HKEPD O3 (Peak 14h)", color="#ec4899")
    ax1.plot(di["hour"], _minmax(di["temperature"]), "-s", ms=4, label="ERA5 Temp (Peak 14h)", color="#f97316")
    ax1.plot(di["hour"], _minmax(di["no2"]), "-^", ms=4, label="HKEPD NO2 (PM Peak 18h)", color="#10b981")
    ax1.plot(di["hour"], _minmax(di["traffic_congestion"]), "-d", ms=4, label="Traffic Congestion (PM Peak 18h)", color="#dc2626")
    ax1.plot(di["hour"], _minmax(di["rainfall"]), "--", linewidth=2, label="ERA5 Rainfall (Spin-up 09h & 21h HKT)", color="#2563eb")
    ax1.axvline(9, color="#2563eb", alpha=0.25, linewidth=6)
    ax1.axvline(21, color="#2563eb", alpha=0.25, linewidth=6)
    ax1.set_xticks(range(0, 24, 2))
    ax1.set_xlabel("Timestamp Hour (HKT, UTC+8)")
    ax1.set_ylabel("Min-Max Normalized Diurnal Magnitude")
    ax1.set_title("S04: Diurnal Synchrony & ERA5 00/12 UTC (+01h -> 09h/21h) Rain Jump", fontweight="bold")
    ax1.legend(loc="upper left", fontsize=8)

    lags_df = temporal_res["lags_df"]
    lag_vals = [-2, -1, 0, 1, 2]
    diff_cols = [f"diff_lag_{k:+d}h" for k in lag_vals]
    plot_pairs = [
        ("o3", "temperature", "ΔO3 vs ΔTemperature(t+lag)", "#f97316"),
        ("o3", "relative_humidity", "ΔO3 vs ΔRelHumidity(t+lag) [flipped sign]", "#6366f1"),
        ("no2", "traffic_speed", "ΔNO2 vs ΔTrafficSpeed(t+lag) [flipped sign]", "#10b981"),
        ("no2", "traffic_congestion", "ΔNO2 vs ΔTrafficCong(t+lag)", "#dc2626"),
    ]
    for aq_c, ex_c, lbl, col in plot_pairs:
        row = lags_df[(lags_df["aq"] == aq_c) & (lags_df["exog"] == ex_c)].iloc[0]
        vals = [row[c] for c in diff_cols]
        if "flipped" in lbl:
            vals = [-v for v in vals]
        ax2.plot(lag_vals, vals, marker="o", linewidth=2, color=col, label=lbl)
    ax2.axvline(0, color="black", linestyle="--", linewidth=1.2, label="Current 0h Alignment (t_exog == t_aq)")
    ax2.axvline(1, color="#64748b", linestyle=":", linewidth=1.5, label="Proposed +1h Shift (t_exog == t_aq + 1h)")
    ax2.set_xticks(lag_vals)
    ax2.set_xticklabels([f"{k:+d}h" for k in lag_vals])
    ax2.set_xlabel("Exogenous Shift Relative to Air Quality Interval Start t (Hours)")
    ax2.set_ylabel("|Hourly First-Difference Correlation|")
    ax2.set_title("Hourly Δ-Correlation Peaks at lag = 0h (Not +1h)", fontweight="bold")
    ax2.legend(loc="best", fontsize=8)

    plt.tight_layout()
    p3 = FIGURES_DIR / "fig03_temporal_alignment_and_era5_fingerprints.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    generated.append(p3.name)

    # ------------------------------------------------------------------
    # Fig 04: S05 Wind Direction Circular Error & S06 overview.ipynb Bug
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.5))
    ang_err = units_res["ang_err_array"]
    ax1.hist(ang_err, bins=40, color="#0284c7", edgecolor="black", alpha=0.8)
    ax1.axvline(30.0, color="#dc2626", linestyle="--", label=f">30° Error: {units_res['wind_circular_audit']['err_gt_30_deg_pct']}% of windows")
    ax1.axvline(90.0, color="#7f1d1d", linestyle=":", label=f">90° Reversal: {units_res['wind_circular_audit']['err_gt_90_deg_pct']}%")
    ax1.set_yscale("log")
    ax1.set_xlabel("|Circular Mean - Naive Arithmetic Mean| (Degrees)")
    ax1.set_ylabel("Training Windows Count (Log Scale)")
    ax1.set_title(f"context_features.py Circular Wind Bug ({units_res['wind_circular_audit']['regime_flip_pct']}% Regime Flips)", fontweight="bold")
    ax1.legend(loc="upper right", fontsize=8.5)

    ov = units_res["overview_df"].head(8)  # First 8 channels for clear comparison
    x_i = np.arange(len(ov))
    w = 0.28
    # Plot relative ratio to norm_stats mean so scales fit together cleanly
    actual_ratio = ov["actual_sample_mean"] / ov["norm_stats_mean"].replace(0, 1)
    double_ratio = ov["overview_buggy_double_mean"] / ov["norm_stats_mean"].replace(0, 1)
    ax2.bar(x_i - w / 2, actual_ratio, width=w, color="#16a34a", edgecolor="black", label="Actual Unnormalized NPZ / μ_train (≈1.0)")
    ax2.bar(x_i + w / 2, double_ratio, width=w, color="#dc2626", edgecolor="black", label="overview.ipynb Buggy Double-Scaled / μ_train")
    ax2.set_yscale("log")
    ax2.set_xticks(x_i)
    ax2.set_xticklabels(ov["channel"], rotation=30, ha="right")
    ax2.set_ylabel("Ratio to True Train Mean (Log Scale)")
    ax2.set_title("S06: overview.ipynb Double-Denormalization Distortion", fontweight="bold")
    ax2.legend(loc="upper right", fontsize=8.5)

    plt.tight_layout()
    p4 = FIGURES_DIR / "fig04_wind_direction_and_overview_bug.png"
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    generated.append(p4.name)

    # ------------------------------------------------------------------
    # Fig 05: Station Missingness Heatmap (55,876) & 16x16 Distance Matrix
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1.0, 1.05]})
    st_tbl = contract_res["station_table_df"]
    heat_m = st_tbl.set_index("station_code")[POLLUTANT_CHANNELS]
    sns.heatmap(heat_m, ax=ax1, annot=True, fmt="d", cmap="Reds", cbar_kws={"label": "Missing Hours (of 26,304)"})
    ax1.set_title(f"Natural AQ Missingness Matrix (Exact Total = {contract_res['total_raw_aq_nans']:,} NaNs)", fontweight="bold")
    ax1.set_xlabel("Criteria Pollutant")
    ax1.set_ylabel("Station (Sorted station_id 66..83)")

    dmat = contract_res["dmat_interim"]
    sorted_codes = st_tbl["station_code"].tolist()
    sns.heatmap(dmat, ax=ax2, xticklabels=sorted_codes, yticklabels=sorted_codes, cmap="Blues", square=True, cbar_kws={"label": "Haversine Distance (km)"})
    ax2.set_title("S10: Interim 16×16 Spatial Distance Matrix (Sorted 66..83 Order)", fontweight="bold")

    plt.tight_layout()
    p5 = FIGURES_DIR / "fig05_station_missingness_and_distance_matrix.png"
    fig.savefig(p5, dpi=150)
    plt.close(fig)
    generated.append(p5.name)

    # ------------------------------------------------------------------
    # Fig 06: 13x13 Multimodal Correlation & Config A / B / C Signal
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1.25, 0.9]})
    sns.heatmap(contract_res["corr_13_df"], ax=ax1, cmap="vlag", center=0.0, vmin=-0.8, vmax=0.8, annot=True, fmt=".2f", annot_kws={"size": 7})
    ax1.set_title("Config C (13-Channel) Correlation Matrix (Traffic Doubled Hours Halved)", fontweight="bold")
    ax1.tick_params(axis="x", rotation=45)

    # Bar chart of |corr(pollutant, traffic)| at Roadside vs General Background (cleaned traffic)
    df_u_clean = df_unique.copy()
    is_dup_mask = df_u_clean["timestamp"].isin(traffic_res["doubled_timestamps"])
    df_u_clean.loc[is_dup_mask, ["traffic_speed", "traffic_congestion"]] = (
        df_u_clean.loc[is_dup_mask, ["traffic_speed", "traffic_congestion"]] / 2.0
    )
    poll_traffic_r = []
    rd_df = df_u_clean[df_u_clean["station_id"].isin([71, 79, 81])]
    bg_df = df_u_clean[df_u_clean["station_id"] == 76]
    for p_col in POLLUTANT_CHANNELS:
        poll_traffic_r.append({
            "pollutant": p_col.upper(),
            "group": "Roadside (CB, C, MK)",
            "corr_cng": float(rd_df[p_col].corr(rd_df["traffic_congestion"])),
        })
        poll_traffic_r.append({
            "pollutant": p_col.upper(),
            "group": "Rural Background (Tap Mun #76)",
            "corr_cng": float(bg_df[p_col].corr(bg_df["traffic_congestion"])),
        })
    df_ptr = pd.DataFrame(poll_traffic_r)
    sns.barplot(data=df_ptr, x="pollutant", y="corr_cng", hue="group", ax=ax2, palette=["#ea580c", "#2563eb"])
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.set_title("Traffic Congestion vs Pollutants:\nRoadside vs Rural Island (#76)", fontweight="bold")
    ax2.set_ylabel("Hourly Pearson Correlation with Traffic Congestion")
    ax2.set_xlabel("Criteria Pollutant")
    ax2.legend(loc="best", fontsize=8.5)

    plt.tight_layout()
    p6 = FIGURES_DIR / "fig06_multimodal_correlation_and_config_abc.png"
    fig.savefig(p6, dpi=150)
    plt.close(fig)
    generated.append(p6.name)

    return generated


def run_all_analyses(save_outputs: bool = True) -> Dict[str, Any]:
    """Run all read-only Phase 4B-R.4A audit analyses and export summaries + figures."""
    meta_df = pd.read_parquet(FINAL_PKG_DIR / "metadata" / "window_metadata.parquet")
    df_stations_all = pd.read_csv(RAW_DIR / "station_metadata" / "air_quality_stations.csv")
    splits, df_unique = load_frozen_splits(meta_df)

    traffic_res = analyze_traffic_spatial_and_doubling(df_unique, splits, df_stations_all)
    temporal_res = analyze_temporal_alignment(df_unique, traffic_res["doubled_timestamps"])
    units_res = analyze_units_wind_and_overview(df_unique, splits)
    contract_res = analyze_station_contract_missingness_and_configs(
        df_unique, splits, meta_df, df_stations_all, traffic_res["doubled_timestamps"]
    )
    figs = generate_figures(traffic_res, temporal_res, units_res, contract_res, df_stations_all, df_unique)

    summary = {
        "s01_s03_traffic_spatial": traffic_res["s01_s03"],
        "s02_traffic_doubling": traffic_res["s02"],
        "s04_temporal_alignment": temporal_res["summary"],
        "s05_wind_units": units_res["wind_summary"],
        "s05_wind_circular": units_res["wind_circular_audit"],
        "s06_overview_rainfall": units_res["overview_rainfall"],
        "s08_s10_contract": {
            "st_pkg_order": contract_res["st_pkg_order"],
            "st_sorted_order": contract_res["st_sorted_order"],
            "spatial_matrix_max_diff": contract_res["spatial_matrix_max_diff"],
            "total_raw_aq_nans": contract_res["total_raw_aq_nans"],
            "rainfall_zero_pct_unique": contract_res["rainfall_zero_pct_unique"],
            "rainfall_skewness": contract_res["rainfall_skewness"],
            "mask_scenarios_count": contract_res["mask_scenarios_count"],
        },
        "figures_generated": figs,
    }

    if save_outputs:
        ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
        with open(ANALYSIS_DIR / "audit_results.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        traffic_res["prox_df"].to_csv(ANALYSIS_DIR / "s01_s03_station_traffic_proximity.csv", index=False)
        traffic_res["doubled_summary_df"].to_csv(ANALYSIS_DIR / "s02_doubled_timestamps.csv", index=False)
        temporal_res["diurnal_df"].to_csv(ANALYSIS_DIR / "s04_diurnal_profiles.csv", index=False)
        temporal_res["hko_comp_df"].to_csv(ANALYSIS_DIR / "s04_hko_daily_comparison.csv", index=False)
        temporal_res["lags_df"].to_csv(ANALYSIS_DIR / "s04_hourly_lag_correlations.csv", index=False)
        units_res["overview_df"].to_csv(ANALYSIS_DIR / "s06_overview_double_denorm.csv", index=False)
        contract_res["station_table_df"].to_csv(ANALYSIS_DIR / "s08_station_inventory_and_missingness.csv", index=False)
        contract_res["split_bounds_df"].to_csv(ANALYSIS_DIR / "s09_split_bounds.csv", index=False)
        contract_res["config_norm_df"].to_csv(ANALYSIS_DIR / "config_abc_normalization_comparison.csv", index=False)
        contract_res["corr_13_df"].to_csv(ANALYSIS_DIR / "config_c_correlation_matrix.csv")

    return {
        "summary": summary,
        "traffic": traffic_res,
        "temporal": temporal_res,
        "units": units_res,
        "contract": contract_res,
    }


if __name__ == "__main__":
    out = run_all_analyses(save_outputs=True)
    print(json.dumps(out["summary"], indent=2))
