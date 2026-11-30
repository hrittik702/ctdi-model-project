"""Machine-readable Hong Kong Dataset Contract builder and validator (Steps M & R).

Produces and validates `configs/hong_kong_dataset_contract.json` alongside its
companion versioned runtime artifacts:
- `configs/hk_traffic_anomaly_timestamps_v1.json` (Decision D04)
- `configs/hk_spatial_contract_v1.json` (Decision D09)
- `configs/hk_normalization_stats_v1.json` (Decisions D01-D05, D07, D10)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from src.dataset.configurations import (
    DEFAULT_CONFIGURATION_ID,
    EXPECTED_SOURCE_UNITS,
    FROZEN_PACKAGE_DIR,
    TEMPORAL_ALIGNMENT_CONTRACT,
    build_canonical_feature_schema,
    build_configuration_registry,
)
from src.dataset.hk_dataset import BENCHMARK_SCENARIO_PATHS
from src.dataset.normalization import (
    DEFAULT_NORMALIZATION_ARTIFACT_PATH,
    build_all_normalization_artifacts,
)
from src.dataset.spatial import (
    DEFAULT_SPATIAL_CONTRACT_PATH,
    build_spatial_contract,
    build_synchronized_group_index,
)
from src.dataset.transformations import (
    DEFAULT_ANOMALY_ARTIFACT_PATH,
    build_traffic_anomaly_artifact,
    resolve_local_coverage_stations,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_CONTRACT_PATH = PROJECT_ROOT / "configs" / "hong_kong_dataset_contract.json"
CONTRACT_NAME = "HongKongSpatialTemporalDatasetContract"
CONTRACT_VERSION = "1.0.0"


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_hong_kong_dataset_contract(
    *,
    dataset_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
    configs_dir: Optional[Path] = None,
    regenerate_sub_artifacts: bool = True,
) -> Dict[str, Any]:
    """Build (and optionally regenerate sub-artifacts for) `configs/hong_kong_dataset_contract.json`."""
    pkg_dir = Path(dataset_dir) if dataset_dir is not None else FROZEN_PACKAGE_DIR
    cfg_dir = Path(configs_dir) if configs_dir is not None else (PROJECT_ROOT / "configs")
    cfg_dir.mkdir(parents=True, exist_ok=True)

    anomaly_json_path = cfg_dir / DEFAULT_ANOMALY_ARTIFACT_PATH.name
    spatial_json_path = cfg_dir / DEFAULT_SPATIAL_CONTRACT_PATH.name
    norm_json_path = cfg_dir / DEFAULT_NORMALIZATION_ARTIFACT_PATH.name
    target_contract_path = Path(output_path) if output_path is not None else (cfg_dir / DEFAULT_DATASET_CONTRACT_PATH.name)

    schema_path = pkg_dir / "metadata" / "channel_schema.csv"
    manifest_path = pkg_dir / "dataset_manifest.json"
    station_csv_path = pkg_dir / "metadata" / "station_metadata.csv"
    meta_pq_path = pkg_dir / "metadata" / "window_metadata.parquet"

    if regenerate_sub_artifacts:
        anomaly_spec = build_traffic_anomaly_artifact(
            manifest_json_path=manifest_path,
            output_path=anomaly_json_path,
        )
        spatial_contract = build_spatial_contract(
            station_metadata_path=station_csv_path,
            output_json_path=spatial_json_path,
        )
        local_cov = resolve_local_coverage_stations()
        norm_artifact = build_all_normalization_artifacts(
            dataset_dir=pkg_dir,
            output_path=norm_json_path,
            anomaly_spec=anomaly_spec,
            local_station_ids=local_cov["covered_station_ids"],
        )
    else:
        anomaly_spec = json.loads(anomaly_json_path.read_text(encoding="utf-8"))
        spatial_contract = build_spatial_contract(station_metadata_path=station_csv_path, output_json_path=None)
        local_cov = resolve_local_coverage_stations()
        norm_artifact = json.loads(norm_json_path.read_text(encoding="utf-8"))

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meta_df = pd.read_parquet(
        meta_pq_path,
        columns=["window_id", "station_id", "start_timestamp", "end_timestamp", "temporal_split"],
    )

    # Verify exact synchronized group counts across train / val / test
    split_specs = [
        ("train", "train", "X_train.npz"),
        ("val", "validation", "X_val.npz"),
        ("test", "test", "X_test.npz"),
    ]
    split_group_summary: Dict[str, Any] = {}
    total_active_groups = 0
    total_active_windows = 0
    for split_name, subdir_name, npz_name in split_specs:
        with np.load(pkg_dir / subdir_name / npz_name) as npz:
            wids = npz["window_id"]
            sids = npz["station_id"]
        g_info = build_synchronized_group_index(
            meta_df,
            wids,
            sids,
            split_name=split_name,
            canonical_station_ids=spatial_contract.station_ids,
        )
        m_split = manifest.get("split_summary", {}).get(split_name, {})
        split_group_summary[split_name] = {
            "raw_windows": int(len(wids)),
            "synchronized_groups": int(g_info["num_groups"]),
            "stations_per_group": int(g_info["num_stations"]),
            "window_length_hours": 24,
            "start_min": m_split.get("start_min", g_info["window_starts"][0]),
            "end_max": m_split.get("end_max", g_info["window_ends"][-1]),
            "group_index_sha256": g_info["index_sha256"],
        }
        total_active_groups += int(g_info["num_groups"])
        total_active_windows += int(len(wids))

    split_counts_all = meta_df["temporal_split"].value_counts().to_dict()
    buf_train_val = int(split_counts_all.get("buffer_train_val", 0))
    buf_val_test = int(split_counts_all.get("buffer_val_test", 0))

    registry = build_configuration_registry(schema_path=schema_path)
    configs_summary = {cid: cfg.to_dict() for cid, cfg in registry.items()}

    checksums_file = pkg_dir / "checksums" / "SHA256SUMS"
    checksum_lines = [ln for ln in checksums_file.read_text(encoding="utf-8").splitlines() if ln.strip()]

    contract: Dict[str, Any] = {
        "contract_name": CONTRACT_NAME,
        "contract_version": CONTRACT_VERSION,
        "approved_decisions": {
            "D01": "Default HK configuration is 'hk-b' (11 channels: 5 pollutants + 6 ERA5 met; zero traffic archive dependency).",
            "D02": "Retain 'hk-a' (5 pollutant channels) comparative baseline.",
            "D03": "Retain 'hk-c' (13 channels with corrected harbour proxy) strictly as optional ablation.",
            "D04": "Upstream duplicate aggregation & IDW fixed; runtime 'hk-traffic-double-aggregation-fix-v1' (/2.0 on exact 36 timestamps / 576 station-hours) applied deterministically with empirical historical caveat.",
            "D05": "Document 6-link traffic as harbour-tunnel proxy; isolate >10 km coverage masking to explicit variant 'hk-c-local-mask-v1'.",
            "D06": "Retain 0h exact timestamp join; formally supersede 2026-09-14 blanket +1h shift rule.",
            "D07": "Canonical wind_speed physical unit is 'm/s' (never km/h).",
            "D08": "Reconcile notebooks, research docs, and window total metadata (420,496 total including 1,504 buffer windows vs 418,992 active split windows).",
            "D09": "Synchronized 16-station [B, 16, 24, C] dataset loader aligned canonically to sorted station_ids [66, 69..83].",
            "D10": "Frozen CTDI_AirPollution_TrainingDataset_v1.0 remains bit-for-bit untouched; runtime contracts versioned under configs/.",
            "D11": "Bulk re-download/re-extraction of 36 historical traffic ZIP archives postponed offline.",
            "D12": "Context-extraction module (src/context/) and Phase 4C modeling deferred strictly to Phase 4B-R.5 and Phase 4C.",
        },
        "source_dataset": {
            "name": manifest["dataset_name"],
            "version": manifest["version"],
            "path": str(pkg_dir.relative_to(PROJECT_ROOT)) if pkg_dir.is_relative_to(PROJECT_ROOT) else str(pkg_dir),
            "immutable": True,
            "manifest_sha256": _file_sha256(manifest_path),
            "sha256sums_file_count": len(checksum_lines),
            "temporal_coverage": manifest["temporal_coverage"],
        },
        "default_configuration": DEFAULT_CONFIGURATION_ID,
        "configurations": configs_summary,
        "temporal_contract": TEMPORAL_ALIGNMENT_CONTRACT,
        "physical_units": EXPECTED_SOURCE_UNITS,
        "spatial_contract": {
            "contract_version": spatial_contract.contract_version,
            "num_stations": len(spatial_contract.station_ids),
            "station_ids": list(spatial_contract.station_ids),
            "station_order_rule": "sorted ascending integer station_id",
            "excluded_newer_stations": manifest["spatial_coverage"].get("excluded_newer_stations", [84, 85]),
            "distance_matrix_shape": [len(spatial_contract.station_ids), len(spatial_contract.station_ids)],
            "distance_metric": "Haversine great-circle km (R=6371.0 km)",
            "distance_matrix_sha256": spatial_contract.matrix_sha256,
            "artifact_path": str(spatial_json_path.relative_to(PROJECT_ROOT))
            if spatial_json_path.is_relative_to(PROJECT_ROOT)
            else str(spatial_json_path),
        },
        "tensor_contract": {
            "synchronized_sample_shape": "[16, 24, C]",
            "synchronized_batch_shape": "[B, 16, 24, C]",
            "raw_window_shape": "(N, 24, C)",
            "target_firewall_rule": "Evaluation cells where M_target==1 are masked to NaN before normalization and filled with fill_value (default 0.0) in x_observed.",
            "splits": split_group_summary,
            "totals": {
                "active_split_windows": int(total_active_windows),
                "active_synchronized_groups": int(total_active_groups),
                "buffer_train_val_windows": buf_train_val,
                "buffer_val_test_windows": buf_val_test,
                "total_calendar_windows_including_buffers": int(total_active_windows + buf_train_val + buf_val_test),
                "metadata_row_count": int(len(meta_df)),
            },
        },
        "traffic_local_coverage_analysis": local_cov,
        "benchmark_scenarios": sorted(BENCHMARK_SCENARIO_PATHS.keys()),
        "canonical_feature_schema": build_canonical_feature_schema(schema_path=schema_path),
        "artifacts": {
            "traffic_anomaly_spec": {
                "path": str(anomaly_json_path.relative_to(PROJECT_ROOT))
                if anomaly_json_path.is_relative_to(PROJECT_ROOT)
                else str(anomaly_json_path),
                "sha256": _file_sha256(anomaly_json_path),
                "timestamp_list_sha256": anomaly_spec["timestamp_list_sha256"],
                "exact_affected_timestamps": anomaly_spec["exact_affected_timestamps_count"],
                "expected_unique_station_hours": anomaly_spec["expected_unique_station_hours"],
            },
            "spatial_contract": {
                "path": str(spatial_json_path.relative_to(PROJECT_ROOT))
                if spatial_json_path.is_relative_to(PROJECT_ROOT)
                else str(spatial_json_path),
                "sha256": _file_sha256(spatial_json_path),
                "distance_matrix_sha256": spatial_contract.matrix_sha256,
            },
            "normalization_stats": {
                "path": str(norm_json_path.relative_to(PROJECT_ROOT))
                if norm_json_path.is_relative_to(PROJECT_ROOT)
                else str(norm_json_path),
                "sha256": _file_sha256(norm_json_path),
                "primary_scaling_mode": norm_artifact["primary_scaling_mode"],
                "supported_ablation_modes": norm_artifact["supported_ablation_modes"],
            },
        },
        "deferred_scope_boundaries": {
            "phase_4b_r5": [
                "src/context/ stabilization (circular wind encoding, HK dry/wet season mapping, std>0 guards, missingness-aware summaries, SLM encoder recovery)"
            ],
            "phase_4c": [
                "SLM-conditioned diffusion model training, baseline model evaluation, and Phase 4C metrics computation"
            ],
        },
    }

    target_contract_path.parent.mkdir(parents=True, exist_ok=True)
    target_contract_path.write_text(json.dumps(contract, indent=2) + "\n", encoding="utf-8")
    return contract


def load_hong_kong_dataset_contract(
    contract_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Load the persisted machine-readable Hong Kong dataset contract JSON."""
    p = Path(contract_path) if contract_path is not None else DEFAULT_DATASET_CONTRACT_PATH
    if not p.exists():
        raise FileNotFoundError(
            f"Hong Kong dataset contract not found: {p}. Run build_hong_kong_dataset_contract() first."
        )
    return json.loads(p.read_text(encoding="utf-8"))


