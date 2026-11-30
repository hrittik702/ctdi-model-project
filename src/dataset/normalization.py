"""Feature normalization engine for multi-modal air pollution imputation.

Fits normalization statistics strictly on the training partition (2019-01-01 to 2021-02-05)
to guarantee zero data leakage into validation or test partitions.

Supports:
- Standard Z-Score Normalization ((x - mean) / std) [PRIMARY CANONICAL CONTRACT]
- Min-Max Scaling to [0, 1] [ABLATION CONTRACT]
- Robust Scaling ((x - median) / IQR) [ABLATION CONTRACT]
- Log1p scaling for zero-inflated rainfall [ABLATION CONTRACT]
- Circular decomposition for wind direction: sin(theta), cos(theta) [ABLATION CONTRACT]
- Exact back-transformation (denormalization)
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FROZEN_PACKAGE_DIR = PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0"
DEFAULT_FROZEN_STATS_PATH = FROZEN_PACKAGE_DIR / "metadata" / "normalization_stats.json"
DEFAULT_NORMALIZATION_ARTIFACT_PATH = PROJECT_ROOT / "configs" / "hk_normalization_stats_v1.json"


CANONICAL_13_CHANNELS = [
    "pm25",                # 0: PM2.5 (ug/m3)
    "pm10",                # 1: PM10 (ug/m3)
    "no2",                 # 2: NO2 (ug/m3)
    "so2",                 # 3: SO2 (ug/m3)
    "o3",                  # 4: O3 (ug/m3)
    "pressure",            # 5: Surface atmospheric pressure (hPa)
    "relative_humidity",   # 6: Relative humidity (%)
    "temperature",         # 7: Ambient temperature (deg C)
    "rainfall",            # 8: Hourly rainfall accumulation (mm/h)
    "wind_direction",      # 9: Wind direction (compass degrees 1-360)
    "wind_speed",          # 10: Wind speed (m/s)
    "traffic_speed",       # 11: Corridor traffic speed (km/h)
    "traffic_congestion",  # 12: Speed saturation / congestion index [0, 1]
]

POLLUTANT_CHANNELS = ["pm25", "pm10", "no2", "so2", "o3"]
MET_CHANNELS = ["pressure", "relative_humidity", "temperature", "rainfall", "wind_direction", "wind_speed"]
TRAFFIC_CHANNELS = ["traffic_speed", "traffic_congestion"]


def compute_channel_stats_from_values(
    values: np.ndarray,
    *,
    channel_name: str,
) -> Dict[str, Any]:
    """Compute canonical Train-split summary and scaling statistics for one channel."""
    arr = np.asarray(values, dtype=np.float64)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        raise ValueError(f"Cannot compute normalization stats for empty channel '{channel_name}'.")

    s = pd.Series(arr)
    mean_val = float(s.mean())
    std_val = float(s.std(ddof=1)) if arr.size > 1 else 0.0
    if not np.isfinite(std_val) or std_val < 1e-6:
        std_val = 1.0

    q25 = float(s.quantile(0.25))
    median_val = float(s.median())
    q75 = float(s.quantile(0.75))
    iqr_val = float(q75 - q25)
    if not np.isfinite(iqr_val) or iqr_val < 1e-6:
        iqr_val = 1.0

    min_val = float(s.min())
    max_val = float(s.max())
    if max_val - min_val < 1e-6:
        max_val = min_val + 1.0

    ch_stats: Dict[str, Any] = {
        "mean": mean_val,
        "std": std_val,
        "median": median_val,
        "iqr": iqr_val,
        "q25": q25,
        "q75": q75,
        "min": min_val,
        "max": max_val,
        "valid_count": int(arr.size),
    }

    if channel_name == "rainfall":
        s_log = np.log1p(np.clip(s, 0.0, None))
        log_std = float(s_log.std(ddof=1)) if arr.size > 1 else 0.0
        ch_stats["log1p_mean"] = float(s_log.mean())
        ch_stats["log1p_std"] = log_std if np.isfinite(log_std) and log_std > 1e-6 else 1.0

    return ch_stats


class FeatureNormalizer:
    """Computes, stores, and applies normalization statistics strictly on training data."""

    def __init__(self, stats: Optional[Dict[str, Any]] = None):
        """Initialize normalizer with existing statistics or empty dictionary."""
        self.stats: Dict[str, Any] = stats or {}
        self.is_fitted: bool = bool(stats and "channels" in stats)

    def _resolve_target_channels(
        self,
        c_dim: int,
        channels: Optional[Sequence[Union[int, str]]],
    ) -> List[str]:
        """Resolve ordered channel names matching the trailing tensor dimension."""
        available = self.stats.get("channels", {})
        if channels is None:
            if "channel_order" in self.stats:
                expected = [str(ch) for ch in self.stats["channel_order"]]
                if len(expected) != c_dim:
                    raise ValueError(
                        f"channels is None but last dimension is {c_dim} (expected {len(expected)})"
                    )
                return expected
            if c_dim != 13:
                raise ValueError(f"Expected last dimension 13, got {c_dim}")
            return list(CANONICAL_13_CHANNELS)

        if len(channels) != c_dim:
            raise ValueError(f"Length of channels ({len(channels)}) != last dim ({c_dim})")
        resolved = [
            CANONICAL_13_CHANNELS[ch] if isinstance(ch, int) else str(ch)
            for ch in channels
        ]
        missing = [ch for ch in resolved if ch not in available]
        if missing:
            raise ValueError(
                f"Unavailable channel statistics {missing}; available channels: {sorted(available.keys())}"
            )
        return resolved

    def fit_from_dataframe(self, train_df: pd.DataFrame) -> Dict[str, Any]:
        """Fit normalization parameters on training split dataframe.

        Args:
            train_df: DataFrame containing canonical channels for training timestamps only.

        Returns:
            Dictionary of computed statistics.
        """
        stats_dict: Dict[str, Any] = {
            "num_samples": int(len(train_df)),
            "channel_order": list(CANONICAL_13_CHANNELS),
            "channels": {},
        }

        for ch in CANONICAL_13_CHANNELS:
            ch_stats = compute_channel_stats_from_values(
                train_df[ch].to_numpy(dtype=np.float64),
                channel_name=ch,
            )
            ch_stats.pop("valid_count", None)
            stats_dict["channels"][ch] = ch_stats

        self.stats = stats_dict
        self.is_fitted = True
        return self.stats

    def transform(
        self,
        data: np.ndarray,
        mode: str = "z_score",
        fill_nan_with: Optional[float] = 0.0,
        channels: Optional[Sequence[Union[int, str]]] = None,
    ) -> np.ndarray:
        """Normalize input array of shape (..., C).

        Args:
            data: Array with last dimension equal to 13 or len(channels).
            mode: 'z_score' (PRIMARY), 'min_max', 'robust', or 'log1p'.
            fill_nan_with: Value to fill NaNs with (e.g. 0.0 for masked inputs), or None.
            channels: Optional explicit channel names or canonical 13-channel indices for subsets (C < 13).

        Returns:
            Normalized array of identical shape.
        """
        if not self.is_fitted:
            raise RuntimeError("FeatureNormalizer is not fitted. Call fit() or load() first.")

        norm_data = np.copy(data).astype(np.float32)
        c_dim = norm_data.shape[-1]
        target_channels = self._resolve_target_channels(c_dim, channels)

        for idx, ch in enumerate(target_channels):
            ch_s = self.stats["channels"][ch]
            col = norm_data[..., idx]

            if mode == "z_score":
                col_norm = (col - ch_s["mean"]) / ch_s["std"]
            elif mode == "min_max":
                col_norm = (col - ch_s["min"]) / (ch_s["max"] - ch_s["min"])
            elif mode == "robust":
                col_norm = (col - ch_s["median"]) / ch_s["iqr"]
            elif mode == "log1p":
                if ch == "rainfall":
                    col_safe = np.clip(col, 0.0, None)
                    col_log = np.log1p(col_safe)
                    col_norm = (col_log - ch_s["log1p_mean"]) / ch_s["log1p_std"]
                else:
                    col_norm = (col - ch_s["mean"]) / ch_s["std"]
            else:
                raise ValueError(
                    f"Unknown normalization mode: {mode}. Expected 'z_score', 'min_max', 'robust', or 'log1p'."
                )

            if fill_nan_with is not None:
                col_norm = np.nan_to_num(col_norm, nan=fill_nan_with)

            norm_data[..., idx] = col_norm

        return norm_data

    def denormalize(
        self,
        norm_data: np.ndarray,
        mode: str = "z_score",
        channels: Optional[Sequence[Union[int, str]]] = None,
    ) -> np.ndarray:
        """Back-transform normalized data to original physical units.

        Args:
            norm_data: Array of shape (..., C).
            mode: Normalization mode used ('z_score', 'min_max', 'robust', or 'log1p').
            channels: If C < 13 (e.g., criteria pollutants C=5 or HK-B C=11), list of channel names or indices.
                      If None, uses stats['channel_order'] when available or all 13 canonical channels.

        Returns:
            Denormalized array in original physical units.
        """
        if not self.is_fitted:
            raise RuntimeError("FeatureNormalizer is not fitted.")

        orig_data = np.copy(norm_data).astype(np.float32)
        c_dim = orig_data.shape[-1]
        target_channels = self._resolve_target_channels(c_dim, channels)

        for idx, ch in enumerate(target_channels):
            ch_s = self.stats["channels"][ch]
            col = orig_data[..., idx]

            if mode == "z_score":
                col_orig = col * ch_s["std"] + ch_s["mean"]
            elif mode == "min_max":
                col_orig = col * (ch_s["max"] - ch_s["min"]) + ch_s["min"]
            elif mode == "robust":
                col_orig = col * ch_s["iqr"] + ch_s["median"]
            elif mode == "log1p":
                if ch == "rainfall":
                    col_unnorm_log = col * ch_s["log1p_std"] + ch_s["log1p_mean"]
                    col_orig = np.expm1(col_unnorm_log)
                    col_orig = np.clip(col_orig, 0.0, None)
                else:
                    col_orig = col * ch_s["std"] + ch_s["mean"]
            else:
                raise ValueError(f"Unknown normalization mode: {mode}")

            orig_data[..., idx] = col_orig

        return orig_data

    def transform_circular_wind(self, data: np.ndarray) -> np.ndarray:
        """Expand 13-channel tensor to 14 channels by decomposing wind_direction into sin & cos.
        
        Preserves channels 0..8 unchanged.
        Channel 9 (wind_direction degrees) becomes:
            New Channel 9: sin(2 * pi * wd / 360)
            New Channel 10: cos(2 * pi * wd / 360)
        Channels 10..12 (wind_speed, traffic_speed, traffic_congestion) become channels 11..13.
        
        Args:
            data: Array of shape (..., 13).
            
        Returns:
            Array of shape (..., 14).
        """
        if data.shape[-1] != 13:
            raise ValueError(f"Expected last dimension 13, got {data.shape[-1]}")

        wd = data[..., 9]
        rad = np.radians(wd)
        sin_wd = np.sin(rad)
        cos_wd = np.cos(rad)

        parts = [
            data[..., 0:9],           # 0..8: pm25, pm10, no2, so2, o3, pres, rh, temp, rain
            sin_wd[..., np.newaxis],  # 9: sin(wd)
            cos_wd[..., np.newaxis],  # 10: cos(wd)
            data[..., 10:13],         # 11..13: wind_speed, traffic_speed, traffic_congestion
        ]
        return np.concatenate(parts, axis=-1)

    def save(self, filepath: Union[str, Path]):
        """Save fitted statistics to JSON file."""
        p = Path(filepath)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, indent=2)

    @classmethod
    def load(cls, filepath: Union[str, Path]) -> "FeatureNormalizer":
        """Load fitted statistics from JSON file."""
        p = Path(filepath)
        if not p.exists():
            raise FileNotFoundError(f"Statistics file not found: {p}")
        with open(p, "r", encoding="utf-8") as f:
            stats = json.load(f)
        return cls(stats=stats)


def _extract_unique_train_station_hours(
    x_train: np.ndarray,
    window_ids: np.ndarray,
    station_ids: np.ndarray,
    window_metadata_df: pd.DataFrame,
    channel_names: Sequence[str],
) -> Tuple[pd.DataFrame, np.ndarray]:
    """Deduplicate overlapping (N, T, C) train windows onto unique (station_id, timestamp) rows."""
    if x_train.ndim != 3:
        raise ValueError(f"Expected 3D train window tensor, got shape {x_train.shape}")
    n_win, win_len, n_ch = x_train.shape
    if len(channel_names) != n_ch:
        raise ValueError(f"channel_names length ({len(channel_names)}) != tensor C ({n_ch})")

    meta_idx = window_metadata_df.set_index("window_id")
    meta_aligned = meta_idx.loc[np.asarray(window_ids, dtype=np.int64)]
    splits = set(meta_aligned["temporal_split"].astype(str).unique().tolist())
    if splits != {"train"}:
        raise ValueError(
            f"Strict train-only normalization invariant violated: found splits {sorted(splits)} in train set."
        )

    starts_h = pd.to_datetime(meta_aligned["start_timestamp"].values).to_numpy(dtype="datetime64[h]")
    hours_2d = starts_h[:, None] + np.arange(win_len, dtype=np.int64)[None, :].astype("timedelta64[h]")
    st_2d = np.repeat(np.asarray(station_ids, dtype=np.int64)[:, None], win_len, axis=1)

    flat_hours = hours_2d.reshape(-1)
    flat_stations = st_2d.reshape(-1)
    flat_vals = x_train.reshape(-1, n_ch)

    df_keys = pd.DataFrame({"station_id": flat_stations, "hour": flat_hours})
    first_mask = ~df_keys.duplicated(keep="first").to_numpy()

    unique_df = df_keys.loc[first_mask].reset_index(drop=True)
    unique_vals = flat_vals[first_mask]
    return unique_df, unique_vals


def _compute_stats_entry_for_config(
    cfg: Any,
    frozen_stats: Dict[str, Any],
    *,
    train_x_raw: Optional[np.ndarray],
    train_window_ids: Optional[np.ndarray],
    train_station_ids: Optional[np.ndarray],
    window_metadata_df: Optional[pd.DataFrame],
    anomaly_spec: Optional[Dict[str, Any]],
    local_station_ids: Optional[Sequence[int]],
) -> Dict[str, Any]:
    """Compute/assemble one configuration's normalization stats dict (strictly train split)."""
    selected = list(cfg.feature_names)
    applied_tx = list(cfg.applied_transformations)

    if not applied_tx:
        channels_stats = {
            ch: dict(frozen_stats["channels"][ch])
            for ch in selected
        }
        entry = {
            "config_id": cfg.config_id,
            "channel_order": selected,
            "num_channels": len(selected),
            "applied_transformations": applied_tx,
            "fit_split": "train",
            "num_train_windows": int(frozen_stats.get("num_samples", 294160)),
            "wind_speed_unit": "m/s",
            "source_reuse_note": (
                "Preserves verified Dataset v1.0 normalization_stats.json values verbatim for untouched channels."
            ),
            "channels": channels_stats,
        }
        canonical_payload = json.dumps(entry["channels"], sort_keys=True).encode("utf-8")
        entry["stats_sha256"] = hashlib.sha256(canonical_payload).hexdigest()
        return entry

    if (
        train_x_raw is None
        or train_window_ids is None
        or train_station_ids is None
        or window_metadata_df is None
    ):
        raise ValueError(
            f"Configuration '{cfg.config_id}' has runtime transformations {applied_tx} and requires train tensors."
        )

    from src.dataset.transformations import (
        LOCAL_RADIUS_MASK_ID,
        TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,
        apply_local_radius_traffic_mask,
        apply_traffic_double_aggregation_fix,
    )

    meta_idx = window_metadata_df.set_index("window_id")
    meta_aligned = meta_idx.loc[np.asarray(train_window_ids, dtype=np.int64)]
    window_starts = meta_aligned["start_timestamp"].astype(str).tolist()
    split_labels = meta_aligned["temporal_split"].astype(str).tolist()

    # Slice to config's source channel indices before transforming to keep peak memory small
    x_cfg = np.array(train_x_raw[:, :, list(cfg.source_channel_indices)], copy=True)
    applied_so_far: tuple = ()

    if TRAFFIC_DOUBLE_AGGREGATION_FIX_ID in applied_tx:
        x_cfg, applied_so_far, _ = apply_traffic_double_aggregation_fix(
            x_cfg,
            window_starts,
            selected,
            applied_transformations=applied_so_far,
            anomaly_spec=anomaly_spec,
            split_labels=split_labels,
        )

    if LOCAL_RADIUS_MASK_ID in applied_tx:
        x_cfg, _, applied_so_far, _ = apply_local_radius_traffic_mask(
            x_cfg,
            train_station_ids,
            selected,
            local_station_ids=local_station_ids,
            applied_transformations=applied_so_far,
        )

    unique_df, unique_vals = _extract_unique_train_station_hours(
        x_cfg,
        train_window_ids,
        train_station_ids,
        window_metadata_df,
        selected,
    )

    channels_stats: Dict[str, Any] = {}
    valid_counts: Dict[str, int] = {}
    for col_idx, ch in enumerate(selected):
        if ch in TRAFFIC_CHANNELS:
            ch_stats = compute_channel_stats_from_values(unique_vals[:, col_idx], channel_name=ch)
            valid_counts[ch] = int(ch_stats.pop("valid_count"))
            channels_stats[ch] = ch_stats
        else:
            channels_stats[ch] = dict(frozen_stats["channels"][ch])

    entry = {
        "config_id": cfg.config_id,
        "channel_order": selected,
        "num_channels": len(selected),
        "applied_transformations": list(applied_so_far),
        "fit_split": "train",
        "num_train_windows": int(x_cfg.shape[0]),
        "num_unique_train_station_hours": int(len(unique_df)),
        "recomputed_traffic_valid_station_hours": valid_counts,
        "wind_speed_unit": "m/s",
        "source_reuse_note": (
            "Retains verified frozen Dataset v1.0 stats for untouched channels 0..10; "
            "recomputes traffic_speed and traffic_congestion strictly on unique train station-hours after runtime corrections."
        ),
        "channels": channels_stats,
    }
    canonical_payload = json.dumps(entry["channels"], sort_keys=True).encode("utf-8")
    entry["stats_sha256"] = hashlib.sha256(canonical_payload).hexdigest()
    return entry


