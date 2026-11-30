"""Versioned runtime transformations and provenance guards for Hong Kong Dataset v1.0.

Implements approved research decisions D04, D05, and D10:
- `hk-traffic-double-aggregation-fix-v1`: Evidence-supported deterministic `/2.0` correction
  across the exact 36 timestamps (576 unique station-hours: 35 month-end 23:00 transitions
  plus 2020-09-30 13:00) where Phase 2 monthly aggregation + unnormalized IDW summing doubled
  both `traffic_speed` and `traffic_congestion`.
- `hk-local-radius-traffic-mask-v1`: Experimental coverage-masked variant for stations >10 km
  from georeferenced harbour links (sets unavailable traffic to NaN & mask bit to 0).
- Explicit idempotence checks prevent any transformation from running twice on the same tensor.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIGS_DIR = PROJECT_ROOT / "configs"
DEFAULT_ANOMALY_ARTIFACT_PATH = CONFIGS_DIR / "hk_traffic_anomaly_timestamps_v1.json"
EVIDENCE_TIMESTAMPS_CSV = (
    PROJECT_ROOT
    / "research"
    / "recovery"
    / "phase-4b-r"
    / "4b-r-4a"
    / "analysis"
    / "s02_doubled_timestamps.csv"
)
RAW_STATION_META_CSV = PROJECT_ROOT / "data" / "raw" / "station_metadata" / "air_quality_stations.csv"
RAW_TRAFFIC_LINKS_CSV = PROJECT_ROOT / "data" / "raw" / "traffic" / "traffic-speed-info.csv"
FROZEN_MANIFEST_JSON = (
    PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0" / "dataset_manifest.json"
)

TRAFFIC_DOUBLE_AGGREGATION_FIX_ID = "hk-traffic-double-aggregation-fix-v1"
TRAFFIC_DOUBLE_AGGREGATION_FIX_VERSION = "1.0.0"
TRAFFIC_CORRECTION_FACTOR = 2.0

LOCAL_RADIUS_MASK_ID = "hk-local-radius-traffic-mask-v1"
LOCAL_RADIUS_MASK_VERSION = "1.0.0"
LOCAL_RADIUS_KM = 10.0


def compute_timestamp_list_sha256(timestamps: Sequence[str]) -> str:
    """Compute canonical SHA-256 checksum over newline-joined sorted timestamp strings."""
    canonical = "\n".join(sorted(str(ts).strip() for ts in timestamps))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_traffic_anomaly_artifact(
    *,
    evidence_csv_path: Optional[Path] = None,
    manifest_json_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build or verify the versioned 36-timestamp traffic correction artifact from Phase 4B-R.4A evidence."""
    csv_path = Path(evidence_csv_path) if evidence_csv_path is not None else EVIDENCE_TIMESTAMPS_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"Phase 4B-R.4A traffic anomaly evidence CSV not found: {csv_path}")

    df = pd.read_csv(csv_path)
    if "timestamp" not in df.columns:
        raise ValueError(f"Expected 'timestamp' column in {csv_path}")
    timestamps = sorted(df["timestamp"].astype(str).str.strip().tolist())
    if len(timestamps) != 36:
        raise ValueError(f"Expected 36 affected timestamps in {csv_path}, found {len(timestamps)}")

    m_path = Path(manifest_json_path) if manifest_json_path is not None else FROZEN_MANIFEST_JSON
    manifest_sha = None
    source_ver = "1.0.0"
    if m_path.exists():
        manifest_sha = hashlib.sha256(m_path.read_bytes()).hexdigest()
        source_ver = json.loads(m_path.read_text(encoding="utf-8")).get("version", "1.0.0")

    per_split_hours = (
        df.groupby("split")["n_stations"].sum().astype(int).to_dict()
        if {"split", "n_stations"}.issubset(df.columns)
        else {}
    )

    artifact: Dict[str, Any] = {
        "transformation_id": TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,
        "transformation_version": TRAFFIC_DOUBLE_AGGREGATION_FIX_VERSION,
        "approved_decision": "D04",
        "source_dataset_name": "CTDI_AirPollution_TrainingDataset_v1.0",
        "source_dataset_version": source_ver,
        "source_manifest_sha256": manifest_sha,
        "affected_features": ["traffic_speed", "traffic_congestion"],
        "correction_operation": "divide_by_factor",
        "correction_factor": TRAFFIC_CORRECTION_FACTOR,
        "exact_affected_timestamps_count": len(timestamps),
        "month_end_23h_count": int(sum(1 for t in timestamps if t.endswith("23:00:00"))),
        "extra_timestamps": [t for t in timestamps if not t.endswith("23:00:00")],
        "expected_unique_station_hours": int(df["n_stations"].sum()) if "n_stations" in df.columns else 576,
        "per_split_unique_station_hours": per_split_hours,
        "timestamp_list_sha256": compute_timestamp_list_sha256(timestamps),
        "affected_timestamps": timestamps,
        "investigation_evidence": (
            "Phase 4B-R.4A empirical audit: research/recovery/phase-4b-r/4b-r-4a/analysis/s02_doubled_timestamps.csv "
            "and 01-traffic-scientific-investigation.md"
        ),
        "scientific_limitation": (
            "Evidence-supported runtime reconstruction correcting 2.0x duplicate monthly aggregation in frozen Dataset v1.0; "
            "NOT an independent byte-level re-extraction from the unavailable 36-month upstream TD Speedmap ZIP archives."
        ),
    }

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    return artifact