def validate_hong_kong_dataset_contract(
    contract_path: Optional[Path] = None,
    *,
    project_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Verify structural invariants, configuration rules, and artifact SHA-256 checksums of the contract."""
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    contract = load_hong_kong_dataset_contract(contract_path=contract_path)

    if contract.get("default_configuration") != "hk-b":
        raise ValueError(f"Default configuration must be 'hk-b', got {contract.get('default_configuration')}")

    cfgs = contract.get("configurations", {})
    expected_cids = {"hk-a", "hk-b", "hk-c", "hk-c-local-mask-v1", "hk-v1.0-raw"}
    if not expected_cids.issubset(cfgs.keys()):
        raise ValueError(f"Missing required configurations: {sorted(expected_cids - set(cfgs.keys()))}")

    if cfgs["hk-a"]["num_channels"] != 5 or cfgs["hk-b"]["num_channels"] != 11 or cfgs["hk-c"]["num_channels"] != 13:
        raise ValueError("Channel count invariant failed across hk-a / hk-b / hk-c.")

    if contract["physical_units"].get("wind_speed") != "m/s":
        raise ValueError("wind_speed unit invariant violated (expected 'm/s').")

    if contract["temporal_contract"].get("join_shift_hours") != 0:
        raise ValueError("temporal_contract join_shift_hours must be 0.")

    splits = contract["tensor_contract"]["splits"]
    expected_groups = {"train": 18385, "val": 3913, "test": 3889}
    for sp, exp_g in expected_groups.items():
        if splits[sp]["synchronized_groups"] != exp_g:
            raise ValueError(f"Split '{sp}' expected {exp_g} synchronized groups, got {splits[sp]['synchronized_groups']}")

    totals = contract["tensor_contract"]["totals"]
    if totals["active_split_windows"] != 418992 or totals["total_calendar_windows_including_buffers"] != 420496:
        raise ValueError("Window accounting totals invariant violated.")

    if len(contract.get("benchmark_scenarios", [])) != 12:
        raise ValueError(f"Expected 12 benchmark scenarios, got {len(contract.get('benchmark_scenarios', []))}")

    for art_key, art_meta in contract.get("artifacts", {}).items():
        art_path = Path(art_meta["path"])
        if not art_path.is_absolute():
            art_path = root / art_path
        if not art_path.exists():
            raise FileNotFoundError(f"Referenced artifact '{art_key}' missing: {art_path}")
        actual_sha = _file_sha256(art_path)
        if actual_sha != art_meta["sha256"]:
            raise ValueError(f"Checksum mismatch for '{art_key}' at {art_path}: {actual_sha} != {art_meta['sha256']}")

    return {
        "valid": True,
        "contract_version": contract["contract_version"],
        "default_configuration": contract["default_configuration"],
        "verified_artifacts": sorted(contract["artifacts"].keys()),
        "verified_groups": expected_groups,
    }
