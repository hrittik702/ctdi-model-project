"""Phase 4B-R.3 reproducibility, artifact recovery, and orchestration regression tests."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


# ==============================================================================
# Deterministic Fixture & Unit Tests
# ==============================================================================


def test_raw_manifest_generation_and_tamper_detection(tmp_path: Path):
    """Verify build_raw_manifest + verify_raw_manifest detect missing, modified, and unexpected files."""
    from src.preprocessing.build_provenance import build_raw_manifest, verify_raw_manifest

    raw_dir = tmp_path / "raw"
    (raw_dir / "air_quality").mkdir(parents=True)
    f1 = raw_dir / "air_quality" / "sample.csv"
    f2 = raw_dir / "meta.txt"
    f1.write_text("station_id,pm25\n66,12.0\n", encoding="utf-8")
    f2.write_text("meta=1\n", encoding="utf-8")

    manifest_path = tmp_path / "interim" / "metadata" / "raw_manifest.json"
    manifest = build_raw_manifest(raw_dir, manifest_path)
    assert set(manifest.keys()) == {"air_quality/sample.csv", "meta.txt"}

    clean = verify_raw_manifest(raw_dir, manifest_path)
    assert clean["tracked_files_verified"] == 2
    assert clean["missing"] == []
    assert clean["modified"] == []
    assert clean["unexpected"] == []

    # Detect modification and unexpected extra file
    f1.write_text("station_id,pm25\n66,999.0\n", encoding="utf-8")
    (raw_dir / "extra.tmp").write_text("extra", encoding="utf-8")
    tampered = verify_raw_manifest(raw_dir, manifest_path)
    assert tampered["modified"] == ["air_quality/sample.csv"]
    assert tampered["unexpected"] == ["extra.tmp"]

    # Detect deletion
    f2.unlink()
    deleted = verify_raw_manifest(raw_dir, manifest_path)
    assert deleted["missing"] == ["meta.txt"]


def test_pipeline_plan_prerequisites_and_safe_failure(tmp_path: Path):
    """Verify dry-run planning creates no files and missing prerequisites raise FileNotFoundError/RuntimeError."""
    from src.preprocessing.pipeline import (
        DEFAULT_OFFLINE_STAGES,
        plan_preprocessing_pipeline,
        run_preprocessing_pipeline,
    )

    empty_raw = tmp_path / "raw"
    empty_interim = tmp_path / "interim"
    empty_final = tmp_path / "final"
    empty_raw.mkdir()

    plan = plan_preprocessing_pipeline(
        project_root=tmp_path,
        raw_dir=empty_raw,
        interim_dir=empty_interim,
        final_dir=empty_final,
        stages=DEFAULT_OFFLINE_STAGES,
    )
    assert plan["all_ready"] is False
    assert all(not st["ready"] for st in plan["stages"])
    assert not empty_interim.exists()

    with pytest.raises(FileNotFoundError, match="missing prerequisite inputs"):
        run_preprocessing_pipeline(
            project_root=tmp_path,
            raw_dir=empty_raw,
            interim_dir=empty_interim,
            final_dir=empty_final,
        )

    with pytest.raises(RuntimeError, match="requires network access"):
        run_preprocessing_pipeline(
            project_root=tmp_path,
            raw_dir=empty_raw,
            interim_dir=empty_interim,
            final_dir=empty_final,
            stages=["phase1_1_extract_complete_traffic"],
            include_remote_traffic=False,
        )

    with pytest.raises(ValueError, match="Unknown pipeline stage"):
        plan_preprocessing_pipeline(stages=["nonexistent_stage"])


def test_orchestrator_and_windowing_imports_have_no_side_effects(tmp_path: Path):
    """Importing pipeline, windowing, and build_provenance in an empty cwd must create zero files."""
    script = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import src.preprocessing.pipeline; import src.dataset.windowing; import src.preprocessing.build_provenance"
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert list(tmp_path.rglob("*")) == []


def test_windowing_orchestrator_validation_and_dry_run(tmp_path: Path):
    """Verify windowing.create_sliding_windows validates missing inputs, columns, and supports dry_run."""
    from src.dataset.windowing import REQUIRED_ALIGNED_COLUMNS, create_sliding_windows

    with pytest.raises(ValueError, match="Must provide either"):
        create_sliding_windows()

    with pytest.raises(FileNotFoundError, match="Aligned hourly dataset not found"):
        create_sliding_windows(aligned_parquet_path=tmp_path / "missing.parquet")

    bad_df = pd.DataFrame({"station_id": [66], "timestamp": ["2019-01-01 00:00:00"]})
    with pytest.raises(ValueError, match="missing required columns"):
        create_sliding_windows(df_aligned=bad_df, dry_run=True)

    valid_cols_df = pd.DataFrame({col: [0.0] for col in REQUIRED_ALIGNED_COLUMNS})
    res = create_sliding_windows(df_aligned=valid_cols_df, output_dir=tmp_path / "win_out", dry_run=True)
    assert res["status"] == "DRY_RUN_READY"
    assert res["window_length"] == 24
    assert not (tmp_path / "win_out").exists()


def test_temporal_alignment_missing_input_guard(tmp_path: Path):
    """Verify align_air_and_meteorology raises FileNotFoundError before creating output dirs."""
    from src.preprocessing.temporal_alignment import align_air_and_meteorology

    out_pq = tmp_path / "aligned" / "aligned_air_met_hourly.parquet"
    with pytest.raises(FileNotFoundError):
        align_air_and_meteorology(
            aq_path=tmp_path / "missing_aq.parquet",
            met_path=tmp_path / "missing_met.parquet",
            output_path=out_pq,
        )
    assert not out_pq.parent.exists()


def test_offline_pipeline_never_targets_frozen_package():
    """Ensure DEFAULT_OFFLINE_STAGES never write into data/final/."""
    from src.preprocessing.pipeline import DEFAULT_OFFLINE_STAGES, STAGE_MAP

    for stage_id in DEFAULT_OFFLINE_STAGES:
        spec = STAGE_MAP[stage_id]
        assert not spec.requires_network
        assert all(not out.startswith("final:") for out in spec.produced_outputs)


def test_deterministic_offline_pipeline_execution_on_fixture(tmp_path: Path):
    """Execute provenance and spatial-foundation stages end-to-end on a 16-station synthetic fixture."""
    from src.preprocessing.pipeline import run_preprocessing_pipeline

    raw_dir = tmp_path / "raw"
    interim_dir = tmp_path / "interim"
    (raw_dir / "station_metadata").mkdir(parents=True)
    (raw_dir / "traffic").mkdir(parents=True)

    st_csv = raw_dir / "station_metadata" / "air_quality_stations.csv"
    pd.DataFrame(
        [
            {
                "station_id": 66 + i,
                "station_name": f"ST_{i}",
                "station_type": "General",
                "latitude": 22.28 + 0.01 * i,
                "longitude": 114.12 + 0.01 * i,
                "in_ctdi_study": True,
            }
            for i in range(16)
        ]
    ).to_csv(st_csv, index=False)

    tr_csv = raw_dir / "traffic" / "traffic-speed-info.csv"
    pd.DataFrame(
        [
            {
                "link_id": "L1",
                "link_name_en": "Link 1",
                "start_node_latitude": 22.30,
                "start_node_longitude": 114.15,
                "end_node_latitude": 22.31,
                "end_node_longitude": 114.16,
            }
        ]
    ).to_csv(tr_csv, index=False)

    manifest_src = raw_dir / "source_manifest.json"
    manifest_src.write_text(json.dumps({"sources": []}), encoding="utf-8")

    out = run_preprocessing_pipeline(
        project_root=tmp_path,
        raw_dir=raw_dir,
        interim_dir=interim_dir,
        stages=["phase1_provenance", "phase2_spatial_foundation"],
    )
    assert out["status"] == "COMPLETE"
    assert out["executed_stages"]["phase1_provenance"]["raw_files_hashed"] == 3
    assert out["executed_stages"]["phase2_spatial_foundation"]["distance_matrix_shape"] == [16, 16]
    assert (interim_dir / "aligned" / "spatial_distance_matrix.npy").exists()
    assert (interim_dir / "aligned" / "station_traffic_mapping.parquet").exists()


def test_deterministic_window_and_mask_firewall_fixture():
    """Verify synthetic 24x13 window missingness parity and benchmark target firewall invariants."""
    from src.dataset.missingness import ExperimentalMaskGenerator
    from src.dataset.normalization import CANONICAL_13_CHANNELS, FeatureNormalizer

    rng = np.random.default_rng(2026)
    x = rng.normal(loc=20.0, scale=5.0, size=(2, 24, 13)).astype(np.float32)
    x[0, 3:6, 0] = np.nan
    m_nat = (~np.isnan(x)).astype(np.int64)

    df_fit = pd.DataFrame(x.reshape(-1, 13), columns=CANONICAL_13_CHANNELS)
    normalizer = FeatureNormalizer()
    stats = normalizer.fit_from_dataframe(df_fit)
    assert set(stats["channels"].keys()) == set(CANONICAL_13_CHANNELS)

    gen = ExperimentalMaskGenerator(seed=42)
    m_obs, m_tgt, _, _ = gen.create_mask(m_nat[0], pattern="random", rate=0.30, seed=42)
    assert np.sum(m_tgt * (1 - m_nat[0])) == 0
    assert np.array_equal(m_nat[0], m_obs + m_tgt)


# ==============================================================================
# Production Data Integrity & Recovered Artifact Verification Tests
# ==============================================================================


def test_prod_raw_manifest_and_source_manifest_parity():
    """Verify all 682 tracked raw files and historical source_manifest.json SHA-256 digests."""
    from src.preprocessing.build_provenance import verify_raw_manifest

    raw_dir = PROJECT_ROOT / "data" / "raw"
    manifest_json = PROJECT_ROOT / "data" / "interim" / "metadata" / "raw_data_sha256_manifest.json"
    summary = verify_raw_manifest(raw_dir, manifest_json, raw_dir / "source_manifest.json")

    assert summary["tracked_files_verified"] == 682
    assert summary["disk_count"] == 682
    assert summary["missing"] == []
    assert summary["modified"] == []
    assert summary["unexpected"] == []
    assert summary["source_manifest_mismatches"] == []


def test_prod_recovered_interim_and_frozen_package_consistency():
    """Verify recovered data/interim artifacts match raw grid invariants and frozen v1.0 hashes."""
    interim_dir = PROJECT_ROOT / "data" / "interim"
    final_dir = PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0"

    # 1. Phase 2.1 aligned AQ + Meteorology
    aligned_aq_met = pd.read_parquet(interim_dir / "aligned" / "aligned_air_met_hourly.parquet")
    assert aligned_aq_met.shape == (420864, 14)
    pollutants = ["pm25", "pm10", "no2", "so2", "o3"]
    assert int(aligned_aq_met[pollutants].isna().sum().sum()) == 55876
    met_cols = ["pressure", "relative_humidity", "temperature", "rainfall", "wind_direction", "wind_speed"]
    assert int(aligned_aq_met[met_cols].isna().sum().sum()) == 0
    assert "visibility" not in aligned_aq_met.columns

    # 2. Spatial distance matrix parity
    dm_root = np.load(interim_dir / "spatial_distance_matrix.npy")
    dm_aligned = np.load(interim_dir / "aligned" / "spatial_distance_matrix.npy")
    assert dm_root.shape == dm_aligned.shape == (16, 16)
    assert np.allclose(dm_root, dm_aligned, atol=0.0)

    # 3. Exact hash parity between recovered Phase 3/4B interim files and frozen package v1.0
    parity_pairs = [
        (
            interim_dir / "windows" / "window_metadata.parquet",
            final_dir / "metadata" / "window_metadata.parquet",
        ),
        (
            interim_dir / "experiments" / "normalization" / "normalization_stats.json",
            final_dir / "metadata" / "normalization_stats.json",
        ),
        (
            interim_dir / "experiments" / "masks" / "test_benchmark_masks.parquet",
            final_dir / "masks" / "test_benchmark_masks.parquet",
        ),
        (
            interim_dir / "experiments" / "metadata" / "masking_statistics.json",
            final_dir / "metadata" / "masking_statistics.json",
        ),
    ]
    for interim_path, final_path in parity_pairs:
        assert interim_path.exists(), f"Missing recovered interim file: {interim_path}"
        assert _sha256(interim_path) == _sha256(final_path)

    # 4. Split manifest alignment against frozen split_manifest.csv
    split_json = json.loads((interim_dir / "experiments" / "splits" / "split_manifest.json").read_text())
    df_split_csv = pd.read_csv(final_dir / "metadata" / "split_manifest.csv")
    for _, row in df_split_csv.iterrows():
        sp_name = row["split_name"]
        assert split_json["splits"][sp_name]["window_count"] == int(row["window_count"])

    # 5. Historical pre-Phase-2 prototype file preserved separately without corrupting Phase 2 outputs
    legacy_path = interim_dir / "aligned_hourly_features.parquet"
    assert legacy_path.exists()
    df_legacy = pd.read_parquet(legacy_path)
    assert "traffic_volume" in df_legacy.columns
    assert "traffic_congestion" not in df_legacy.columns
