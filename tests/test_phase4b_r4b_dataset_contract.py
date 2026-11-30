"""Phase 4B-R.4B comprehensive regression suite for scientific corrections, contracts, and HK dataset."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
import torch
from torch.utils.data import DataLoader

from src.dataset.configurations import (
    DEFAULT_CONFIGURATION_ID,
    TEMPORAL_ALIGNMENT_CONTRACT,
    build_canonical_feature_schema,
    build_configuration_registry,
    resolve_configuration,
)
from src.dataset.contract import (
    DEFAULT_DATASET_CONTRACT_PATH,
    load_hong_kong_dataset_contract,
    validate_hong_kong_dataset_contract,
)
from src.dataset.hk_dataset import (
    BENCHMARK_SCENARIO_PATHS,
    HongKongSpatialTemporalDataset,
    to_model_inputs,
)
from src.dataset.normalization import (
    CANONICAL_13_CHANNELS,
    DEFAULT_NORMALIZATION_ARTIFACT_PATH,
    FeatureNormalizer,
    build_all_normalization_artifacts,
    load_configuration_normalizer,
)
from src.dataset.spatial import (
    DEFAULT_SPATIAL_CONTRACT_PATH,
    HongKongSpatialContract,
    build_spatial_contract,
    build_synchronized_group_index,
    compute_haversine_distance_matrix,
    validate_distance_matrix,
)
from src.dataset.transformations import (
    DEFAULT_ANOMALY_ARTIFACT_PATH,
    LOCAL_RADIUS_MASK_ID,
    TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,
    apply_local_radius_traffic_mask,
    apply_traffic_double_aggregation_fix,
    load_traffic_anomaly_spec,
)
from src.preprocessing.traffic_hourly_aggregation import (
    consolidate_monthly_link_hours,
    validate_unique_link_hours,
)
from src.preprocessing.traffic_spatial_mapping import project_traffic_to_stations


PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Module Hygiene & Clean Imports
# ---------------------------------------------------------------------------


def test_new_dataset_modules_import_without_side_effects(tmp_path: Path):
    """Verify new Phase 4B-R.4B modules import cleanly in an isolated CWD with zero side effects."""
    modules = [
        "src.dataset",
        "src.dataset.configurations",
        "src.dataset.transformations",
        "src.dataset.spatial",
        "src.dataset.normalization",
        "src.dataset.hk_dataset",
        "src.dataset.contract",
        "src.preprocessing.traffic_hourly_aggregation",
        "src.preprocessing.traffic_spatial_mapping",
    ]
    script = "; ".join(f"import {m}" for m in modules)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=str(tmp_path),
        env={"PYTHONPATH": str(PROJECT_ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Isolated import failed:\n{proc.stderr}"
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------
# Step B: Upstream Monthly Traffic Consolidation & Uniqueness Guards (8 tests)
# ---------------------------------------------------------------------------


def test_step_b_identical_duplicate_link_hours_collapse_cleanly():
    df = pd.DataFrame([
        {
            "link_id": "1001",
            "hourly_timestamp": "2020-01-31 23:00:00",
            "traffic_speed_hourly": 54.0,
            "traffic_congestion_hourly": 0.25,
            "observation_count": 15,
            "coverage_pct": 50.0,
            "is_sufficient_observations": True,
        },
        {
            "link_id": "1001",
            "hourly_timestamp": "2020-01-31 23:00:00",
            "traffic_speed_hourly": 54.0,
            "traffic_congestion_hourly": 0.25,
            "observation_count": 15,
            "coverage_pct": 50.0,
            "is_sufficient_observations": True,
        },
    ])
    out, diag = consolidate_monthly_link_hours(df)
    assert len(out) == 1
    assert diag["identical_duplicate_keys"] == 1
    assert diag["identical_rows_removed"] == 1
    assert out.loc[0, "traffic_speed_hourly"] == pytest.approx(54.0)
    validate_unique_link_hours(out)


def test_step_b_split_month_partial_aggregates_merge_via_weighted_mean():
    df = pd.DataFrame([
        {
            "link_id": "2002",
            "hourly_timestamp": "2020-01-31 23:00:00",
            "traffic_speed_hourly": 60.0,
            "traffic_congestion_hourly": 0.1,
            "observation_count": 10,
            "coverage_pct": 33.3,
            "is_sufficient_observations": True,
        },
        {
            "link_id": "2002",
            "hourly_timestamp": "2020-01-31 23:00:00",
            "traffic_speed_hourly": 30.0,
            "traffic_congestion_hourly": 0.4,
            "observation_count": 20,
            "coverage_pct": 66.7,
            "is_sufficient_observations": True,
        },
    ])
    out, diag = consolidate_monthly_link_hours(df)
    assert len(out) == 1
    assert diag["weighted_merged_keys"] == 1
    assert diag["excess_count_ambiguity_keys"] == 0
    assert out.loc[0, "observation_count"] == 30
    assert out.loc[0, "traffic_speed_hourly"] == pytest.approx(40.0, abs=1e-4)
    assert out.loc[0, "traffic_congestion_hourly"] == pytest.approx(0.3, abs=1e-4)


def test_step_b_excess_observation_count_flags_ambiguity_without_summing_speeds():
    df = pd.DataFrame([
        {
            "link_id": "2003",
            "hourly_timestamp": "2020-03-31 23:00:00",
            "traffic_speed_hourly": 50.0,
            "traffic_congestion_hourly": 0.2,
            "observation_count": 25,
            "coverage_pct": 83.3,
            "is_sufficient_observations": True,
        },
        {
            "link_id": "2003",
            "hourly_timestamp": "2020-03-31 23:00:00",
            "traffic_speed_hourly": 70.0,
            "traffic_congestion_hourly": 0.0,
            "observation_count": 25,
            "coverage_pct": 83.3,
            "is_sufficient_observations": True,
        },
    ])
    out, diag = consolidate_monthly_link_hours(df)
    assert len(out) == 1
    assert diag["excess_count_ambiguity_keys"] == 1
    assert out.loc[0, "traffic_speed_hourly"] == pytest.approx(60.0)


def test_step_b_conflicting_duplicates_fail_when_weighted_merge_disabled():
    df = pd.DataFrame([
        {"link_id": "1", "hourly_timestamp": "2020-01-31 23:00:00", "traffic_speed_hourly": 50.0, "traffic_congestion_hourly": 0.1, "observation_count": 10},
        {"link_id": "1", "hourly_timestamp": "2020-01-31 23:00:00", "traffic_speed_hourly": 60.0, "traffic_congestion_hourly": 0.2, "observation_count": 10},
    ])
    with pytest.raises(ValueError, match="weighted merge disabled"):
        consolidate_monthly_link_hours(df, allow_weighted_partial_merge=False)


def test_step_b_conflicting_duplicates_fail_with_invalid_observation_counts():
    df_zero = pd.DataFrame([
        {"link_id": "1", "hourly_timestamp": "2020-01-31 23:00:00", "traffic_speed_hourly": 50.0, "traffic_congestion_hourly": 0.1, "observation_count": 0},
        {"link_id": "1", "hourly_timestamp": "2020-01-31 23:00:00", "traffic_speed_hourly": 60.0, "traffic_congestion_hourly": 0.2, "observation_count": 10},
    ])
    with pytest.raises(ValueError, match="valid positive observation_count"):
        consolidate_monthly_link_hours(df_zero)

    df_no_cnt = df_zero.drop(columns=["observation_count"])
    with pytest.raises(ValueError, match="missing 'observation_count'"):
        consolidate_monthly_link_hours(df_no_cnt)


def test_step_b_nan_sibling_channel_reconciles_gracefully():
    df = pd.DataFrame([
        {"link_id": "1", "hourly_timestamp": "2020-01-31 23:00:00", "traffic_speed_hourly": 55.0, "traffic_congestion_hourly": np.nan, "observation_count": 12},
        {"link_id": "1", "hourly_timestamp": "2020-01-31 23:00:00", "traffic_speed_hourly": 55.0, "traffic_congestion_hourly": 0.25, "observation_count": 18},
    ])
    out, _ = consolidate_monthly_link_hours(df)
    assert out.loc[0, "traffic_speed_hourly"] == pytest.approx(55.0)
    assert out.loc[0, "traffic_congestion_hourly"] == pytest.approx(0.25)


def test_step_b_validate_unique_link_hours_rejects_duplicates():
    df = pd.DataFrame([
        {"link_id": "1", "hourly_timestamp": "2020-01-01 00:00:00"},
        {"link_id": "1", "hourly_timestamp": "2020-01-01 00:00:00"},
    ])
    with pytest.raises(ValueError, match="Duplicate"):
        validate_unique_link_hours(df)


def test_step_b_empty_dataframe_consolidation():
    out, diag = consolidate_monthly_link_hours(pd.DataFrame())
    assert out.empty
    assert diag["input_rows"] == 0
    assert diag["output_rows"] == 0


# ---------------------------------------------------------------------------
# Step C: Spatial IDW Normalization Tests (10 tests)
# ---------------------------------------------------------------------------


def _make_weights_fixture() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "station_id": 66,
            "station_name": "Central",
            "link_id": "L1",
            "distance_km": 2.0,
            "idw_weight_global": 0.75,
            "idw_weight_local": 0.75,
        },
        {
            "station_id": 66,
            "station_name": "Central",
            "link_id": "L2",
            "distance_km": 4.0,
            "idw_weight_global": 0.25,
            "idw_weight_local": 0.25,
        },
        {
            "station_id": 82,
            "station_name": "Tap Mun",
            "link_id": "L1",
            "distance_km": 24.7,
            "idw_weight_global": 0.6,
            "idw_weight_local": 0.0,
        },
        {
            "station_id": 82,
            "station_name": "Tap Mun",
            "link_id": "L2",
            "distance_km": 25.0,
            "idw_weight_global": 0.4,
            "idw_weight_local": 0.0,
        },
    ])


def test_step_c_partial_missing_links_renormalize_realized_weights():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 10:00:00", "traffic_speed_hourly": 60.0, "traffic_congestion_hourly": 0.2},
        # L2 omitted completely -> realized weight is 0.75 at station 66, should still produce 60.0 (not 45.0!)
    ])
    out = project_traffic_to_stations(df_w, df_h)
    row_66 = out[out["station_id"] == 66].iloc[0]
    assert row_66["traffic_speed_station_hourly"] == pytest.approx(60.0)
    assert row_66["traffic_congestion_station_hourly"] == pytest.approx(0.2)


def test_step_c_all_links_nan_emits_nan_never_zero():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 11:00:00", "traffic_speed_hourly": np.nan, "traffic_congestion_hourly": np.nan},
        {"link_id": "L2", "hourly_timestamp": "2020-05-01 11:00:00", "traffic_speed_hourly": np.nan, "traffic_congestion_hourly": np.nan},
    ])
    out = project_traffic_to_stations(df_w, df_h)
    assert out["traffic_speed_station_hourly"].isna().all()
    assert out["traffic_congestion_station_hourly"].isna().all()


def test_step_c_independent_denominators_speed_valid_congestion_nan():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 12:00:00", "traffic_speed_hourly": 40.0, "traffic_congestion_hourly": np.nan},
        {"link_id": "L2", "hourly_timestamp": "2020-05-01 12:00:00", "traffic_speed_hourly": 80.0, "traffic_congestion_hourly": np.nan},
    ])
    out = project_traffic_to_stations(df_w, df_h)
    row_66 = out[out["station_id"] == 66].iloc[0]
    assert row_66["traffic_speed_station_hourly"] == pytest.approx(50.0)  # 0.75*40 + 0.25*80
    assert np.isnan(row_66["traffic_congestion_station_hourly"])


def test_step_c_independent_denominators_congestion_valid_speed_nan():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 13:00:00", "traffic_speed_hourly": np.nan, "traffic_congestion_hourly": 0.4},
        {"link_id": "L2", "hourly_timestamp": "2020-05-01 13:00:00", "traffic_speed_hourly": np.nan, "traffic_congestion_hourly": 0.8},
    ])
    out = project_traffic_to_stations(df_w, df_h)
    row_66 = out[out["station_id"] == 66].iloc[0]
    assert np.isnan(row_66["traffic_speed_station_hourly"])
    assert row_66["traffic_congestion_station_hourly"] == pytest.approx(0.5)  # 0.75*0.4 + 0.25*0.8


def test_step_c_rejects_negative_and_nonfinite_weights():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([{"link_id": "L1", "hourly_timestamp": "2020-05-01 10:00:00", "traffic_speed_hourly": 50.0, "traffic_congestion_hourly": 0.1}])

    bad_neg = df_w.copy()
    bad_neg.loc[0, "idw_weight_global"] = -0.1
    with pytest.raises(ValueError, match="finite and non-negative"):
        project_traffic_to_stations(bad_neg, df_h)

    bad_nan = df_w.copy()
    bad_nan.loc[0, "idw_weight_global"] = np.nan
    with pytest.raises(ValueError, match="finite and non-negative"):
        project_traffic_to_stations(bad_nan, df_h)


def test_step_c_rejects_duplicate_link_hours_input():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 10:00:00", "traffic_speed_hourly": 50.0, "traffic_congestion_hourly": 0.1},
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 10:00:00", "traffic_speed_hourly": 50.0, "traffic_congestion_hourly": 0.1},
    ])
    with pytest.raises(ValueError, match="Duplicate"):
        project_traffic_to_stations(df_w, df_h)


def test_step_c_local_radius_zero_weights_emit_nan_for_remote_station():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 14:00:00", "traffic_speed_hourly": 60.0, "traffic_congestion_hourly": 0.2},
    ])
    out = project_traffic_to_stations(df_w, df_h, use_local_radius=True)
    row_66 = out[out["station_id"] == 66].iloc[0]
    row_82 = out[out["station_id"] == 82].iloc[0]
    assert row_66["traffic_speed_station_hourly"] == pytest.approx(60.0)
    assert np.isnan(row_82["traffic_speed_station_hourly"])
    assert np.isnan(row_82["traffic_congestion_station_hourly"])


def test_step_c_empty_hourly_returns_exact_schema():
    df_w = _make_weights_fixture()
    empty_h = pd.DataFrame(columns=["link_id", "hourly_timestamp", "traffic_speed_hourly", "traffic_congestion_hourly"])
    out = project_traffic_to_stations(df_w, empty_h)
    assert out.empty
    assert list(out.columns) == [
        "station_id",
        "timestamp",
        "traffic_speed_station_hourly",
        "traffic_congestion_station_hourly",
        "contributing_links_count",
        "nearest_link_distance_km",
        "spatial_confidence_flag",
    ]


def test_step_c_output_deterministically_sorted():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L1", "hourly_timestamp": "2020-05-02 00:00:00", "traffic_speed_hourly": 50.0, "traffic_congestion_hourly": 0.1},
        {"link_id": "L1", "hourly_timestamp": "2020-05-01 00:00:00", "traffic_speed_hourly": 52.0, "traffic_congestion_hourly": 0.2},
    ])
    out = project_traffic_to_stations(df_w, df_h)
    pairs = list(zip(out["station_id"].tolist(), out["timestamp"].tolist()))
    assert pairs == sorted(pairs)


def test_step_c_single_contributing_link_preserves_exact_value_independent_of_weight_scale():
    df_w = _make_weights_fixture()
    df_h = pd.DataFrame([
        {"link_id": "L2", "hourly_timestamp": "2020-05-01 15:00:00", "traffic_speed_hourly": 42.35, "traffic_congestion_hourly": 0.3125},
    ])
    out = project_traffic_to_stations(df_w, df_h)
    row_66 = out[out["station_id"] == 66].iloc[0]
    assert row_66["traffic_speed_station_hourly"] == pytest.approx(42.35, abs=1e-4)
    assert row_66["traffic_congestion_station_hourly"] == pytest.approx(0.3125, abs=1e-4)


# ---------------------------------------------------------------------------
# Step D: Runtime Traffic Double-Aggregation Fix & Local-Radius Variant
# ---------------------------------------------------------------------------


def test_step_d_traffic_anomaly_artifact_matches_phase4b_r4a_evidence():
    spec = load_traffic_anomaly_spec(DEFAULT_ANOMALY_ARTIFACT_PATH)
    assert spec["transformation_id"] == TRAFFIC_DOUBLE_AGGREGATION_FIX_ID
    assert spec["exact_affected_timestamps_count"] == 36
    assert spec["month_end_23h_count"] == 35
    assert spec["extra_timestamps"] == ["2020-09-30 13:00:00"]
    assert spec["expected_unique_station_hours"] == 576
    assert spec["timestamp_list_sha256"] == "9898d5ffd8ee38577ffb61210d8468c8f40dc20fd9d89eff89f6552322fa2ec3"


def test_step_d_s02_fix_overlapping_windows_and_non_value_idempotence():
    spec = {"affected_timestamps": ["2020-01-31 23:00:00"], "timestamp_list_sha256": "abc", "scientific_limitation": "test"}
    # Window 0 starts 2020-01-31 00:00:00 (affected hour at t=23)
    # Window 1 starts 2020-01-31 23:00:00 (same affected hour at t=0)
    x = np.full((2, 24, 3), 10.0, dtype=np.float32)
    x[:, :, 1] = 124.0   # traffic_speed
    x[:, :, 2] = 0.24    # traffic_congestion
    x[1, 1, 1] = np.nan  # natural NaN preserved

    out, applied, report = apply_traffic_double_aggregation_fix(
        x,
        ["2020-01-31 00:00:00", "2020-01-31 23:00:00"],
        ["pm25", "traffic_speed", "traffic_congestion"],
        anomaly_spec=spec,
    )
    assert applied == (TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,)
    assert out[0, 23, 1] == pytest.approx(62.0)
    assert out[1, 0, 1] == pytest.approx(62.0)
    assert out[0, 23, 2] == pytest.approx(0.12)
    assert out[0, 22, 1] == pytest.approx(124.0)  # unaffected hour untouched
    assert out[0, 23, 0] == pytest.approx(10.0)   # pollutant channel untouched
    assert np.isnan(out[1, 1, 1])                 # natural NaN untouched
    assert report["affected_windows"] == 2

    # Strict non-value-based idempotence: calling again must fail loudly
    with pytest.raises(RuntimeError, match="already been applied"):
        apply_traffic_double_aggregation_fix(
            out,
            ["2020-01-31 00:00:00", "2020-01-31 23:00:00"],
            ["pm25", "traffic_speed", "traffic_congestion"],
            applied_transformations=applied,
            anomaly_spec=spec,
        )


def test_step_d_local_radius_mask_sets_nan_never_zero_and_enforces_idempotence():
    x = np.full((2, 4, 3), 50.0, dtype=np.float32)
    nat = np.ones_like(x, dtype=np.uint8)
    out, out_mask, applied, report = apply_local_radius_traffic_mask(
        x,
        [66, 82],
        ["pm25", "traffic_speed", "traffic_congestion"],
        natural_mask=nat,
        local_station_ids=[66],
    )
    assert applied == (LOCAL_RADIUS_MASK_ID,)
    assert np.isfinite(out[0]).all()
    assert np.isnan(out[1, :, 1:3]).all()
    assert np.all(out_mask[1, :, 1:3] == 0)
    assert np.all(out_mask[1, :, 0] == 1)
    assert report["remote_masked_station_ids"] == [82]

    with pytest.raises(RuntimeError, match="already been applied"):
        apply_local_radius_traffic_mask(
            out,
            [66, 82],
            ["pm25", "traffic_speed", "traffic_congestion"],
            applied_transformations=applied,
        )


# ---------------------------------------------------------------------------
# Steps E/F & H/I: Configs, Spatial Alignment, Normalization Subsets
# ---------------------------------------------------------------------------


def test_steps_ef_configurations_defaults_and_temporal_policy():
    default_cfg = resolve_configuration(None)
    assert default_cfg.config_id == DEFAULT_CONFIGURATION_ID == "hk-b"
    assert default_cfg.num_channels == 11
    assert default_cfg.requires_traffic is False
    assert "wind_speed" in default_cfg.feature_names
    ws_idx = default_cfg.feature_names.index("wind_speed")
    assert default_cfg.physical_units[ws_idx] == "m/s"

    reg = build_configuration_registry()
    assert reg["hk-a"].num_channels == 5
    assert reg["hk-c"].num_channels == 13
    assert reg["hk-c"].applied_transformations == (TRAFFIC_DOUBLE_AGGREGATION_FIX_ID,)
    assert reg["hk-c-local-mask-v1"].is_experimental_variant is True
    assert reg["hk-c-local-mask-v1"].applied_transformations == (TRAFFIC_DOUBLE_AGGREGATION_FIX_ID, LOCAL_RADIUS_MASK_ID)
    assert reg["hk-v1.0-raw"].is_historical_unmodified is True
    assert TEMPORAL_ALIGNMENT_CONTRACT["join_shift_hours"] == 0

    with pytest.raises(ValueError, match="Unknown dataset configuration"):
        resolve_configuration("nonexistent-config")

    schema = build_canonical_feature_schema()
    assert len(schema) == 13
    assert schema[10]["physical_unit"] == "m/s"


def test_steps_hi_shuffled_station_metadata_and_synchronized_group_indexing(tmp_path: Path):
    # Shuffled 3-station fixture
    df_meta = pd.DataFrame([
        {"station_id": 82, "station_code": "TP", "station_name": "Tap Mun", "station_type": "Rural", "latitude": 22.47, "longitude": 114.36, "in_ctdi_study": True},
        {"station_id": 66, "station_code": "CW", "station_name": "Central/Western", "station_type": "General", "latitude": 22.28, "longitude": 114.14, "in_ctdi_study": True},
        {"station_id": 71, "station_code": "KT", "station_name": "Kwun Tong", "station_type": "General", "latitude": 22.31, "longitude": 114.22, "in_ctdi_study": True},
    ])
    mat_sorted, sorted_ids = compute_haversine_distance_matrix(df_meta)
    assert sorted_ids == [66, 71, 82]
    info = validate_distance_matrix(mat_sorted, expected_num_stations=3)
    assert info["shape"] == [3, 3]

    # Check shuffled window rows reorder strictly onto [66, 71, 82]
    win_meta = pd.DataFrame([
        {"window_id": 10, "station_id": 82, "start_timestamp": "2020-01-01 00:00:00", "end_timestamp": "2020-01-01 23:00:00", "temporal_split": "train"},
        {"window_id": 11, "station_id": 66, "start_timestamp": "2020-01-01 00:00:00", "end_timestamp": "2020-01-01 23:00:00", "temporal_split": "train"},
        {"window_id": 12, "station_id": 71, "start_timestamp": "2020-01-01 00:00:00", "end_timestamp": "2020-01-01 23:00:00", "temporal_split": "train"},
    ])
    grp = build_synchronized_group_index(
        win_meta,
        [10, 11, 12],
        [82, 66, 71],
        split_name="train",
        canonical_station_ids=[66, 71, 82],
    )
    assert grp["row_indices"].tolist() == [[1, 2, 0]]
    assert grp["window_ids"].tolist() == [[11, 12, 10]]

    # Incomplete group must raise ValueError
    with pytest.raises(ValueError, match="Incomplete 16-station group"):
        build_synchronized_group_index(
            win_meta.iloc[:2],
            [10, 11],
            [82, 66],
            split_name="train",
            canonical_station_ids=[66, 71, 82],
        )

    # Split contamination must raise ValueError
    bad_split = win_meta.copy()
    bad_split.loc[0, "temporal_split"] = "test"
    with pytest.raises(ValueError, match="Split contamination"):
        build_synchronized_group_index(
            bad_split,
            [10, 11, 12],
            [82, 66, 71],
            split_name="train",
            canonical_station_ids=[66, 71, 82],
        )


def test_step_k_subset_channel_normalization_and_log1p_roundtrip():
    norm_b = load_configuration_normalizer("hk-b", stats_artifact_path=DEFAULT_NORMALIZATION_ARTIFACT_PATH)
    assert norm_b.stats["channel_order"] == list(resolve_configuration("hk-b").feature_names)

    rng = np.random.default_rng(7)
    x_b = rng.uniform(0.5, 25.0, size=(2, 6, 11)).astype(np.float32)
    x_norm = norm_b.transform(x_b, mode="z_score")
    x_rec = norm_b.denormalize(x_norm, mode="z_score")
    np.testing.assert_allclose(x_rec, x_b, rtol=1e-5, atol=1e-4)

    # Rainfall log1p ablation on 11-channel subset
    x_b_rain = x_b.copy()
    x_b_rain[:, :, 8] = np.array([[0.0, 0.2, 5.0, 12.0, 0.0, 1.5], [0.0, 0.0, 3.0, 0.0, 8.0, 0.1]], dtype=np.float32)
    x_log = norm_b.transform(x_b_rain, mode="log1p", channels=list(norm_b.stats["channel_order"]))
    x_log_rec = norm_b.denormalize(x_log, mode="log1p")
    np.testing.assert_allclose(x_log_rec, x_b_rain, rtol=1e-4, atol=1e-4)

    # Legacy 13-channel stats must reject C=11 when channels=None, but accept explicit channels=[...]
    legacy_stats = json.loads(
        (PROJECT_ROOT / "data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/normalization_stats.json").read_text(encoding="utf-8")
    )
    leg_norm = FeatureNormalizer(stats=legacy_stats)
    with pytest.raises(ValueError, match="Expected last dimension 13"):
        leg_norm.transform(x_b)
    x_leg_sub = leg_norm.transform(x_b, channels=CANONICAL_13_CHANNELS[:11])
    np.testing.assert_allclose(x_leg_sub, x_norm, rtol=1e-5, atol=1e-5)


# ---------------------------------------------------------------------------
# Step L Synthetic Fixture: Synchronized Loader, Target Firewall, DataLoader
# ---------------------------------------------------------------------------


def _build_tiny_dataset_fixture(root_dir: Path) -> Path:
    pkg = root_dir / "tiny_v1"
    meta_dir = pkg / "metadata"
    train_dir = pkg / "train"
    test_dir = pkg / "test"
    mask_dir = pkg / "masks" / "mcar"
    for d in (meta_dir, train_dir, test_dir, mask_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Copy exact verified metadata schema & stats structure
    src_meta = PROJECT_ROOT / "data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata"
    (meta_dir / "channel_schema.csv").write_text((src_meta / "channel_schema.csv").read_text(encoding="utf-8"), encoding="utf-8")
    (meta_dir / "normalization_stats.json").write_text((src_meta / "normalization_stats.json").read_text(encoding="utf-8"), encoding="utf-8")

    # 16 stations in shuffled CSV row order
    df_st = pd.read_csv(src_meta / "station_metadata.csv")
    df_st = df_st.sample(frac=1.0, random_state=99).reset_index(drop=True)
    df_st.to_csv(meta_dir / "station_metadata.csv", index=False)

    station_ids = sorted(df_st["station_id"].astype(int).tolist())
    # Create 2 synchronized test timestamps x 16 shuffled stations = 32 rows, including one S02 hour
    starts = ["2021-08-31 23:00:00", "2021-09-05 00:00:00"]
    rows_meta = []
    wid_list = []
    sid_list = []
    x_test = np.full((32, 24, 13), 25.0, dtype=np.float32)
    m_nat = np.ones((32, 24, 13), dtype=np.uint8)
    m_tgt = np.zeros((32, 24, 13), dtype=np.uint8)

    wid = 100
    for g_idx, ts in enumerate(starts):
        ts_start = pd.Timestamp(ts)
        ts_end = ts_start + pd.Timedelta(hours=23)
        rev_sids = list(reversed(station_ids)) if g_idx == 1 else station_ids
        for st in rev_sids:
            row_pos = len(wid_list)
            # Station-specific pollutant signature & S02 doubled traffic on t=0 of g_idx=0
            x_test[row_pos, :, 0] = float(st)
            if g_idx == 0:
                x_test[row_pos, 0, 11] = 120.0
                x_test[row_pos, 0, 12] = 0.40
            else:
                x_test[row_pos, 0, 11] = 60.0
                x_test[row_pos, 0, 12] = 0.20
            # Natural NaN at (t=5, pm10)
            x_test[row_pos, 5, 1] = np.nan
            m_nat[row_pos, 5, 1] = 0
            # Held-out target at (t=2, pm25)
            m_tgt[row_pos, 2, 0] = 1

            rows_meta.append({
                "window_id": wid,
                "station_id": st,
                "start_timestamp": ts_start.strftime("%Y-%m-%d %H:%M:%S"),
                "end_timestamp": ts_end.strftime("%Y-%m-%d %H:%M:%S"),
                "temporal_split": "test",
            })
            wid_list.append(wid)
            sid_list.append(st)
            wid += 1

    # Also 1 train group for normalization fallback
    x_tr = np.full((16, 24, 13), 20.0, dtype=np.float32)
    m_tr = np.ones((16, 24, 13), dtype=np.uint8)
    tr_wids = []
    tr_sids = []
    for i, st in enumerate(station_ids):
        rows_meta.append({
            "window_id": i,
            "station_id": st,
            "start_timestamp": "2020-01-31 23:00:00",
            "end_timestamp": "2020-02-01 22:00:00",
            "temporal_split": "train",
        })
        tr_wids.append(i)
        tr_sids.append(st)

    pd.DataFrame(rows_meta).to_parquet(meta_dir / "window_metadata.parquet", index=False)
    np.savez(train_dir / "X_train.npz", X=x_tr, window_id=np.array(tr_wids), station_id=np.array(tr_sids))
    np.savez(train_dir / "M_natural_train.npz", M_natural=m_tr, window_id=np.array(tr_wids), station_id=np.array(tr_sids))
    np.savez(test_dir / "X_test.npz", X=x_test, window_id=np.array(wid_list), station_id=np.array(sid_list))
    np.savez(test_dir / "M_natural_test.npz", M_natural=m_nat, window_id=np.array(wid_list), station_id=np.array(sid_list))
    np.savez(mask_dir / "mcar_10.npz", M_target=m_tgt, M_target_pollutants=m_tgt[:, :, :5], window_id=np.array(wid_list), station_id=np.array(sid_list))
    return pkg


def test_step_l_synthetic_synchronized_dataset_and_zero_leakage_firewall(tmp_path: Path):
    pkg = _build_tiny_dataset_fixture(tmp_path)

    ds_b = HongKongSpatialTemporalDataset(
        split="test",
        benchmark_scenario="mcar_10",
        dataset_dir=pkg,
        fill_value=-99.0,
    )
    assert ds_b.config_id == "hk-b"
    assert len(ds_b) == 2

    loader = DataLoader(ds_b, batch_size=2, shuffle=False)
    batch = next(iter(loader))
    assert tuple(batch["x_observed"].shape) == (2, 16, 24, 11)
    assert tuple(batch["distance_matrix"].shape) == (2, 16, 16)
    # Station axis must be canonical sorted ascending regardless of shuffled test rows
    assert batch["station_ids"][1].tolist() == sorted(batch["station_ids"][1].tolist())
    assert batch["target_physical"][1, 0, 0, 0].item() == pytest.approx(66.0)
    assert batch["target_physical"][1, 15, 0, 0].item() == pytest.approx(83.0)

    # Zero leakage at held-out target cell (t=2, pm25): hidden in x_observed & x_physical_observed
    assert torch.isnan(batch["x_physical_observed"][:, :, 2, 0]).all()
    assert (batch["x_observed"][:, :, 2, 0] == -99.0).all()
    assert (batch["model_observation_mask"][:, :, 2, 0] == 0).all()
    assert (batch["evaluation_mask"][:, :, 2, 0] == 1).all()
    assert batch["target_physical"][0, 0, 2, 0].item() == pytest.approx(66.0)

    model_inputs = to_model_inputs(batch)
    assert "target_physical" not in model_inputs
    assert "evaluation_mask" not in model_inputs

    # Verify S02 fix applied on hk-c in synthetic fixture
    ds_c = HongKongSpatialTemporalDataset(
        split="test",
        config_id="hk-c",
        dataset_dir=pkg,
        normalize=False,
    )
    s0 = ds_c[0]
    assert s0["target_physical"][0, 0, 11].item() == pytest.approx(60.0)  # 120.0 / 2.0
    assert s0["target_physical"][0, 0, 12].item() == pytest.approx(0.20)  # 0.40 / 2.0


# ---------------------------------------------------------------------------
# Production Integration Tests (Frozen Dataset v1.0 + configs/)
# ---------------------------------------------------------------------------


def test_prod_contract_and_companion_configs_verify_cleanly():
    res = validate_hong_kong_dataset_contract(DEFAULT_DATASET_CONTRACT_PATH, project_root=PROJECT_ROOT)
    assert res["valid"] is True
    assert res["default_configuration"] == "hk-b"
    assert res["verified_groups"] == {"train": 18385, "val": 3913, "test": 3889}

    contract = load_hong_kong_dataset_contract()
    assert len(contract["benchmark_scenarios"]) == 12
    assert set(contract["benchmark_scenarios"]) == set(BENCHMARK_SCENARIO_PATHS.keys())
    assert contract["physical_units"]["wind_speed"] == "m/s"

    # Cross-check persisted spatial contract against interim reference matrix
    sc = HongKongSpatialContract.from_json(DEFAULT_SPATIAL_CONTRACT_PATH)
    assert sc.station_ids == (66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83)
    ref_dmat = np.load(PROJECT_ROOT / "data/interim/spatial_distance_matrix.npy")
    np.testing.assert_allclose(sc.distance_matrix, ref_dmat, rtol=0.0, atol=1e-4)


def test_prod_configs_a_b_c_local_mask_and_raw_audit_on_frozen_test():
    # Default hk-b on val & test
    ds_b = HongKongSpatialTemporalDataset(split="test", benchmark_scenario="mcar_30")
    assert ds_b.config_id == "hk-b"
    assert len(ds_b) == 3889
    s_b = ds_b[0]
    assert tuple(s_b["x_observed"].shape) == (16, 24, 11)
    assert ds_b.distance_matrix.shape == (16, 16)

    # Target firewall check on real benchmark mask cells in group 0
    eval_mask = s_b["evaluation_mask"] == 1
    assert int(eval_mask.sum()) > 0
    assert torch.isnan(s_b["x_physical_observed"][eval_mask]).all()
    assert (s_b["x_observed"][eval_mask] == 0.0).all()
    assert (s_b["model_observation_mask"][eval_mask] == 0).all()

    # hk-a baseline (5 pollutants)
    ds_a = HongKongSpatialTemporalDataset(split="test", config_id="hk-a", benchmark_scenario="station_outage_1")
    assert tuple(ds_a[0]["x_observed"].shape) == (16, 24, 5)

    # hk-c corrected traffic: max speed after S02 fix must drop from 154.54 to <= 78.0 km/h
    ds_c = HongKongSpatialTemporalDataset(split="test", config_id="hk-c", normalize=False)
    spd_c = ds_c._x_physical[:, :, 11]
    cng_c = ds_c._x_physical[:, :, 12]
    assert float(np.nanmax(spd_c)) <= 78.0
    assert float(np.nanmax(cng_c)) <= 0.60

    # hk-c-local-mask-v1: remote stations [69, 70, 76, 78, 82] strictly NaN & mask=0
    ds_loc = HongKongSpatialTemporalDataset(split="test", config_id="hk-c-local-mask-v1", normalize=False)
    remote_indices = [ds_loc.station_ids.tolist().index(sid) for sid in (69, 70, 76, 78, 82)]
    urban_indices = [ds_loc.station_ids.tolist().index(sid) for sid in (66, 71, 72)]
    s_loc = ds_loc[100]
    assert torch.isnan(s_loc["target_physical"][remote_indices, :, 11:13]).all()
    assert (s_loc["natural_observation_mask"][remote_indices, :, 11:13] == 0).all()
    assert torch.isfinite(s_loc["target_physical"][urban_indices, :, 11:13]).all()

    # hk-v1.0-raw retains unmodified >100 km/h month-boundary anomaly for historical audit only
    ds_raw = HongKongSpatialTemporalDataset(split="test", config_id="hk-v1.0-raw", normalize=False)
    assert ds_raw.config.is_historical_unmodified is True
    assert float(np.nanmax(ds_raw._x_physical[:, :, 11])) > 120.0


def test_prod_val_split_and_all_12_benchmark_scenarios():
    ds_val = HongKongSpatialTemporalDataset(split="val")
    assert ds_val.config_id == "hk-b"
    assert len(ds_val) == 3913
    assert tuple(ds_val[0]["x_observed"].shape) == (16, 24, 11)

    # Reject benchmark scenario on val/train splits
    with pytest.raises(ValueError, match="split='test'"):
        HongKongSpatialTemporalDataset(split="val", benchmark_scenario="mcar_30")

    # Verify representative benchmark scenario loads per family & validate all 12 mask files align cleanly
    ds_ref = None
    for scenario in ("mcar_30", "station_outage_full", "block_50"):
        ds_ref = HongKongSpatialTemporalDataset(split="test", benchmark_scenario=scenario)
        assert ds_ref.config_id == "hk-b"
        assert len(ds_ref) == 3889
        assert int(ds_ref._m_eval.sum()) > 0
        assert int(ds_ref._m_eval[:, :, 5:].sum()) == 0
        assert bool(np.all(ds_ref._m_natural[ds_ref._m_eval == 1] == 1))

    from src.dataset.hk_dataset import resolve_benchmark_mask_path
    for scenario in sorted(BENCHMARK_SCENARIO_PATHS.keys()):
        mp = resolve_benchmark_mask_path(scenario)
        with np.load(mp) as npz:
            assert np.array_equal(npz["window_id"], ds_ref._row_window_ids)
            assert np.array_equal(npz["station_id"], ds_ref._row_station_ids)
            m_t = npz["M_target"]
            assert int(m_t[:, :, :5].sum()) > 0
            assert int(m_t[:, :, 5:].sum()) == 0
