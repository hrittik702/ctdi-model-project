"""Authoritative Hong Kong preprocessing orchestration and stage planning.

Coordinates existing validated modules in `src/preprocessing/` and `src/dataset/`
without duplicating scientific processing logic or triggering side effects on import.

Historical note:
- `src/preprocessing/alignment.py` (uses obsolete `traffic_volume` schema) is a pre-Phase-2
  prototype and is intentionally excluded from the authoritative execution graph.
"""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union
import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@dataclass(frozen=True)
class PipelineStageSpec:
    """Metadata describing one preprocessing or dataset packaging stage."""

    stage_id: str
    phase: str
    entry_module: str
    description: str
    requires_network: bool
    required_inputs: Tuple[str, ...]
    produced_outputs: Tuple[str, ...]


PIPELINE_STAGES: Tuple[PipelineStageSpec, ...] = (
    PipelineStageSpec(
        stage_id="phase1_cleaning",
        phase="Phase 1",
        entry_module="src.preprocessing.clean_{air_quality,meteorology,traffic}",
        description="Clean raw HKEPD air quality, ERA5 meteorology, and representative Speedmap XML samples.",
        requires_network=False,
        required_inputs=(
            "raw:air_quality/epd_air_quality_2019_2021_hourly.csv",
            "raw:meteorology/hourly_meteorology_16stations_2019_2021.csv",
            "raw:traffic/samples",
        ),
        produced_outputs=(
            "interim:air_quality/clean_air_quality.parquet",
            "interim:meteorology/clean_meteorology.parquet",
            "interim:traffic/clean_traffic_speedmap_snapshots.parquet",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase1_provenance",
        phase="Phase 1",
        entry_module="src.preprocessing.build_provenance",
        description="Compute raw SHA-256 manifest and provenance metadata under interim/metadata/.",
        requires_network=False,
        required_inputs=("raw:source_manifest.json",),
        produced_outputs=(
            "interim:metadata/raw_data_sha256_manifest.json",
            "interim:metadata/provenance_metadata.json",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase1_1_extract_complete_traffic",
        phase="Phase 1.1",
        entry_module="src.preprocessing.extract_complete_traffic",
        description="Stream 36 monthly Speedmap archives (~774,686 XMLs) from DATA.GOV.HK historical API.",
        requires_network=True,
        required_inputs=(),
        produced_outputs=(
            "interim:traffic/monthly/traffic_speedmap_201901.parquet",
            "interim:traffic/extraction_progress.json",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase2_1_temporal_alignment",
        phase="Phase 2.1",
        entry_module="src.preprocessing.temporal_alignment",
        description="Align cleaned 16-station air quality and meteorology onto 420,864 station-hour Cartesian grid.",
        requires_network=False,
        required_inputs=(
            "interim:air_quality/clean_air_quality.parquet",
            "interim:meteorology/clean_meteorology.parquet",
        ),
        produced_outputs=("interim:aligned/aligned_air_met_hourly.parquet",),
    ),
    PipelineStageSpec(
        stage_id="phase2_spatial_foundation",
        phase="Phase 2.3/2.5",
        entry_module="src.preprocessing.{build_aligned_dataset,traffic_spatial_mapping}",
        description="Compute 16x16 Haversine station distance matrix and 6-link IDW spatial weights.",
        requires_network=False,
        required_inputs=(
            "raw:station_metadata/air_quality_stations.csv",
            "raw:traffic/traffic-speed-info.csv",
        ),
        produced_outputs=(
            "interim:aligned/spatial_distance_matrix.npy",
            "interim:aligned/station_traffic_mapping.parquet",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase2_2_traffic_hourly_aggregation",
        phase="Phase 2.2",
        entry_module="src.preprocessing.traffic_hourly_aggregation",
        description="Aggregate 36 monthly link traffic partitions into hourly link means.",
        requires_network=False,
        required_inputs=("interim:traffic/monthly",),
        produced_outputs=(
            "interim:aligned/traffic_hourly_link_data.parquet",
            "interim:aligned/traffic_hourly_summary.json",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase2_3_traffic_spatial_mapping",
        phase="Phase 2.3",
        entry_module="src.preprocessing.traffic_spatial_mapping",
        description="Project hourly link traffic to 16 AQ stations using global IDW (p=2) weights.",
        requires_network=False,
        required_inputs=(
            "raw:station_metadata/air_quality_stations.csv",
            "raw:traffic/traffic-speed-info.csv",
            "interim:aligned/traffic_hourly_link_data.parquet",
        ),
        produced_outputs=(
            "interim:aligned/station_traffic_mapping.parquet",
            "interim:aligned/traffic_station_hourly.parquet",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase2_4_build_aligned_dataset",
        phase="Phase 2.4/2.5",
        entry_module="src.preprocessing.build_aligned_dataset",
        description="Assemble full 420,864 x 13 multimodal dataset from AQ+Met and projected station traffic.",
        requires_network=False,
        required_inputs=(
            "interim:aligned/aligned_air_met_hourly.parquet",
            "interim:aligned/traffic_station_hourly.parquet",
            "raw:station_metadata/air_quality_stations.csv",
        ),
        produced_outputs=("interim:aligned/aligned_hourly_station_data.parquet",),
    ),
    PipelineStageSpec(
        stage_id="phase3_build_windows",
        phase="Phase 3",
        entry_module="src.preprocessing.build_windows",
        description="Generate 420,496 chronological 24h sliding windows, natural masks, and split metadata.",
        requires_network=False,
        required_inputs=("interim:aligned/aligned_hourly_station_data.parquet",),
        produced_outputs=(
            "interim:windows/24h_windows.parquet",
            "interim:windows/missingness_masks.parquet",
            "interim:windows/window_metadata.parquet",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase4b_experimental_datasets",
        phase="Phase 4B",
        entry_module="src.dataset.build_experimental_datasets",
        description="Fit train-only normalizer stats, split indices, and 12 deterministic test benchmark masks.",
        requires_network=False,
        required_inputs=(
            "interim:windows/window_metadata.parquet",
            "interim:windows/missingness_masks.parquet",
            "interim:aligned/aligned_hourly_station_data.parquet",
        ),
        produced_outputs=(
            "interim:experiments/normalization/normalization_stats.json",
            "interim:experiments/splits/split_manifest.json",
            "interim:experiments/masks/test_benchmark_masks.parquet",
        ),
    ),
    PipelineStageSpec(
        stage_id="phase4_build_final_package",
        phase="Phase 4 Final",
        entry_module="src.dataset.build_final_package",
        description="Package frozen NPZ/Parquet splits, benchmark masks, manifests, and SHA256SUMS.",
        requires_network=False,
        required_inputs=(
            "interim:windows/24h_windows.parquet",
            "interim:windows/missingness_masks.parquet",
            "interim:windows/window_metadata.parquet",
            "interim:experiments/masks/test_benchmark_masks.parquet",
            "interim:experiments/normalization/normalization_stats.json",
            "interim:experiments/splits/split_manifest.json",
        ),
        produced_outputs=("final:CTDI_AirPollution_TrainingDataset_v1.0/checksums/SHA256SUMS",),
    ),
)

STAGE_MAP: Dict[str, PipelineStageSpec] = {s.stage_id: s for s in PIPELINE_STAGES}

DEFAULT_OFFLINE_STAGES: Tuple[str, ...] = (
    "phase1_cleaning",
    "phase1_provenance",
    "phase2_1_temporal_alignment",
    "phase2_spatial_foundation",
)


def _resolve_ref(
    spec_ref: str,
    raw_dir: Path,
    interim_dir: Path,
    final_dir: Path,
) -> Path:
    prefix, rel = spec_ref.split(":", 1)
    roots = {"raw": raw_dir, "interim": interim_dir, "final": final_dir}
    return roots[prefix] / rel


def _resolve_dirs(
    project_root: Optional[Union[str, Path]] = None,
    raw_dir: Optional[Union[str, Path]] = None,
    interim_dir: Optional[Union[str, Path]] = None,
    final_dir: Optional[Union[str, Path]] = None,
) -> Tuple[Path, Path, Path, Path]:
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    r_dir = Path(raw_dir) if raw_dir is not None else root / "data" / "raw"
    i_dir = Path(interim_dir) if interim_dir is not None else root / "data" / "interim"
    f_dir = Path(final_dir) if final_dir is not None else root / "data" / "final"
    return root, r_dir, i_dir, f_dir


def _normalize_stages(stages: Optional[Iterable[str]]) -> List[str]:
    selected = list(stages) if stages is not None else list(DEFAULT_OFFLINE_STAGES)
    unknown = [s for s in selected if s not in STAGE_MAP]
    if unknown:
        raise ValueError(f"Unknown pipeline stage(s): {unknown}. Valid stages: {list(STAGE_MAP.keys())}")
    return selected


def plan_preprocessing_pipeline(
    project_root: Optional[Union[str, Path]] = None,
    raw_dir: Optional[Union[str, Path]] = None,
    interim_dir: Optional[Union[str, Path]] = None,
    final_dir: Optional[Union[str, Path]] = None,
    stages: Optional[Iterable[str]] = None,
    include_remote_traffic: bool = False,
) -> Dict[str, Any]:
    """Inspect prerequisite availability across pipeline stages without mutating files."""
    root, r_dir, i_dir, f_dir = _resolve_dirs(project_root, raw_dir, interim_dir, final_dir)
    selected = _normalize_stages(stages)

    # Track outputs that earlier selected stages would produce in this plan.
    virtual_available: set[Path] = set()
    stage_reports: List[Dict[str, Any]] = []

    for stage_id in selected:
        spec = STAGE_MAP[stage_id]
        missing_inputs: List[str] = []

        for req in spec.required_inputs:
            p = _resolve_ref(req, r_dir, i_dir, f_dir)
            exists = p in virtual_available or (p.exists() and (not p.is_dir() or any(p.iterdir())))
            if not exists:
                missing_inputs.append(str(p))

        network_blocked = spec.requires_network and not include_remote_traffic
        ready = (not missing_inputs) and (not network_blocked)

        if ready:
            for out_ref in spec.produced_outputs:
                virtual_available.add(_resolve_ref(out_ref, r_dir, i_dir, f_dir))

        stage_reports.append(
            {
                "stage_id": stage_id,
                "phase": spec.phase,
                "entry_module": spec.entry_module,
                "requires_network": spec.requires_network,
                "ready": ready,
                "network_blocked": network_blocked,
                "missing_inputs": missing_inputs,
                "outputs": [str(_resolve_ref(o, r_dir, i_dir, f_dir)) for o in spec.produced_outputs],
            }
        )

    return {
        "project_root": str(root),
        "raw_dir": str(r_dir),
        "interim_dir": str(i_dir),
        "final_dir": str(f_dir),
        "all_ready": all(s["ready"] for s in stage_reports),
        "stages": stage_reports,
    }


def _execute_offline_stage(
    stage_id: str,
    root: Path,
    raw_dir: Path,
    interim_dir: Path,
) -> Dict[str, Any]:
    if stage_id == "phase1_cleaning":
        from src.preprocessing.clean_air_quality import clean_air_quality
        from src.preprocessing.clean_meteorology import clean_meteorology
        from src.preprocessing.clean_traffic import clean_traffic

        _, aq_rep = clean_air_quality(
            raw_dir / "air_quality" / "epd_air_quality_2019_2021_hourly.csv",
            interim_dir / "air_quality",
        )
        _, met_rep = clean_meteorology(
            raw_dir / "meteorology" / "hourly_meteorology_16stations_2019_2021.csv",
            interim_dir / "meteorology",
        )
        _, tr_rep = clean_traffic(
            raw_dir / "traffic" / "samples",
            interim_dir / "traffic",
        )
        return {
            "air_quality_rows": aq_rep["cleaned_rows"],
            "meteorology_rows": met_rep["cleaned_rows"],
            "traffic_sample_rows": tr_rep["total_records_extracted"],
        }

    if stage_id == "phase1_provenance":
        from src.preprocessing.build_provenance import build_provenance_metadata, build_raw_manifest

        meta_dir = interim_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        manifest = build_raw_manifest(raw_dir, meta_dir / "raw_data_sha256_manifest.json")
        pre_path = meta_dir / "raw_data_pre_manifest.json"
        if not pre_path.exists():
            pre_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        prov = build_provenance_metadata(root, meta_dir / "provenance_metadata.json")
        return {"raw_files_hashed": len(manifest), "provenance_records": len(prov["records"])}

    if stage_id == "phase2_1_temporal_alignment":
        from src.preprocessing.temporal_alignment import align_air_and_meteorology

        df_aligned = align_air_and_meteorology(
            aq_path=interim_dir / "air_quality" / "clean_air_quality.parquet",
            met_path=interim_dir / "meteorology" / "clean_meteorology.parquet",
            output_path=interim_dir / "aligned" / "aligned_air_met_hourly.parquet",
        )
        return {"aligned_rows": len(df_aligned), "columns": len(df_aligned.columns)}

    if stage_id == "phase2_spatial_foundation":
        from src.preprocessing.build_aligned_dataset import compute_station_distance_matrix
        from src.preprocessing.traffic_spatial_mapping import compute_spatial_weights

        aligned_dir = interim_dir / "aligned"
        aligned_dir.mkdir(parents=True, exist_ok=True)
        st_csv = raw_dir / "station_metadata" / "air_quality_stations.csv"
        df_meta = pd.read_csv(st_csv)
        target_meta = df_meta[df_meta["in_ctdi_study"].astype(str).str.strip().str.lower() == "true"].copy()
        dist_matrix = compute_station_distance_matrix(target_meta)
        np.save(aligned_dir / "spatial_distance_matrix.npy", dist_matrix)

        df_weights, df_summary = compute_spatial_weights(
            station_metadata_path=st_csv,
            traffic_speed_info_path=raw_dir / "traffic" / "traffic-speed-info.csv",
        )
        df_weights.to_parquet(aligned_dir / "station_traffic_mapping.parquet", index=False, engine="pyarrow")
        return {
            "distance_matrix_shape": list(dist_matrix.shape),
            "station_link_weight_rows": len(df_weights),
            "stations_summarized": len(df_summary),
        }

    raise KeyError(f"Unsupported offline stage handler: {stage_id}")


def run_preprocessing_pipeline(
    project_root: Optional[Union[str, Path]] = None,
    raw_dir: Optional[Union[str, Path]] = None,
    interim_dir: Optional[Union[str, Path]] = None,
    final_dir: Optional[Union[str, Path]] = None,
    stages: Optional[Iterable[str]] = None,
    dry_run: bool = False,
    include_remote_traffic: bool = False,
) -> Dict[str, Any]:
    """Plan or execute authoritative Hong Kong preprocessing stages in dependency order.

    By default runs the complete offline-reproducible foundation (`DEFAULT_OFFLINE_STAGES`).
    Validates prerequisites before execution and delegates to existing scripts under
    `src/preprocessing/` and `src/dataset/`.
    """
    plan = plan_preprocessing_pipeline(
        project_root=project_root,
        raw_dir=raw_dir,
        interim_dir=interim_dir,
        final_dir=final_dir,
        stages=stages,
        include_remote_traffic=include_remote_traffic,
    )
    if dry_run:
        return {"status": "DRY_RUN", "plan": plan}

    root, r_dir, i_dir, _ = _resolve_dirs(project_root, raw_dir, interim_dir, final_dir)
    for st in plan["stages"]:
        if st["network_blocked"]:
            raise RuntimeError(
                f"Stage '{st['stage_id']}' requires network access to DATA.GOV.HK; "
                "pass include_remote_traffic=True to run."
            )
        if not st["ready"]:
            raise FileNotFoundError(
                f"Stage '{st['stage_id']}' missing prerequisite inputs: {st['missing_inputs']}"
            )

    results: Dict[str, Any] = {}
    for st in plan["stages"]:
        sid = st["stage_id"]
        if sid in {
            "phase1_cleaning",
            "phase1_provenance",
            "phase2_1_temporal_alignment",
            "phase2_spatial_foundation",
        }:
            results[sid] = _execute_offline_stage(sid, root, r_dir, i_dir)
        elif sid == "phase1_1_extract_complete_traffic":
            from src.preprocessing.extract_complete_traffic import extract_complete_traffic
            from src.preprocessing.validate_complete_traffic import validate_complete_traffic

            extract_complete_traffic()
            results[sid] = validate_complete_traffic()
        elif sid == "phase2_2_traffic_hourly_aggregation":
            from src.preprocessing.traffic_hourly_aggregation import aggregate_complete_traffic_hourly

            results[sid] = aggregate_complete_traffic_hourly()
        elif sid == "phase2_3_traffic_spatial_mapping":
            from src.preprocessing.traffic_spatial_mapping import run_traffic_spatial_mapping

            results[sid] = run_traffic_spatial_mapping()
        elif sid == "phase2_4_build_aligned_dataset":
            from src.preprocessing.build_aligned_dataset import build_aligned_dataset

            results[sid] = build_aligned_dataset()
        elif sid == "phase3_build_windows":
            from src.dataset.windowing import create_sliding_windows

            results[sid] = create_sliding_windows(
                aligned_parquet_path=i_dir / "aligned" / "aligned_hourly_station_data.parquet",
                output_dir=i_dir / "windows",
            )
        elif sid == "phase4b_experimental_datasets":
            from src.dataset.build_experimental_datasets import main as build_exp_main

            build_exp_main()
            results[sid] = {"status": "COMPLETE"}
        elif sid == "phase4_build_final_package":
            from src.dataset.build_final_package import main as build_final_main

            build_final_main()
            results[sid] = {"status": "COMPLETE"}

    return {"status": "COMPLETE", "executed_stages": results}