def _load_train_split_arrays(pkg_dir: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Load training tensor, window_id, station_id, and window metadata from Dataset v1.0 layout."""
    train_dir = pkg_dir / "train"
    with np.load(train_dir / "X_train.npz") as npz:
        x_key = "X" if "X" in npz.files else "x"
        train_x_raw = npz[x_key]
        train_wids = npz["window_id"] if "window_id" in npz.files else np.load(train_dir / "window_ids.npy")
        train_sids = npz["station_id"] if "station_id" in npz.files else np.load(train_dir / "station_ids.npy")

    meta_pq = pkg_dir / "metadata" / "window_metadata.parquet"
    meta_csv = pkg_dir / "metadata" / "window_metadata.csv"
    if meta_pq.exists():
        meta_df = pd.read_parquet(meta_pq)
    elif meta_csv.exists():
        meta_df = pd.read_csv(meta_csv)
    else:
        raise FileNotFoundError(f"Neither {meta_pq} nor {meta_csv} exists.")
    return train_x_raw, train_wids, train_sids, meta_df


def build_configuration_normalization_stats(
    config_id: Optional[str] = None,
    *,
    dataset_dir: Optional[Path] = None,
    anomaly_spec: Optional[Dict[str, Any]] = None,
    local_station_ids: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Compute or assemble verified train-only normalization statistics for one dataset configuration."""
    from src.dataset.configurations import resolve_configuration

    pkg_dir = Path(dataset_dir) if dataset_dir is not None else FROZEN_PACKAGE_DIR
    schema_path = pkg_dir / "metadata" / "channel_schema.csv"
    stats_path = pkg_dir / "metadata" / "normalization_stats.json"
    cfg = resolve_configuration(config_id, schema_path=schema_path)
    frozen_stats = json.loads(stats_path.read_text(encoding="utf-8"))

    if not cfg.applied_transformations:
        return _compute_stats_entry_for_config(
            cfg,
            frozen_stats,
            train_x_raw=None,
            train_window_ids=None,
            train_station_ids=None,
            window_metadata_df=None,
            anomaly_spec=None,
            local_station_ids=None,
        )

    train_x_raw, train_wids, train_sids, meta_df = _load_train_split_arrays(pkg_dir)

    return _compute_stats_entry_for_config(
        cfg,
        frozen_stats,
        train_x_raw=train_x_raw,
        train_window_ids=train_wids,
        train_station_ids=train_sids,
        window_metadata_df=meta_df,
        anomaly_spec=anomaly_spec,
        local_station_ids=local_station_ids,
    )


def build_all_normalization_artifacts(
    *,
    dataset_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
    anomaly_spec: Optional[Dict[str, Any]] = None,
    local_station_ids: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Build and persist `configs/hk_normalization_stats_v1.json` for all registered configs."""
    from src.dataset.configurations import DEFAULT_CONFIGURATION_ID, build_configuration_registry
    from src.dataset.transformations import load_traffic_anomaly_spec, resolve_local_coverage_stations

    pkg_dir = Path(dataset_dir) if dataset_dir is not None else FROZEN_PACKAGE_DIR
    schema_path = pkg_dir / "metadata" / "channel_schema.csv"
    stats_path = pkg_dir / "metadata" / "normalization_stats.json"
    registry = build_configuration_registry(schema_path=schema_path)
    frozen_stats_bytes = stats_path.read_bytes()
    frozen_stats = json.loads(frozen_stats_bytes.decode("utf-8"))

    resolved_anom = anomaly_spec if anomaly_spec is not None else load_traffic_anomaly_spec()
    resolved_local_ids = (
        list(local_station_ids)
        if local_station_ids is not None
        else resolve_local_coverage_stations()["covered_station_ids"]
    )

    train_x_raw, train_wids, train_sids, meta_df = _load_train_split_arrays(pkg_dir)

    configs_out: Dict[str, Any] = {}
    for cid, cfg in registry.items():
        configs_out[cid] = _compute_stats_entry_for_config(
            cfg,
            frozen_stats,
            train_x_raw=train_x_raw,
            train_window_ids=train_wids,
            train_station_ids=train_sids,
            window_metadata_df=meta_df,
            anomaly_spec=resolved_anom,
            local_station_ids=resolved_local_ids,
        )

    artifact: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "approved_decisions": ["D01", "D02", "D03", "D04", "D05", "D07", "D10"],
        "default_configuration": DEFAULT_CONFIGURATION_ID,
        "source_dataset_name": "CTDI_AirPollution_TrainingDataset_v1.0",
        "source_normalization_stats_sha256": hashlib.sha256(frozen_stats_bytes).hexdigest(),
        "anomaly_timestamp_list_sha256": resolved_anom["timestamp_list_sha256"],
        "fit_split_strictly": "train",
        "fit_date_range": "2019-01-01 00:00:00 to 2021-02-05 23:00:00",
        "wind_speed_canonical_unit": "m/s",
        "primary_scaling_mode": "z_score",
        "supported_ablation_modes": ["log1p", "min_max", "robust"],
        "configurations": configs_out,
    }

    target_out = Path(output_path) if output_path is not None else DEFAULT_NORMALIZATION_ARTIFACT_PATH
    target_out.parent.mkdir(parents=True, exist_ok=True)
    target_out.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    return artifact


def load_configuration_normalizer(
    config_id: Optional[str] = None,
    *,
    stats_artifact_path: Optional[Path] = None,
) -> FeatureNormalizer:
    """Load fitted train-only FeatureNormalizer for the requested config (default: 'hk-b')."""
    from src.dataset.configurations import resolve_configuration

    cfg = resolve_configuration(config_id)
    artifact_path = Path(stats_artifact_path) if stats_artifact_path is not None else DEFAULT_NORMALIZATION_ARTIFACT_PATH
    if not artifact_path.exists():
        raise FileNotFoundError(
            f"Configuration normalization artifact not found: {artifact_path}. "
            "Run build_all_normalization_artifacts() first."
        )
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    configs_map = artifact.get("configurations", {})
    if cfg.config_id not in configs_map:
        raise KeyError(
            f"Configuration '{cfg.config_id}' missing from normalization artifact {artifact_path}"
        )
    return FeatureNormalizer(stats=configs_map[cfg.config_id])