def load_traffic_anomaly_spec(spec_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and checksum-verify the 36-timestamp anomaly specification."""
    target = Path(spec_path) if spec_path is not None else DEFAULT_ANOMALY_ARTIFACT_PATH
    if target.exists():
        spec = json.loads(target.read_text(encoding="utf-8"))
        actual_sha = compute_timestamp_list_sha256(spec["affected_timestamps"])
        if actual_sha != spec.get("timestamp_list_sha256"):
            raise ValueError(
                f"Corrupted timestamp checksum in {target}: expected {spec.get('timestamp_list_sha256')}, got {actual_sha}"
            )
        # Cross-verify against R.4A evidence CSV if present on disk
        if EVIDENCE_TIMESTAMPS_CSV.exists():
            ev_df = pd.read_csv(EVIDENCE_TIMESTAMPS_CSV)
            ev_sha = compute_timestamp_list_sha256(ev_df["timestamp"].astype(str).tolist())
            if ev_sha != actual_sha:
                raise ValueError(
                    f"Mismatch between {target} ({actual_sha}) and Phase 4B-R.4A evidence CSV ({ev_sha})."
                )
        return spec

    return build_traffic_anomaly_artifact()


def _timestamps_to_hour64(ts_values: Sequence[str]) -> np.ndarray:
    parsed = pd.to_datetime(list(ts_values))
    return parsed.values.astype("datetime64[h]")


def apply_traffic_double_aggregation_fix(
    data: np.ndarray,
    window_starts: Sequence[Any],
    channel_names: Sequence[str],
    *,
    applied_transformations: Optional[Sequence[str]] = None,
    anomaly_spec: Optional[Dict[str, Any]] = None,
    split_labels: Optional[Sequence[str]] = None,
) -> Tuple[np.ndarray, Tuple[str, ...], Dict[str, Any]]:
    """Deterministically halve exact affected traffic cells across 3D window tensor `(N, T, C)`.

    Raises RuntimeError if `hk-traffic-double-aggregation-fix-v1` is already recorded in
    `applied_transformations` (strict non-value-based idempotence guard).
    """
    prior = tuple(applied_transformations or ())
    if TRAFFIC_DOUBLE_AGGREGATION_FIX_ID in prior:
        raise RuntimeError(
            f"Transformation '{TRAFFIC_DOUBLE_AGGREGATION_FIX_ID}' has already been applied; refusing duplicate execution."
        )

    if data.ndim != 3:
        raise ValueError(f"Expected 3D window tensor (N, T, C), got shape {data.shape}")
    n_win, win_len, n_ch = data.shape
    if len(window_starts) != n_win:
        raise ValueError(f"window_starts length ({len(window_starts)}) != N ({n_win})")
    if len(channel_names) != n_ch:
        raise ValueError(f"channel_names length ({len(channel_names)}) != C ({n_ch})")

    ch_idx_map = {str(name): idx for idx, name in enumerate(channel_names)}
    traffic_indices = [ch_idx_map[n] for n in ("traffic_speed", "traffic_congestion") if n in ch_idx_map]
    if not traffic_indices:
        raise ValueError("Cannot apply traffic fix: neither 'traffic_speed' nor 'traffic_congestion' in channel_names.")

    spec = anomaly_spec if anomaly_spec is not None else load_traffic_anomaly_spec()
    anom_hours = _timestamps_to_hour64(spec["affected_timestamps"])

    starts_h = pd.to_datetime(window_starts).values.astype("datetime64[h]")
    cell_hours = starts_h[:, None] + np.arange(win_len, dtype=np.int64)[None, :].astype("timedelta64[h]")
    affected_mask_2d = np.isin(cell_hours, anom_hours)  # shape (N, T)

    out = np.array(data, copy=True)
    # Apply strictly only where values are finite (preserve natural NaNs verbatim)
    for ci in traffic_indices:
        slice_2d = out[:, :, ci]
        update_mask = affected_mask_2d & np.isfinite(slice_2d)
        slice_2d[update_mask] = slice_2d[update_mask] / TRAFFIC_CORRECTION_FACTOR

    affected_window_mask = affected_mask_2d.any(axis=1)
    matched_hours = cell_hours[affected_mask_2d]
    unique_matched_ts = int(len(np.unique(matched_hours)))

    finite_any_traffic = np.zeros_like(affected_mask_2d, dtype=bool)
    for ci in traffic_indices:
        finite_any_traffic |= affected_mask_2d & np.isfinite(data[:, :, ci])

    per_split_windows: Dict[str, int] = {}
    if split_labels is not None:
        s_arr = np.asarray(list(split_labels))
        for sp in np.unique(s_arr):
            per_split_windows[str(sp)] = int(np.sum(affected_window_mask & (s_arr == sp)))

    report = {
        "transformation_id": TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,
        "transformation_version": TRAFFIC_DOUBLE_AGGREGATION_FIX_VERSION,
        "timestamp_list_sha256": spec["timestamp_list_sha256"],
        "correction_factor": TRAFFIC_CORRECTION_FACTOR,
        "unique_affected_timestamps_matched": unique_matched_ts,
        "affected_windows": int(affected_window_mask.sum()),
        "affected_timesteps_valid": int(finite_any_traffic.sum()),
        "affected_cells_total": int(sum(int((affected_mask_2d & np.isfinite(data[:, :, ci])).sum()) for ci in traffic_indices)),
        "per_split_affected_windows": per_split_windows,
        "limitation": spec["scientific_limitation"],
    }
    return out, prior + (TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,), report


def resolve_local_coverage_stations(
    *,
    local_radius_km: float = LOCAL_RADIUS_KM,
    station_metadata_path: Optional[Path] = None,
    traffic_links_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute/verify which stations have >=1 georeferenced link within local_radius_km."""
    st_path = Path(station_metadata_path) if station_metadata_path is not None else RAW_STATION_META_CSV
    tr_path = Path(traffic_links_path) if traffic_links_path is not None else RAW_TRAFFIC_LINKS_CSV

    if st_path.exists() and tr_path.exists():
        from src.preprocessing.traffic_spatial_mapping import compute_spatial_weights

        _, df_summary = compute_spatial_weights(
            station_metadata_path=st_path,
            traffic_speed_info_path=tr_path,
        )
        local_ids = sorted(
            df_summary.loc[df_summary["nearest_link_km"] <= local_radius_km, "station_id"].astype(int).tolist()
        )
        remote_ids = sorted(
            df_summary.loc[df_summary["nearest_link_km"] > local_radius_km, "station_id"].astype(int).tolist()
        )
        distances = {
            int(r["station_id"]): float(r["nearest_link_km"])
            for _, r in df_summary.iterrows()
        }
        source = "computed_from_station_and_harbour_link_coordinates"
    else:
        raise FileNotFoundError(
            f"Cannot resolve local-radius coverage stations: expected {st_path} and {tr_path}."
        )

    return {
        "local_radius_km": float(local_radius_km),
        "covered_station_ids": local_ids,
        "remote_masked_station_ids": remote_ids,
        "nearest_harbour_link_km": distances,
        "resolution_source": source,
    }


def apply_local_radius_traffic_mask(
    data: np.ndarray,
    station_ids: Sequence[int],
    channel_names: Sequence[str],
    *,
    natural_mask: Optional[np.ndarray] = None,
    local_station_ids: Optional[Sequence[int]] = None,
    applied_transformations: Optional[Sequence[str]] = None,
) -> Tuple[np.ndarray, Optional[np.ndarray], Tuple[str, ...], Dict[str, Any]]:
    """Mask traffic channels as NaN/unavailable for stations lacking links within local radius (10 km).

    Never substitutes fabricated zeros for missing traffic. Raises RuntimeError if applied twice.
    """
    prior = tuple(applied_transformations or ())
    if LOCAL_RADIUS_MASK_ID in prior:
        raise RuntimeError(
            f"Transformation '{LOCAL_RADIUS_MASK_ID}' has already been applied; refusing duplicate execution."
        )

    if data.ndim != 3:
        raise ValueError(f"Expected 3D window tensor (N, T, C), got shape {data.shape}")
    if len(station_ids) != data.shape[0]:
        raise ValueError(f"station_ids length ({len(station_ids)}) != N ({data.shape[0]})")

    if local_station_ids is None:
        cov_info = resolve_local_coverage_stations()
        covered = set(cov_info["covered_station_ids"])
    else:
        covered = set(int(s) for s in local_station_ids)

    ch_idx_map = {str(name): idx for idx, name in enumerate(channel_names)}
    traffic_indices = [ch_idx_map[n] for n in ("traffic_speed", "traffic_congestion") if n in ch_idx_map]
    if not traffic_indices:
        raise ValueError("Cannot apply local traffic mask: no traffic channels found.")

    s_arr = np.asarray([int(s) for s in station_ids], dtype=np.int64)
    remote_win_mask = ~np.isin(s_arr, sorted(covered))

    out_data = np.array(data, copy=True)
    out_mask = np.array(natural_mask, copy=True) if natural_mask is not None else None

    for ci in traffic_indices:
        out_data[remote_win_mask, :, ci] = np.nan
        if out_mask is not None:
            out_mask[remote_win_mask, :, ci] = 0

    masked_stations = sorted(set(int(s) for s in s_arr[remote_win_mask]))
    report = {
        "transformation_id": LOCAL_RADIUS_MASK_ID,
        "transformation_version": LOCAL_RADIUS_MASK_VERSION,
        "local_radius_km": LOCAL_RADIUS_KM,
        "covered_station_count": len(covered),
        "remote_masked_station_ids": masked_stations,
        "masked_windows_count": int(remote_win_mask.sum()),
        "masked_traffic_cells": int(remote_win_mask.sum()) * data.shape[1] * len(traffic_indices),
        "semantic_note": (
            "Masks global harbour proxy outside 10 km as unavailable (NaN / mask=0); "
            "does NOT reconstruct unobserved local road speeds."
        ),
    }
    return out_data, out_mask, prior + (LOCAL_RADIUS_MASK_ID,), report
