"""Phase 2.2: Temporal aggregation of Hong Kong Traffic SpeedMap archive to hourly link-level data.

Aggregates all 466,829,497 sub-hourly records across 774,686 snapshots into a standardized
hourly link-level representation covering 2019-01-01 00:00:00 through 2021-12-31 23:00:00.

Formulation:
1. traffic_speed_hourly: Arithmetic mean of valid sub-hourly traffic_speed observations.
2. traffic_congestion_hourly: Arithmetic mean of continuous ordinal representations:
   - TRAFFIC GOOD    = 0.0
   - TRAFFIC AVERAGE = 0.5
   - TRAFFIC BAD     = 1.0
3. Quality metadata:
   - observation_count: Number of sub-hourly observations in the hour.
   - coverage_pct: Nominal coverage percentage based on ~2-min sampling (30 expected).
   - is_sufficient_observations: True if >= 10 observations present in the hour.

Outputs:
- data/interim/aligned/traffic_hourly_link_data.parquet (consolidated dataset)
- data/interim/aligned/traffic_hourly_summary.json (summary audit report)
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INTERIM_TRAFFIC_MONTHLY_DIR = PROJECT_ROOT / "data" / "interim" / "traffic" / "monthly"
ALIGNED_DIR = PROJECT_ROOT / "data" / "interim" / "aligned"
OUTPUT_HOURLY_TRAFFIC_PATH = ALIGNED_DIR / "traffic_hourly_link_data.parquet"
OUTPUT_SUMMARY_JSON = ALIGNED_DIR / "traffic_hourly_summary.json"

STUDY_START = "2019-01-01 00:00:00"
STUDY_END = "2021-12-31 23:00:00"


def process_month(file_path: Path) -> pd.DataFrame:
    """Process a single monthly Parquet file and return aggregated link-hour rows."""
    df = pd.read_parquet(
        file_path,
        columns=["timestamp", "link_id", "traffic_speed", "traffic_congestion_ordinal"]
    )

    # Format hourly timestamp: 'YYYY-MM-DDTHH:MM:SS' -> 'YYYY-MM-DD HH:00:00'
    df["hourly_timestamp"] = df["timestamp"].str[:10] + " " + df["timestamp"].str[11:13] + ":00:00"

    # Filter strictly to the 2019-2021 study period
    df = df[(df["hourly_timestamp"] >= STUDY_START) & (df["hourly_timestamp"] <= STUDY_END)]
    if df.empty:
        return pd.DataFrame()

    # Aggregate by link_id and hourly_timestamp
    agg = df.groupby(["link_id", "hourly_timestamp"], observed=True).agg(
        traffic_speed_hourly=("traffic_speed", "mean"),
        traffic_congestion_hourly=("traffic_congestion_ordinal", "mean"),
        observation_count=("traffic_speed", "count")
    ).reset_index()

    agg["traffic_speed_hourly"] = agg["traffic_speed_hourly"].round(2).astype("float32")
    agg["traffic_congestion_hourly"] = agg["traffic_congestion_hourly"].round(4).astype("float32")
    agg["observation_count"] = agg["observation_count"].astype("int16")
    agg["coverage_pct"] = (agg["observation_count"] / 30.0 * 100.0).clip(upper=100.0).round(1).astype("float32")
    agg["is_sufficient_observations"] = agg["observation_count"] >= 10

    return agg


def validate_unique_link_hours(df: pd.DataFrame) -> Dict[str, Any]:
    """Validate that (link_id, hourly_timestamp) keys are strictly unique."""
    if df.empty:
        return {"total_rows": 0, "unique_keys": 0, "duplicate_key_rows": 0}
    ts_col = "hourly_timestamp" if "hourly_timestamp" in df.columns else "timestamp"
    dup_mask = df.duplicated(subset=["link_id", ts_col], keep=False)
    dup_rows = int(dup_mask.sum())
    if dup_rows > 0:
        sample = (
            df.loc[dup_mask, ["link_id", ts_col]]
            .drop_duplicates()
            .head(5)
            .to_dict(orient="records")
        )
        raise ValueError(
            f"Duplicate (link_id, {ts_col}) keys detected before spatial mapping: "
            f"{dup_rows} conflicting rows (sample={sample})."
        )
    return {
        "total_rows": int(len(df)),
        "unique_keys": int(len(df)),
        "duplicate_key_rows": 0,
    }


def _weighted_channel_mean(values: np.ndarray, counts: np.ndarray) -> float:
    """Compute observation-weighted mean over finite entries without fabricating missing counts."""
    finite_val = np.isfinite(values)
    if not np.any(finite_val):
        return float("nan")
    valid_cnt = np.isfinite(counts) & (counts > 0)
    if not np.all(valid_cnt[finite_val]):
        raise ValueError("Cannot reconcile distinct duplicate observations without valid positive observation_count.")
    w = counts[finite_val].astype(np.float64)
    v = values[finite_val].astype(np.float64)
    return float(np.sum(v * w) / np.sum(w))


def _all_rows_equivalent(group: pd.DataFrame) -> bool:
    """Return True if all duplicate rows in a link-hour group represent the identical aggregate."""
    for col in ("traffic_speed_hourly", "traffic_congestion_hourly", "observation_count"):
        if col not in group.columns:
            continue
        vals = group[col].to_numpy(dtype=np.float64)
        nan_mask = np.isnan(vals)
        if np.all(nan_mask):
            continue
        if np.any(nan_mask):
            return False
        if not np.allclose(vals, vals[0], rtol=0.0, atol=1e-4):
            return False
    return True


def consolidate_monthly_link_hours(
    df_concat: pd.DataFrame,
    *,
    allow_weighted_partial_merge: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Reconcile concatenated monthly link-hour tables to unique (link_id, hourly_timestamp) rows.

    Reconciliation policy:
    1. Non-overlapping keys pass through unmodified.
    2. Identical duplicate aggregates collapse safely to one copy.
    3. Distinct partial-hour aggregates with positive observation_count combine via
       observation-weighted averaging when allow_weighted_partial_merge=True.
    4. Conflicting duplicates without valid positive observation_count (or when weighted
       merge is disabled) fail explicitly rather than fabricating counts.
    """
    expected_cols = [
        "link_id",
        "hourly_timestamp",
        "traffic_speed_hourly",
        "traffic_congestion_hourly",
        "observation_count",
        "coverage_pct",
        "is_sufficient_observations",
    ]
    if df_concat.empty:
        empty_df = pd.DataFrame(columns=expected_cols)
        return empty_df, {
            "input_rows": 0,
            "output_rows": 0,
            "duplicate_keys_count": 0,
            "identical_duplicate_keys": 0,
            "identical_rows_removed": 0,
            "weighted_merged_keys": 0,
            "excess_count_ambiguity_keys": 0,
        }

    df = df_concat.copy()
    df["link_id"] = df["link_id"].astype(str).str.strip()
    df["hourly_timestamp"] = df["hourly_timestamp"].astype(str).str.strip()

    key_counts = df.groupby(["link_id", "hourly_timestamp"], sort=False)["link_id"].transform("size")
    single_df = df[key_counts == 1].copy()
    dup_df = df[key_counts > 1].copy()

    ident_keys = 0
    ident_removed = 0
    weighted_keys = 0
    excess_count_keys = 0
    reconciled_rows: List[Dict[str, Any]] = []

    if not dup_df.empty:
        has_counts = "observation_count" in dup_df.columns
        for (lid, ts), grp in dup_df.groupby(["link_id", "hourly_timestamp"], sort=True):
            if _all_rows_equivalent(grp):
                ident_keys += 1
                ident_removed += len(grp) - 1
                reconciled_rows.append(grp.iloc[0].to_dict())
                continue

            if not allow_weighted_partial_merge:
                raise ValueError(
                    f"Conflicting duplicate traffic records for ({lid}, {ts}) with weighted merge disabled."
                )
            if not has_counts:
                raise ValueError(
                    f"Conflicting duplicate traffic records for ({lid}, {ts}) cannot be reconciled: "
                    f"missing 'observation_count' column."
                )

            counts = grp["observation_count"].to_numpy(dtype=np.float64)
            spd_vals = grp["traffic_speed_hourly"].to_numpy(dtype=np.float64)
            cng_vals = grp["traffic_congestion_hourly"].to_numpy(dtype=np.float64)

            if np.any(~np.isfinite(counts) | (counts <= 0)):
                # Only permit 0-count rows if ALL values on that row are NaN
                has_finite_val = np.isfinite(spd_vals) | np.isfinite(cng_vals)
                bad_row = has_finite_val & (~np.isfinite(counts) | (counts <= 0))
                if np.any(bad_row):
                    raise ValueError(
                        f"Conflicting duplicate traffic records for ({lid}, {ts}) lack valid positive "
                        f"observation_count ({counts.tolist()}); refusing to fabricate counts."
                    )

            spd_mean = _weighted_channel_mean(spd_vals, counts)
            cng_mean = _weighted_channel_mean(cng_vals, counts)
            total_count = int(np.nansum(counts[counts > 0])) if np.any(counts > 0) else 0
            if total_count > 35:
                excess_count_keys += 1
            cov_pct = float(round(min(total_count / 30.0 * 100.0, 100.0), 1))
            weighted_keys += 1

            reconciled_rows.append({
                "link_id": lid,
                "hourly_timestamp": ts,
                "traffic_speed_hourly": round(spd_mean, 2) if np.isfinite(spd_mean) else np.nan,
                "traffic_congestion_hourly": round(cng_mean, 4) if np.isfinite(cng_mean) else np.nan,
                "observation_count": total_count,
                "coverage_pct": cov_pct,
                "is_sufficient_observations": bool(total_count >= 10),
            })

    reconciled_df = pd.DataFrame(reconciled_rows) if reconciled_rows else pd.DataFrame(columns=df.columns)
    parts = [p for p in (single_df, reconciled_df) if not p.empty]
    combined = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=df.columns)

    combined["traffic_speed_hourly"] = combined["traffic_speed_hourly"].astype("float32")
    combined["traffic_congestion_hourly"] = combined["traffic_congestion_hourly"].astype("float32")
    if "observation_count" in combined.columns:
        combined["observation_count"] = combined["observation_count"].fillna(0).astype("int16")
    if "coverage_pct" in combined.columns:
        combined["coverage_pct"] = combined["coverage_pct"].fillna(0.0).astype("float32")
    if "is_sufficient_observations" in combined.columns:
        combined["is_sufficient_observations"] = combined["is_sufficient_observations"].fillna(False).astype(bool)

    combined = combined.sort_values(["link_id", "hourly_timestamp"]).reset_index(drop=True)
    validate_unique_link_hours(combined)

    diagnostics = {
        "input_rows": int(len(df_concat)),
        "output_rows": int(len(combined)),
        "duplicate_keys_count": int(ident_keys + weighted_keys),
        "identical_duplicate_keys": int(ident_keys),
        "identical_rows_removed": int(ident_removed),
        "weighted_merged_keys": int(weighted_keys),
        "excess_count_ambiguity_keys": int(excess_count_keys),
    }
    return combined, diagnostics


