"""Synchronized 16-station spatial-temporal PyTorch Dataset for Hong Kong CTDI research (D01-D10).

Enforces:
- Default Configuration B (`hk-b`, 11 channels: 5 pollutants + 6 ERA5 meteorology).
- Synchronized `[16, 24, C]` sample contract (`[B, 16, 24, C]` batches) ordered canonically by
  sorted `station_id` (`[66, 69, ..., 83]`) matching the validated `(16, 16)` distance matrix.
- Strict target-vs-input firewall so held-out evaluation cells are masked to NaN BEFORE normalization
  and replaced with `fill_value` in `x_observed`, making test target leakage impossible.
- Runtime idempotent application of `hk-traffic-double-aggregation-fix-v1` (D04) and optional
  `hk-local-radius-traffic-mask-v1` (D05) when `hk-c` or `hk-c-local-mask-v1` is explicitly selected,
  while leaving the frozen Dataset v1.0 directory bit-for-bit untouched (D10).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset

from src.dataset.configurations import (
    DEFAULT_CONFIGURATION_ID,
    FROZEN_PACKAGE_DIR,
    FeatureConfiguration,
    resolve_configuration,
)
from src.dataset.normalization import (
    DEFAULT_NORMALIZATION_ARTIFACT_PATH,
    FeatureNormalizer,
    build_configuration_normalization_stats,
    load_configuration_normalizer,
)
from src.dataset.spatial import (
    DEFAULT_SPATIAL_CONTRACT_PATH,
    HongKongSpatialContract,
    build_spatial_contract,
    build_synchronized_group_index,
)
from src.dataset.transformations import (
    DEFAULT_ANOMALY_ARTIFACT_PATH,
    LOCAL_RADIUS_MASK_ID,
    TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,
    apply_local_radius_traffic_mask,
    apply_traffic_double_aggregation_fix,
    load_traffic_anomaly_spec,
    resolve_local_coverage_stations,
)


SPLIT_FILE_MAP: Dict[str, Tuple[str, str, str]] = {
    "train": ("train", "X_train.npz", "M_natural_train.npz"),
    "val": ("validation", "X_val.npz", "M_natural_val.npz"),
    "validation": ("validation", "X_val.npz", "M_natural_val.npz"),
    "test": ("test", "X_test.npz", "M_natural_test.npz"),
}

BENCHMARK_SCENARIO_PATHS: Dict[str, str] = {
    "mcar_10": "masks/mcar/mcar_10.npz",
    "mcar_30": "masks/mcar/mcar_30.npz",
    "mcar_50": "masks/mcar/mcar_50.npz",
    "mcar_70": "masks/mcar/mcar_70.npz",
    "station_outage_1": "masks/station_outage/station_outage_1.npz",
    "station_outage_2": "masks/station_outage/station_outage_2.npz",
    "station_outage_4": "masks/station_outage/station_outage_4.npz",
    "station_outage_full": "masks/station_outage/station_outage_full.npz",
    "block_10": "masks/temporal_block/block_10.npz",
    "block_30": "masks/temporal_block/block_30.npz",
    "block_50": "masks/temporal_block/block_50.npz",
    "block_70": "masks/temporal_block/block_70.npz",
}


def resolve_benchmark_mask_path(scenario_name: str, dataset_dir: Optional[Path] = None) -> Path:
    """Resolve one of the 12 official frozen benchmark mask scenarios."""
    key = str(scenario_name).strip()
    if key not in BENCHMARK_SCENARIO_PATHS:
        raise ValueError(
            f"Unknown benchmark_scenario '{scenario_name}'. Expected one of {sorted(BENCHMARK_SCENARIO_PATHS)}."
        )
    pkg_dir = Path(dataset_dir) if dataset_dir is not None else FROZEN_PACKAGE_DIR
    mask_path = pkg_dir / BENCHMARK_SCENARIO_PATHS[key]
    if not mask_path.exists():
        raise FileNotFoundError(f"Benchmark mask file missing: {mask_path}")
    return mask_path


def to_model_inputs(batch_or_sample: Dict[str, Any]) -> Dict[str, Any]:
    """Strip ground-truth targets (`target_physical`) and held-out mask for zero-leakage forward passes."""
    allowed_keys = {
        "x_observed",
        "model_observation_mask",
        "natural_observation_mask",
        "station_ids",
        "distance_matrix",
        "window_ids",
        "window_start",
        "window_end",
        "group_index",
    }
    return {k: v for k, v in batch_or_sample.items() if k in allowed_keys}


class HongKongSpatialTemporalDataset(Dataset):
    """Canonical synchronized `[16, 24, C]` dataset over frozen Hong Kong Dataset v1.0.

    Default configuration is `hk-b` (11 channels: 5 pollutants + 6 ERA5 meteorology).
    Supports `hk-a`, `hk-b`, `hk-c`, `hk-c-local-mask-v1`, and audit-only `hk-v1.0-raw`.
    """

    def __init__(
        self,
        split: str = "train",
        config_id: Optional[str] = None,
        *,
        benchmark_scenario: Optional[str] = None,
        custom_evaluation_mask: Optional[np.ndarray] = None,
        normalize: bool = True,
        norm_mode: str = "z_score",
        fill_value: float = 0.0,
        return_tensors: str = "torch",
        dataset_dir: Optional[Path] = None,
        spatial_contract_path: Optional[Path] = None,
        stats_artifact_path: Optional[Path] = None,
        anomaly_artifact_path: Optional[Path] = None,
        strict_target_check: bool = True,
    ):
        split_key = str(split).strip().lower()
        if split_key not in SPLIT_FILE_MAP:
            raise ValueError(f"Unsupported split '{split}'. Expected one of ['train', 'val', 'test'].")
        self.split = "val" if split_key == "validation" else split_key
        subdir_name, x_filename, m_filename = SPLIT_FILE_MAP[split_key]

        if benchmark_scenario is not None and custom_evaluation_mask is not None:
            raise ValueError("Specify at most one of benchmark_scenario or custom_evaluation_mask.")
        if benchmark_scenario is not None and self.split != "test":
            raise ValueError(
                f"Frozen benchmark scenarios are defined strictly on split='test', got split='{self.split}'."
            )
        if return_tensors not in ("torch", "numpy"):
            raise ValueError(f"return_tensors must be 'torch' or 'numpy', got '{return_tensors}'.")

        self.dataset_dir = Path(dataset_dir) if dataset_dir is not None else FROZEN_PACKAGE_DIR
        self.normalize = bool(normalize)
        self.norm_mode = str(norm_mode)
        self.fill_value = float(fill_value)
        self.return_tensors = return_tensors
        self.benchmark_scenario = str(benchmark_scenario).strip() if benchmark_scenario is not None else None

        schema_path = self.dataset_dir / "metadata" / "channel_schema.csv"
        self.config: FeatureConfiguration = resolve_configuration(config_id, schema_path=schema_path)
        self.config_id: str = self.config.config_id
        self.feature_names: Tuple[str, ...] = self.config.feature_names
        self.channel_names: Tuple[str, ...] = self.config.feature_names
        self.num_channels: int = len(self.channel_names)

        # Load or construct verified spatial contract aligned to sorted station IDs [66, 69..83]
        self.spatial_contract: HongKongSpatialContract = self._load_or_build_spatial_contract(
            spatial_contract_path=spatial_contract_path,
            dataset_dir=self.dataset_dir,
        )
        self.station_ids: np.ndarray = np.asarray(self.spatial_contract.station_ids, dtype=np.int64)
        self.distance_matrix: np.ndarray = self.spatial_contract.distance_matrix.astype(np.float32)

        # Load normalization stats strictly fitted on train partition
        if self.normalize:
            self.normalizer: Optional[FeatureNormalizer] = self._load_normalizer(
                stats_artifact_path=stats_artifact_path,
                anomaly_artifact_path=anomaly_artifact_path,
            )
        else:
            self.normalizer = None

        # Load split arrays and immediately slice to requested config channels to minimize peak RAM
        split_dir = self.dataset_dir / subdir_name
        with np.load(split_dir / x_filename) as npz_x:
            x_key = "X" if "X" in npz_x.files else "x"
            x_raw_full = npz_x[x_key]
            window_ids = npz_x["window_id"] if "window_id" in npz_x.files else np.load(split_dir / "window_ids.npy")
            row_station_ids = (
                npz_x["station_id"] if "station_id" in npz_x.files else np.load(split_dir / "station_ids.npy")
            )
            ch_indices = list(self.config.source_channel_indices)
            x_phys = np.array(x_raw_full[:, :, ch_indices], dtype=np.float32, copy=True)

        with np.load(split_dir / m_filename) as npz_m:
            m_key = "M_natural" if "M_natural" in npz_m.files else "m_natural"
            m_nat = np.array(npz_m[m_key][:, :, ch_indices], dtype=np.uint8, copy=True)

        # Load minimal metadata columns needed for window alignment & synchronized group indexing
        meta_pq = self.dataset_dir / "metadata" / "window_metadata.parquet"
        meta_csv = self.dataset_dir / "metadata" / "window_metadata.csv"
        needed_cols = ["window_id", "station_id", "start_timestamp", "end_timestamp", "temporal_split"]
        if meta_pq.exists():
            meta_df = pd.read_parquet(meta_pq, columns=needed_cols)
        elif meta_csv.exists():
            meta_df = pd.read_csv(meta_csv, usecols=needed_cols)
        else:
            raise FileNotFoundError(f"Window metadata not found under {self.dataset_dir / 'metadata'}")

        # Build verified [N_groups, 16] synchronized row index before mutating tensors
        group_info = build_synchronized_group_index(
            meta_df,
            window_ids,
            row_station_ids,
            split_name=self.split,
            canonical_station_ids=self.spatial_contract.station_ids,
        )
        self._group_row_indices: np.ndarray = group_info["row_indices"]  # (N_g, 16) int32
        self._group_window_ids: np.ndarray = group_info["window_ids"]    # (N_g, 16) int64
        self._group_starts: Tuple[str, ...] = tuple(group_info["window_starts"])
        self._group_ends: Tuple[str, ...] = tuple(group_info["window_ends"])
        self.group_index_sha256: str = group_info["index_sha256"]

        # Map exact per-row start timestamps for deterministic S02 transform if needed
        meta_idx = meta_df.set_index("window_id")
        meta_aligned = meta_idx.loc[window_ids]
        row_starts = meta_aligned["start_timestamp"].astype(str).tolist()
        row_splits = meta_aligned["temporal_split"].astype(str).tolist()

        # Apply versioned runtime transformations strictly once in exact order (idempotent provenance guard)
        applied_tx: Tuple[str, ...] = ()
        self.transformation_reports: Dict[str, Any] = {}
        expected_tx = set(self.config.applied_transformations)

        if TRAFFIC_DOUBLE_AGGREGATION_FIX_ID in expected_tx:
            anom_path = (
                Path(anomaly_artifact_path)
                if anomaly_artifact_path is not None
                else DEFAULT_ANOMALY_ARTIFACT_PATH
            )
            anom_spec = load_traffic_anomaly_spec(anom_path) if anom_path.exists() else None
            x_phys, applied_tx, s02_report = apply_traffic_double_aggregation_fix(
                x_phys,
                row_starts,
                self.channel_names,
                applied_transformations=applied_tx,
                anomaly_spec=anom_spec,
                split_labels=row_splits,
            )
            self.transformation_reports[TRAFFIC_DOUBLE_AGGREGATION_FIX_ID] = s02_report

        if LOCAL_RADIUS_MASK_ID in expected_tx:
            local_ids = resolve_local_coverage_stations()["covered_station_ids"]
            x_phys, m_nat_updated, applied_tx, s03_report = apply_local_radius_traffic_mask(
                x_phys,
                row_station_ids,
                self.channel_names,
                natural_mask=m_nat,
                local_station_ids=local_ids,
                applied_transformations=applied_tx,
            )
            if m_nat_updated is not None:
                m_nat = m_nat_updated
            self.transformation_reports[LOCAL_RADIUS_MASK_ID] = s03_report

        if tuple(applied_tx) != tuple(self.config.applied_transformations):
            raise RuntimeError(
                f"Applied transformations {applied_tx} do not match config contract {self.config.applied_transformations}."
            )

        self.applied_transformations: Tuple[str, ...] = applied_tx
        self._x_physical: np.ndarray = x_phys
        self._m_natural: np.ndarray = m_nat
        self._row_window_ids: np.ndarray = np.asarray(window_ids, dtype=np.int64)
        self._row_station_ids: np.ndarray = np.asarray(row_station_ids, dtype=np.int64)

        # Load/validate evaluation target mask (strictly uint8 with non-target covariates == 0)
        self._m_eval: np.ndarray = self._resolve_evaluation_mask(
            benchmark_scenario=self.benchmark_scenario,
            custom_evaluation_mask=custom_evaluation_mask,
            ch_indices=ch_indices,
            strict_target_check=strict_target_check,
        )

    @staticmethod
    def _load_or_build_spatial_contract(
        *,
        spatial_contract_path: Optional[Path],
        dataset_dir: Path,
    ) -> HongKongSpatialContract:
        default_pkg = dataset_dir.resolve() == FROZEN_PACKAGE_DIR.resolve()
        if spatial_contract_path is not None:
            sc_path = Path(spatial_contract_path)
            if sc_path.exists():
                return HongKongSpatialContract.from_json(sc_path)
        elif default_pkg and DEFAULT_SPATIAL_CONTRACT_PATH.exists():
            return HongKongSpatialContract.from_json(DEFAULT_SPATIAL_CONTRACT_PATH)

        st_csv = dataset_dir / "metadata" / "station_metadata.csv"
        return build_spatial_contract(station_metadata_path=st_csv, output_json_path=None)

    def _load_normalizer(
        self,
        *,
        stats_artifact_path: Optional[Path],
        anomaly_artifact_path: Optional[Path],
    ) -> FeatureNormalizer:
        default_pkg = self.dataset_dir.resolve() == FROZEN_PACKAGE_DIR.resolve()
        art_path = (
            Path(stats_artifact_path)
            if stats_artifact_path is not None
            else DEFAULT_NORMALIZATION_ARTIFACT_PATH
        )
        if art_path.exists() and (stats_artifact_path is not None or default_pkg):
            return load_configuration_normalizer(self.config_id, stats_artifact_path=art_path)

        anom_spec = None
        if anomaly_artifact_path is not None and Path(anomaly_artifact_path).exists():
            anom_spec = load_traffic_anomaly_spec(Path(anomaly_artifact_path))
        entry = build_configuration_normalization_stats(
            self.config_id,
            dataset_dir=self.dataset_dir,
            anomaly_spec=anom_spec,
        )
        return FeatureNormalizer(stats=entry)

    def _resolve_evaluation_mask(
        self,
        *,
        benchmark_scenario: Optional[str],
        custom_evaluation_mask: Optional[np.ndarray],
        ch_indices: List[int],
        strict_target_check: bool,
    ) -> np.ndarray:
        n_rows, win_len, n_ch = self._x_physical.shape
        if benchmark_scenario is None and custom_evaluation_mask is None:
            return np.zeros((n_rows, win_len, n_ch), dtype=np.uint8)

        if benchmark_scenario is not None:
            mask_path = resolve_benchmark_mask_path(benchmark_scenario, dataset_dir=self.dataset_dir)
            with np.load(mask_path) as npz_t:
                if not np.array_equal(npz_t["window_id"], self._row_window_ids):
                    raise ValueError(f"window_id mismatch between split tensor and {mask_path}")
                if not np.array_equal(npz_t["station_id"], self._row_station_ids):
                    raise ValueError(f"station_id mismatch between split tensor and {mask_path}")
                m_target = np.array(npz_t["M_target"][:, :, ch_indices], dtype=np.uint8, copy=True)
        else:
            raw_mask = np.asarray(custom_evaluation_mask, dtype=np.uint8)
            n_poll = len(self.config.target_pollutant_names)
            if raw_mask.shape == (n_rows, win_len, n_poll):
                m_target = np.zeros((n_rows, win_len, n_ch), dtype=np.uint8)
                m_target[:, :, :n_poll] = (raw_mask > 0).astype(np.uint8)
            elif raw_mask.shape == (n_rows, win_len, n_ch):
                m_target = (raw_mask > 0).astype(np.uint8)
            else:
                raise ValueError(
                    f"custom_evaluation_mask must have shape {(n_rows, win_len, n_poll)} or "
                    f"{(n_rows, win_len, n_ch)}, got {raw_mask.shape}"
                )

        if strict_target_check:
            n_poll = len(self.config.target_pollutant_names)
            if n_ch > n_poll and np.any(m_target[:, :, n_poll:] != 0):
                raise ValueError("Evaluation target mask may only mark target pollutant channels, never covariates.")
            if np.any(m_target[self._m_natural == 0] != 0):
                raise ValueError(
                    "Evaluation target mask marks naturally missing (NaN) cells that have no ground truth."
                )

        return m_target

    def __len__(self) -> int:
        return int(self._group_row_indices.shape[0])

    @property
    def num_groups(self) -> int:
        return int(self._group_row_indices.shape[0])

    @property
    def num_raw_windows(self) -> int:
        return int(self._x_physical.shape[0])

    def set_custom_evaluation_mask(
        self,
        evaluation_mask: Optional[np.ndarray],
        *,
        strict_target_check: bool = True,
    ) -> None:
        """Replace the per-row evaluation target mask dynamically (useful between train epochs)."""
        self._m_eval = self._resolve_evaluation_mask(
            benchmark_scenario=None,
            custom_evaluation_mask=evaluation_mask,
            ch_indices=list(self.config.source_channel_indices),
            strict_target_check=strict_target_check,
        )

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        if isinstance(idx, slice):
            raise TypeError("Slicing dataset directly is unsupported; use torch.utils.data.Subset.")
        row_idx = self._group_row_indices[int(idx)]  # (16,)

        target_physical = np.array(self._x_physical[row_idx], dtype=np.float32, copy=True)       # (16, 24, C)
        nat_mask = np.array(self._m_natural[row_idx], dtype=np.uint8, copy=True)                 # (16, 24, C)
        eval_mask = np.array(self._m_eval[row_idx], dtype=np.uint8, copy=True)                   # (16, 24, C)

        # Firewall: mask held-out evaluation cells to NaN BEFORE any normalization!
        x_phys_obs = np.array(target_physical, dtype=np.float32, copy=True)
        x_phys_obs[eval_mask == 1] = np.nan
        model_obs_mask = ((nat_mask == 1) & (eval_mask == 0)).astype(np.uint8)

        if self.normalize and self.normalizer is not None:
            x_observed = self.normalizer.transform(
                x_phys_obs,
                mode=self.norm_mode,
                fill_nan_with=self.fill_value,
                channels=list(self.channel_names),
            )
        else:
            x_observed = np.nan_to_num(x_phys_obs, nan=self.fill_value).astype(np.float32)

        n_poll = len(self.config.target_pollutant_names)
        target_pollutants_phys = np.array(target_physical[:, :, :n_poll], dtype=np.float32, copy=True)  # (16, 24, 5)
        target_pollutants_mask = np.array(eval_mask[:, :, :n_poll], dtype=np.uint8, copy=True)          # (16, 24, 5)

        wids = np.array(self._group_window_ids[int(idx)], dtype=np.int64, copy=True)
        st_ids = np.array(self.station_ids, dtype=np.int64, copy=True)
        dist_mat = np.array(self.distance_matrix, dtype=np.float32, copy=True)

        if self.return_tensors == "torch":
            return {
                "x_observed": torch.from_numpy(x_observed),
                "x_physical_observed": torch.from_numpy(x_phys_obs),
                "target_physical": torch.from_numpy(target_physical),
                "target_pollutants_physical": torch.from_numpy(target_pollutants_phys),
                "natural_observation_mask": torch.from_numpy(nat_mask),
                "model_observation_mask": torch.from_numpy(model_obs_mask),
                "evaluation_mask": torch.from_numpy(eval_mask),
                "target_pollutants_mask": torch.from_numpy(target_pollutants_mask),
                "station_ids": torch.from_numpy(st_ids),
                "distance_matrix": torch.from_numpy(dist_mat),
                "window_ids": torch.from_numpy(wids),
                "window_start": self._group_starts[int(idx)],
                "window_end": self._group_ends[int(idx)],
                "group_index": int(idx),
            }

        return {
            "x_observed": x_observed,
            "x_physical_observed": x_phys_obs,
            "target_physical": target_physical,
            "target_pollutants_physical": target_pollutants_phys,
            "natural_observation_mask": nat_mask,
            "model_observation_mask": model_obs_mask,
            "evaluation_mask": eval_mask,
            "target_pollutants_mask": target_pollutants_mask,
            "station_ids": st_ids,
            "distance_matrix": dist_mat,
            "window_ids": wids,
            "window_start": self._group_starts[int(idx)],
            "window_end": self._group_ends[int(idx)],
            "group_index": int(idx),
        }

    def describe(self) -> Dict[str, Any]:
        """Return machine-readable metadata summary for this instantiated dataset view."""
        return {
            "split": self.split,
            "config_id": self.config_id,
            "channel_names": list(self.channel_names),
            "num_channels": self.num_channels,
            "num_groups": self.num_groups,
            "num_raw_windows": self.num_raw_windows,
            "sample_shape": [len(self.station_ids), int(self._x_physical.shape[1]), self.num_channels],
            "station_ids": [int(s) for s in self.station_ids.tolist()],
            "applied_transformations": list(self.applied_transformations),
            "benchmark_scenario": self.benchmark_scenario,
            "normalize": self.normalize,
            "norm_mode": self.norm_mode if self.normalize else None,
            "wind_speed_unit": "m/s",
            "group_index_sha256": self.group_index_sha256,
            "distance_matrix_sha256": self.spatial_contract.matrix_sha256,
        }