def aggregate_complete_traffic_hourly() -> Dict[str, Any]:
    """Execute complete hourly aggregation across all 36 monthly traffic partitions."""
    print("=" * 80)
    print("PHASE 2.2: TRAFFIC TEMPORAL AGGREGATION TO HOURLY LINK-LEVEL DATA")
    print("=" * 80)

    ALIGNED_DIR.mkdir(parents=True, exist_ok=True)

    monthly_files = sorted(list(INTERIM_TRAFFIC_MONTHLY_DIR.glob("traffic_speedmap_*.parquet")))
    if not monthly_files:
        raise FileNotFoundError(f"No monthly files found in {INTERIM_TRAFFIC_MONTHLY_DIR}")

    print(f"Discovered {len(monthly_files)} monthly partitions to aggregate.")
    t_start = time.time()

    all_monthly_aggs: List[pd.DataFrame] = []

    for idx, mf in enumerate(monthly_files, 1):
        t0 = time.time()
        agg_m = process_month(mf)
        elapsed = time.time() - t0
        all_monthly_aggs.append(agg_m)
        print(f"[{idx:02d}/36] Processed {mf.name:<32} -> {len(agg_m):>7,} link-hours ({elapsed:.2f}s)")

    print(f"\nConcatenating and reconciling {len(all_monthly_aggs)} monthly aggregations...")
    df_concat = pd.concat(all_monthly_aggs, ignore_index=True)
    df_all_hourly, dedup_diag = consolidate_monthly_link_hours(df_concat)
    print(f"Reconciliation summary: {dedup_diag}")

    total_time = time.time() - t_start
    print(f"Aggregation completed in {total_time:.2f}s.")
    print(f"Total aggregated link-hour rows: {len(df_all_hourly):,}")
    print(f"Unique road links: {df_all_hourly['link_id'].nunique()}")
    print(f"Unique hourly timestamps: {df_all_hourly['hourly_timestamp'].nunique():,}")

    # Write consolidated Parquet
    print(f"Serializing to: {OUTPUT_HOURLY_TRAFFIC_PATH}...")
    df_all_hourly.to_parquet(
        OUTPUT_HOURLY_TRAFFIC_PATH,
        index=False,
        engine="pyarrow",
        compression="snappy"
    )
    file_size_mb = OUTPUT_HOURLY_TRAFFIC_PATH.stat().st_size / (1024 * 1024)
    print(f"Saved {OUTPUT_HOURLY_TRAFFIC_PATH.name} ({file_size_mb:.2f} MB)")

    # Quality and coverage audit
    summary = {
        "report_title": "Traffic Temporal Hourly Aggregation Summary",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "input_partitions": len(monthly_files),
        "deduplication_diagnostics": dedup_diag,
        "total_link_hour_rows": len(df_all_hourly),
        "unique_road_links": int(df_all_hourly["link_id"].nunique()),
        "unique_hourly_timestamps": int(df_all_hourly["hourly_timestamp"].nunique()),
        "speed_min_kmh": float(df_all_hourly["traffic_speed_hourly"].min()),
        "speed_max_kmh": float(df_all_hourly["traffic_speed_hourly"].max()),
        "speed_mean_kmh": float(round(df_all_hourly["traffic_speed_hourly"].mean(), 2)),
        "congestion_min": float(df_all_hourly["traffic_congestion_hourly"].min()),
        "congestion_max": float(df_all_hourly["traffic_congestion_hourly"].max()),
        "congestion_mean": float(round(df_all_hourly["traffic_congestion_hourly"].mean(), 4)),
        "mean_observations_per_link_hour": float(round(df_all_hourly["observation_count"].mean(), 1)),
        "sufficient_observation_link_hours_pct": float(
            round(df_all_hourly["is_sufficient_observations"].mean() * 100.0, 2)
        ),
        "file_size_mb": round(file_size_mb, 2),
        "execution_time_seconds": round(total_time, 2)
    }

    with open(OUTPUT_SUMMARY_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Saved audit summary to: {OUTPUT_SUMMARY_JSON}")

    return summary


if __name__ == "__main__":
    aggregate_complete_traffic_hourly()
