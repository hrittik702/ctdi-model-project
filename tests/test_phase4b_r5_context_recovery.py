"""Phase 4B-R.5 comprehensive regression suite for scientific context & SLM encoder recovery."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
import torch
from torch.utils.data import DataLoader

from src.context import (
    CONTEXT_SCHEMA_VERSION,
    CONTEXT_TEMPLATE_VERSION,
    DEFAULT_CONTEXT_CONTRACT_PATH,
    EnvironmentalContextBuilder,
    HuggingFaceSLMContextEncoder,
    MockSLMContextEncoder,
    compute_circular_wind_stats,
    compute_context_cache_key,
    create_slm_encoder,
    describe_humidity,
    describe_missingness,
    describe_rainfall,
    describe_temperature,
    describe_traffic,
    describe_wind,
    extract_temporal_context,
    extract_window_features,
    serialize_context,
    validate_hk_context_contract,
)
from src.dataset import HongKongSpatialTemporalDataset, load_configuration_normalizer


PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Module Hygiene, Contract Validation & Safe Cache Keys (Steps B & L)
# ---------------------------------------------------------------------------


def test_context_modules_import_without_filesystem_side_effects(tmp_path: Path):
    modules = [
        "src.context",
        "src.context.contract",
        "src.context.context_features",
        "src.context.context_serializer",
        "src.context.context_builder",
        "src.context.builder",
        "src.context.slm_encoder",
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
    assert proc.returncode == 0, f"Subprocess import failed:\n{proc.stderr}"
    assert list(tmp_path.iterdir()) == []


def test_hk_context_contract_validates_and_cache_key_binds_mask():
    res = validate_hk_context_contract(DEFAULT_CONTEXT_CONTRACT_PATH, project_root=PROJECT_ROOT)
    assert res["valid"] is True
    assert res["default_dataset_configuration"] == "hk-b"
    assert res["pretrained_inference_status"] == "NOT_VERIFIED_NO_LOCAL_WEIGHTS"

    m1 = np.ones((24, 11), dtype=np.uint8)
    m2 = m1.copy()
    m2[5, 0] = 0
    k1 = compute_context_cache_key(
        window_start="2020-01-01 00:00:00",
        station_ids=[66],
        config_id="hk-b",
        applied_transformations=(),
        model_observation_mask=m1,
        encoder_backend="mock_sha256",
        output_dim=128,
    )
    k2 = compute_context_cache_key(
        window_start="2020-01-01 00:00:00",
        station_ids=[66],
        config_id="hk-b",
        applied_transformations=(),
        model_observation_mask=m2,
        encoder_backend="mock_sha256",
        output_dim=128,
    )
    assert k1 != k2, "Cache key must change when model_observation_mask changes!"


# ---------------------------------------------------------------------------
# 2. Circular Wind Statistics & Regime Classification (Step C)
# ---------------------------------------------------------------------------


def test_circular_wind_boundary_opposing_uniform_calm_missing_and_invalid():
    # Boundary [359, 1] -> 0 deg northerly continental outflow (NOT 180 deg southerly!)
    s_bound = compute_circular_wind_stats([359.0, 1.0], [4.0, 4.0])
    assert s_bound["mean_wind_dir_deg"] == pytest.approx(0.0, abs=1e-4)
    assert s_bound["resultant_length"] > 0.999
    assert s_bound["is_direction_ambiguous"] is False
    sp_d, wd_d, reg = describe_wind(
        s_bound["mean_wind_speed_ms"],
        s_bound["mean_wind_dir_deg"],
        resultant_length=s_bound["resultant_length"],
    )
    assert sp_d == "moderate breeze"
    assert wd_d == "northerly"
    assert "continental outflow" in reg

    # [350, 10] -> 0 deg northerly
    s_350_10 = compute_circular_wind_stats([350.0, 10.0], [5.0, 5.0])
    assert s_350_10["mean_wind_dir_deg"] == pytest.approx(0.0, abs=1e-4)
    assert s_350_10["resultant_length"] == pytest.approx(np.cos(np.deg2rad(10.0)), abs=1e-4)

    # Repeated identical directions
    s_rep = compute_circular_wind_stats([180.0] * 24, [3.0] * 24)
    assert s_rep["mean_wind_dir_deg"] == pytest.approx(180.0)
    assert s_rep["resultant_length"] == pytest.approx(1.0)
    _, wd_s, reg_s = describe_wind(3.0, s_rep["mean_wind_dir_deg"], resultant_length=s_rep["resultant_length"])
    assert wd_s == "southerly"
    assert "maritime inflow" in reg_s

    # Ordinary non-boundary directions [40, 50] -> 45 deg NE
    s_ord = compute_circular_wind_stats([40.0, 50.0], [4.5, 4.5])
    assert s_ord["mean_wind_dir_deg"] == pytest.approx(45.0, abs=1e-4)

    # Opposing [90, 270] -> R == 0, undefined mean_wind_dir_deg, variable multi-directional flow
    s_opp = compute_circular_wind_stats([90.0, 270.0], [4.0, 4.0])
    assert s_opp["resultant_length"] < 1e-6
    assert s_opp["mean_wind_dir_deg"] is None
    assert s_opp["is_direction_ambiguous"] is True
    _, wd_opp, reg_opp = describe_wind(4.0, s_opp["mean_wind_dir_deg"], resultant_length=s_opp["resultant_length"])
    assert wd_opp == "variable"
    assert "variable multi-directional flow" == reg_opp

    # Uniformly distributed [0, 90, 180, 270]
    s_uni = compute_circular_wind_stats([0.0, 90.0, 180.0, 270.0], [3.5] * 4)
    assert s_uni["resultant_length"] < 1e-6
    assert s_uni["mean_wind_dir_deg"] is None
    assert s_uni["is_direction_ambiguous"] is True

    # Weakly concentrated (0 < R < 0.25) -> variable shifting flow, never confident monsoon
    s_weak = compute_circular_wind_stats([0.0, 90.0, 180.0, 250.0], [4.0] * 4)
    assert 1e-4 < s_weak["resultant_length"] < 0.25
    assert s_weak["is_direction_ambiguous"] is True
    _, wd_wk, reg_wk = describe_wind(4.0, s_weak["mean_wind_dir_deg"], resultant_length=s_weak["resultant_length"])
    assert wd_wk == "variable"
    assert reg_wk == "variable shifting atmospheric flow"

    # Partial missing wind values
    s_part = compute_circular_wind_stats([359.0, np.nan, 1.0, np.nan], [3.0, np.nan, 5.0, np.nan])
    assert s_part["observed_direction_hours"] == 2
    assert s_part["mean_wind_dir_deg"] == pytest.approx(0.0, abs=1e-4)
    assert s_part["mean_wind_speed_ms"] == pytest.approx(4.0)

    # All-missing wind values -> 'unavailable' (NEVER 'calm'!)
    s_miss = compute_circular_wind_stats([np.nan] * 24, [np.nan] * 24)
    assert s_miss["available"] is False
    sp_m, wd_m, reg_m = describe_wind(
        s_miss["mean_wind_speed_ms"],
        s_miss["mean_wind_dir_deg"],
        resultant_length=s_miss["resultant_length"],
    )
    assert (sp_m, wd_m, reg_m) == ("unavailable", "unavailable", "unavailable")

    # Calm conditions (< 0.5 m/s and < 1.5 m/s)
    sp_c0, wd_c0, reg_c0 = describe_wind(0.3, 45.0, resultant_length=0.9)
    assert sp_c0 == "calm"
    assert wd_c0 == "calm / variable"
    assert "stagnant air mass" in reg_c0

    sp_c1, wd_c1, reg_c1 = describe_wind(1.1, 45.0, resultant_length=0.9)
    assert sp_c1 == "calm"
    assert wd_c1 == "northeasterly"
    assert "stagnant air mass" in reg_c1

    # Invalid bounds raise ValueError
    with pytest.raises(ValueError, match="Wind direction"):
        compute_circular_wind_stats([-10.0, 20.0])
    with pytest.raises(ValueError, match="Wind direction"):
        compute_circular_wind_stats([370.0])
    with pytest.raises(ValueError, match="Negative wind speed"):
        compute_circular_wind_stats([90.0], [-1.0])


# ---------------------------------------------------------------------------
# 3. Temporal & Seasonal Context (Step D)
# ---------------------------------------------------------------------------


def test_temporal_and_seasonal_extraction_boundaries_and_conflicts():
    # January with omitted month -> winter (fixes C02 month=0 -> autumn bug!)
    t_jan = extract_temporal_context({"start_timestamp": "2019-01-01 00:00:00"})
    assert t_jan["month"] == 1
    assert t_jan["season"] == "winter"
    assert t_jan["timezone"] == "Asia/Hong_Kong"
    assert t_jan["crosses_midnight"] is False

    # All 12 months map accurately
    expected_seasons = {
        1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring", 6: "summer",
        7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn", 12: "winter",
    }
    for m, exp_s in expected_seasons.items():
        ctx_m = extract_temporal_context({"start_timestamp": f"2020-{m:02d}-15 06:00:00"})
        assert ctx_m["month"] == m
        assert ctx_m["season"] == exp_s
        assert ctx_m["crosses_midnight"] is True

    # Season & month boundary crossing (Feb 28 -> Mar 1)
    t_sb = extract_temporal_context({"start_timestamp": "2019-02-28 12:00:00"})
    assert t_sb["season"] == "winter"
    assert t_sb["end_season"] == "spring"
    assert t_sb["crosses_month_boundary"] is True
    assert t_sb["crosses_season_boundary"] is True

    # Dec -> Jan year crossing
    t_yr = extract_temporal_context({"start_timestamp": "2019-12-31 20:00:00"})
    assert t_yr["year"] == 2019
    assert t_yr["season"] == "winter"
    assert t_yr["crosses_year_boundary"] is True
    assert t_yr["crosses_season_boundary"] is False

    # UTC-to-Asia/Hong_Kong conversion: 2018-12-31 16:00Z == 2019-01-01 00:00 HKT!
    t_utc = extract_temporal_context({"start_timestamp": "2018-12-31T16:00:00Z"})
    assert t_utc["start_timestamp"] == "2019-01-01 00:00:00"
    assert t_utc["year"] == 2019
    assert t_utc["month"] == 1
    assert t_utc["season"] == "winter"

    # Explicit month=0 or conflicting month/end_timestamp must raise ValueError
    with pytest.raises(ValueError, match="conflicts with timestamp"):
        extract_temporal_context({"start_timestamp": "2019-01-01 00:00:00", "month": 0})
    with pytest.raises(ValueError, match="conflicts with timestamp"):
        extract_temporal_context({"start_timestamp": "2019-01-01 00:00:00", "month": 7})
    with pytest.raises(ValueError, match="Conflicting end_timestamp"):
        extract_temporal_context({
            "start_timestamp": "2019-01-01 00:00:00",
            "end_timestamp": "2019-01-01 12:00:00",
        })
    with pytest.raises(ValueError, match="Missing required timestamp"):
        extract_temporal_context({})
    with pytest.raises(ValueError, match="Invalid timestamp"):
        extract_temporal_context({"start_timestamp": "not-a-timestamp"})


# ---------------------------------------------------------------------------
# 4. Physical-Unit Meteorology & Normalization Safety (Step E)
# ---------------------------------------------------------------------------


def _make_physical_hk_b_window() -> np.ndarray:
    x = np.zeros((24, 11), dtype=np.float32)
    x[:, 0:5] = 20.0          # pollutants ug/m3
    x[:, 5] = 1012.5          # pressure hPa
    x[:, 6] = 78.0            # RH %
    x[:, 7] = 23.0            # temp degC
    x[:, 8] = 0.0             # rainfall mm
    x[4:8, 8] = 3.5           # 4h rain burst -> 14.0 mm total, 3.5 mm/h max -> moderate rain
    x[:, 9] = 45.0            # NE wind deg
    x[:, 10] = 4.2            # wind_speed m/s
    return x


def test_physical_units_zscore_guard_log1p_roundtrip_and_missing_met():
    builder = EnvironmentalContextBuilder(config_id="hk-b")
    meta = {"station_id": 66, "start_timestamp": "2020-01-15 00:00:00"}
    x_phys = _make_physical_hk_b_window()
    m_obs = np.ones((24, 11), dtype=np.uint8)
    m_obs[0:3, 0] = 0  # 3h missing PM2.5

    # Unflagged Z-score zeros (pressure=0.0 hPa) MUST raise ValueError rather than 'intensely cold'
    z_zeros = np.zeros((24, 11), dtype=np.float32)
    with pytest.raises(ValueError, match="Out-of-bounds physical values"):
        builder.build_context(z_zeros, m_obs, meta)

    # Explicit normalized ('z_score' and 'log1p') must invert accurately to match physical context
    norm_b = load_configuration_normalizer("hk-b")
    x_masked_phys = np.where(m_obs == 1, x_phys, np.nan)
    x_z = norm_b.transform(x_masked_phys, mode="z_score", fill_nan_with=0.0)
    x_log = norm_b.transform(x_masked_phys, mode="log1p", fill_nan_with=0.0)

    p_phys = builder.build_prompt(x_phys, m_obs, meta)
    p_from_z = builder.build_prompt(
        x_z, m_obs, meta, representation="normalized", normalization_mode="z_score", normalizer=norm_b
    )
    p_from_log = builder.build_prompt(
        x_log, m_obs, meta, representation="normalized", normalization_mode="log1p", normalizer=norm_b
    )
    assert p_from_z == p_phys
    assert p_from_log == p_phys
    assert "Preceding-hour accumulated rainfall: moderate rain" in p_phys
    assert "4.2 m/s" in p_phys

    # Legitimate physical zeros & sub-zero ambient temperature succeed
    x_cold_zero = x_phys.copy()
    x_cold_zero[:, 7] = -1.5   # valid frost temperature on high terrain
    x_cold_zero[:, 8] = 0.0    # 0.0 mm rain
    x_cold_zero[:, 10] = 0.0   # 0.0 m/s standstill wind
    ctx_cz = builder.build_context(x_cold_zero, m_obs, meta)
    assert ctx_cz["meteorological"]["temp_descriptor"] == "intensely cold"
    assert ctx_cz["meteorological"]["rain_descriptor"] == "no rain"
    assert ctx_cz["meteorological"]["wind_speed_descriptor"] == "calm"

    # Completely missing meteorology emits 'unavailable' (NEVER 'no rain' or 'calm')
    m_no_met = m_obs.copy()
    m_no_met[:, 5:11] = 0
    ctx_no_met = builder.build_context(x_phys, m_no_met, meta)
    assert ctx_no_met["meteorological"]["available"] is False
    assert ctx_no_met["meteorological"]["rain_descriptor"] == "unavailable"
    assert ctx_no_met["meteorological"]["wind_speed_descriptor"] == "unavailable"

    # Wrong unit metadata (e.g. claiming wind_speed is km/h) must fail explicitly
    bad_units = {ch: u for ch, u in zip(builder.config.feature_names, builder.config.physical_units)}
    bad_units["wind_speed"] = "km/h"
    with pytest.raises(ValueError, match="Invalid physical unit metadata"):
        builder.build_context(x_phys, m_obs, meta, physical_units=bad_units)


# ---------------------------------------------------------------------------
# 5. Missingness-Pattern Analysis (Step F)
# ---------------------------------------------------------------------------


def test_missingness_patterns_non_exclusive_mixed_channel_and_station_outages():
    names_11 = list(EnvironmentalContextBuilder(config_id="hk-b").config.feature_names)

    # 1. Complete observation
    m_full = np.ones((24, 11), dtype=np.uint8)
    r_full = describe_missingness(m_full, feature_names=names_11)
    assert r_full["missing_cells"] == 0
    assert r_full["pattern"] == "complete observation"

    # 2. Isolated points only
    m_iso = m_full.copy()
    m_iso[[2, 10, 19], 0] = 0
    r_iso = describe_missingness(m_iso, feature_names=names_11)
    assert r_iso["has_isolated_points"] is True
    assert r_iso["has_contiguous_blocks"] is False
    assert r_iso["is_mixed_pattern"] is False
    assert r_iso["isolated_missing_count"] == 3

    # 3. Multiple continuous blocks (3h + 5h)
    m_blk = m_full.copy()
    m_blk[1:4, 1] = 0
    m_blk[12:17, 1] = 0
    r_blk = describe_missingness(m_blk, feature_names=names_11)
    assert r_blk["has_contiguous_blocks"] is True
    assert r_blk["has_isolated_points"] is False
    assert r_blk["contiguous_block_count"] == 2
    assert r_blk["longest_contiguous_gap_hours"] == 5

    # 4. Mixed block (6h) + isolated points (2 single hours) on the SAME channel (fixes C04!)
    m_mix = m_full.copy()
    m_mix[4:10, 0] = 0   # 6h continuous block
    m_mix[15, 0] = 0     # isolated point 1
    m_mix[21, 0] = 0     # isolated point 2
    r_mix = describe_missingness(m_mix, feature_names=names_11)
    assert r_mix["is_mixed_pattern"] is True
    assert r_mix["has_contiguous_blocks"] is True
    assert r_mix["has_isolated_points"] is True
    assert r_mix["longest_contiguous_gap_hours"] == 6
    assert r_mix["isolated_missing_count"] == 2
    assert "continuous missing block" in r_mix["pattern"]
    assert "isolated missing points" in r_mix["pattern"]

    # 5. Complete pollutant channel unobserved
    m_ch = m_full.copy()
    m_ch[:, 2] = 0  # NO2 completely unobserved
    r_ch = describe_missingness(m_ch, feature_names=names_11)
    assert r_ch["completely_missing_channels"] == ["no2"]

    # 6. Completely unobserved target window + auxiliary missingness separated
    m_zero = m_full.copy()
    m_zero[:, :5] = 0
    m_zero[:, 8] = 0  # rainfall unobserved
    r_zero = describe_missingness(m_zero, feature_names=names_11)
    assert r_zero["is_complete_window_unobserved"] is True
    assert r_zero["missing_cells"] == 120
    assert r_zero["total_cells"] == 120
    assert r_zero["auxiliary_availability"]["rainfall"]["available"] is False


# ---------------------------------------------------------------------------
# 6. Configuration Safety & Synchronized Spatial Integration (Steps G & H)
# ---------------------------------------------------------------------------


def test_configuration_isolation_and_harbour_proxy_semantics():
    # Config A (5 ch) cannot read met or traffic even from a 13-key dict
    row_13 = {ch: [25.0] * 24 for ch in [
        "pm25", "pm10", "no2", "so2", "o3",
        "pressure", "relative_humidity", "temperature", "rainfall", "wind_direction", "wind_speed",
        "traffic_speed", "traffic_congestion",
    ]}
    row_13["pressure"] = [1015.0] * 24
    mask_13 = {ch: [1] * 24 for ch in row_13}
    meta = {"station_id": 66, "start_timestamp": "2020-05-01 00:00:00"}

    b_a = EnvironmentalContextBuilder(config_id="hk-a")
    ctx_a = b_a.build_context(row_13, mask_13, meta)
    assert ctx_a["meteorological"]["available"] is False
    assert ctx_a["meteorological"]["status"] == "excluded_by_configuration_hk-a"
    assert ctx_a["traffic"]["available"] is False
    p_a = serialize_context(ctx_a)
    assert "Meteorology: Excluded in configuration hk-a." in p_a
    assert "Traffic Proxy: Excluded in configuration hk-a." in p_a

    # Passing unsliced (24, 13) positional array to hk-a or default hk-b must raise ValueError
    with pytest.raises(ValueError, match="configuration 'hk-a'"):
        b_a.build_context(np.ones((24, 13), dtype=np.float32), np.ones((24, 13), dtype=np.uint8), meta)

    b_def = EnvironmentalContextBuilder()
    assert b_def.config_id == "hk-b"
    with pytest.raises(ValueError, match="configuration 'hk-b'"):
        b_def.build_context(np.ones((24, 13), dtype=np.float32), np.ones((24, 13), dtype=np.uint8), meta)

    # Production hk-c vs hk-c-local-mask-v1 on test sample 0
    ds_c = HongKongSpatialTemporalDataset(split="test", config_id="hk-c", benchmark_scenario="mcar_10")
    b_c = EnvironmentalContextBuilder(config_id="hk-c")
    st_66_c = b_c.build_station_context_from_sample(ds_c[0], station_id=66)
    p_66_c = serialize_context(st_66_c)
    assert st_66_c["traffic"]["is_harbour_tunnel_proxy"] is True
    assert "6-link harbour-tunnel IDW proxy, non-local" in p_66_c

    ds_loc = HongKongSpatialTemporalDataset(split="test", config_id="hk-c-local-mask-v1", benchmark_scenario="mcar_10")
    b_loc = EnvironmentalContextBuilder(config_id="hk-c-local-mask-v1")
    st_76_loc = b_loc.build_station_context_from_sample(ds_loc[0], station_id=76)  # Tap Mun (>10 km)
    st_66_loc = b_loc.build_station_context_from_sample(ds_loc[0], station_id=66)  # Sham Shui Po (<=10 km)
    assert st_76_loc["traffic"]["available"] is False
    assert st_76_loc["traffic"]["status"] == "unavailable_outside_10km_harbour_proxy_radius"
    assert ">10 km outside 6-link harbour-tunnel proxy radius" in serialize_context(st_76_loc)
    assert st_66_loc["traffic"]["available"] is True


def test_synchronized_shuffled_stations_and_invalid_spatial_guards():
    ds_b = HongKongSpatialTemporalDataset(split="test", benchmark_scenario="station_outage_1")
    builder = EnvironmentalContextBuilder()
    sample = ds_b[0]

    sync_canon = builder.build_synchronized_context(sample)
    canon_by_id = {st["spatial"]["station_id"]: st for st in sync_canon["stations"]}

    # Deliberately reverse station axis and station_ids together
    perm = list(reversed(range(16)))
    shuffled_sample = {
        "x_physical_observed": sample["x_physical_observed"][perm],
        "model_observation_mask": sample["model_observation_mask"][perm],
        "station_ids": sample["station_ids"][perm],
        "window_start": sample["window_start"],
        "window_end": sample["window_end"],
    }
    sync_shuf = builder.build_synchronized_context(shuffled_sample)
    assert sync_shuf["station_ids"] == list(reversed(sync_canon["station_ids"]))
    for st in sync_shuf["stations"]:
        sid = st["spatial"]["station_id"]
        assert st == canon_by_id[sid], f"Station {sid} context drifted after station row permutation!"

    # Incomplete or unknown station_ids must fail loudly
    bad_incomplete = {
        "x_physical_observed": sample["x_physical_observed"][:15],
        "model_observation_mask": sample["model_observation_mask"][:15],
        "station_ids": sample["station_ids"][:15],
        "window_start": sample["window_start"],
    }
    with pytest.raises(ValueError, match="Incomplete synchronized sample"):
        builder.build_synchronized_context(bad_incomplete)

    bad_ids = dict(sample)
    sids_bad = sample["station_ids"].clone()
    sids_bad[0] = 999
    bad_ids["station_ids"] = sids_bad
    with pytest.raises(ValueError, match="Unknown station_ids"):
        builder.build_synchronized_context(bad_ids)


# ---------------------------------------------------------------------------
# 7. Counterfactual Semantic Leakage Prevention (Step J)
# ---------------------------------------------------------------------------


def test_counterfactual_hidden_target_and_excluded_feature_invariance():
    ds = HongKongSpatialTemporalDataset(split="test", config_id="hk-b", benchmark_scenario="mcar_50")
    builder_aq_on = EnvironmentalContextBuilder(config_id="hk-b", include_observed_aq=True)
    enc = MockSLMContextEncoder()

    s1 = ds[10]
    s2 = {k: (v.clone() if isinstance(v, torch.Tensor) else v) for k, v in s1.items()}

    # Mutate (a) target_physical at hidden cells, (b) hidden positions inside x_physical_observed,
    # (c) naturally missing cells, and (d) evaluation-only metadata
    eval_pos = s2["evaluation_mask"] == 1
    nat_miss_pos = s2["natural_observation_mask"] == 0
    assert int(eval_pos.sum()) > 0

    s2["target_physical"] = s2["target_physical"].clone()
    s2["target_physical"][eval_pos] = 777.7
    s2["x_physical_observed"] = s2["x_physical_observed"].clone()
    s2["x_physical_observed"][eval_pos] = 888.8
    s2["x_physical_observed"][nat_miss_pos] = 555.5
    s2["benchmark_scenario"] = "adversarial_secret_label"

    inv_res = builder_aq_on.verify_counterfactual_invariance(s1, s2, encoder=enc, include_observed_aq=True)
    assert inv_res["invariant"] is True
    assert inv_res["max_embedding_abs_diff"] == 0.0

    # Positive sensitivity control: changing a LEGITIMATELY OBSERVED meteorological value MUST change output
    s3 = {k: (v.clone() if isinstance(v, torch.Tensor) else v) for k, v in s1.items()}
    s3["x_physical_observed"] = s3["x_physical_observed"].clone()
    s3["x_physical_observed"][:, :, 7] = 5.0  # change observed temperature to 5.0 degC ('intensely cold')
    b1 = builder_aq_on.encode_dataset_sample(s1, encoder=enc)
    b3 = builder_aq_on.encode_dataset_sample(s3, encoder=enc)
    assert b1.prompts != b3.prompts
    assert not torch.allclose(b1.embeddings, b3.embeddings)


# ---------------------------------------------------------------------------
# 8. Serialization & SLM Encoder Infrastructure (Steps I & K)
# ---------------------------------------------------------------------------


def test_slm_encoder_mock_determinism_shapes_and_huggingface_offline_safety(tmp_path: Path):
    # Cross-instance deterministic mock encoder
    enc_1 = MockSLMContextEncoder(d_slm=896, d_diff=128, pooling_strategy="mean")
    enc_2 = MockSLMContextEncoder(d_slm=896, d_diff=128, pooling_strategy="mean")
    prompts = ["Station A context.", "Station B context."]
    out_1 = enc_1.encode_with_provenance(prompts)
    out_2 = enc_2.encode_with_provenance(prompts)
    assert torch.equal(out_1.embeddings, out_2.embeddings)
    assert out_1.provenance["is_mock"] is True
    assert out_1.provenance["pretrained_inference_verified"] is False
    assert out_1.embeddings.shape == (2, 128)
    assert out_1.raw_pooled_embeddings.shape == (2, 896)

    # Unprojected native d_slm mode
    enc_native = MockSLMContextEncoder(d_slm=896, use_projection=False)
    assert enc_native(prompts).shape == (2, 896)

    # Left-padded vs right-padded last_token pooling check
    t_emb = torch.tensor([
        [[1.0, 2.0], [3.0, 4.0], [9.0, 9.0]],  # right-padded: valid 0, 1 -> last valid is [3, 4]
        [[9.0, 9.0], [5.0, 6.0], [7.0, 8.0]],  # left-padded:  valid 1, 2 -> last valid is [7, 8]
    ])
    a_mask = torch.tensor([[1, 1, 0], [0, 1, 1]])
    enc_last = MockSLMContextEncoder(d_slm=2, use_projection=False, use_layer_norm=False, pooling_strategy="last_token")
    pooled_last = enc_last.pool_tokens(t_emb, a_mask)
    assert torch.equal(pooled_last, torch.tensor([[3.0, 4.0], [7.0, 8.0]]))

    # Reject raw dict passed directly into encoder
    with pytest.raises(TypeError, match="sequence of serialized prompt strings"):
        enc_1({"x_observed": [1, 2, 3]})  # type: ignore[arg-type]

    # Batched [B, 16, D] synchronized encoding
    ds_b = HongKongSpatialTemporalDataset(split="test", benchmark_scenario="mcar_30")
    batch = next(iter(DataLoader(ds_b, batch_size=2, shuffle=False)))
    builder = EnvironmentalContextBuilder()
    bundle = builder.encode_dataset_sample(batch, encoder=enc_1)
    assert tuple(bundle.embeddings.shape) == (2, 16, 128)
    assert tuple(bundle.raw_pooled_embeddings.shape) == (2, 16, 896)

    # HuggingFace encoder: explicit non-mock, offline-only, no silent fallback, no trust_remote_code
    with pytest.raises(ValueError, match="trust_remote_code=True is prohibited"):
        HuggingFaceSLMContextEncoder("Qwen/Qwen2.5-0.5B", trust_remote_code=True)

    hf_enc = create_slm_encoder("huggingface", model_name_or_path=str(tmp_path / "missing_local_slm"))
    assert isinstance(hf_enc, HuggingFaceSLMContextEncoder)
    assert hf_enc.is_mock is False
    assert hf_enc.local_files_only is True
    assert hf_enc.pretrained_inference_verified is False

    with pytest.raises(RuntimeError, match="not loaded"):
        hf_enc(prompts)

    with pytest.raises(FileNotFoundError, match="Silent fallback to MockSLMContextEncoder is disabled"):
        hf_enc.load_model()

    hf_hub = HuggingFaceSLMContextEncoder("Qwen/Qwen2.5-0.5B")
    with pytest.raises(FileNotFoundError, match="silent fallback to mock encoding is prohibited"):
        hf_hub.load_model()


def test_serialization_determinism_formats_units_and_neutral_language():
    builder = EnvironmentalContextBuilder(config_id="hk-b")
    x_phys = _make_physical_hk_b_window()
    m_mix = np.ones((24, 11), dtype=np.uint8)
    m_mix[3:9, 0] = 0
    m_mix[18, 0] = 0
    meta = {"station_id": 66, "start_timestamp": "2020-01-15 00:00:00"}

    ctx = builder.build_context(x_phys, m_mix, meta)
    nar_1 = serialize_context(ctx, format_type="narrative")
    nar_2 = serialize_context(ctx, format_type="narrative")
    kv_1 = serialize_context(ctx, format_type="key_value")
    js_1 = serialize_context(ctx, format_type="json")

    assert nar_1 == nar_2
    assert f"schema={CONTEXT_SCHEMA_VERSION}" in nar_1
    assert f"template={CONTEXT_TEMPLATE_VERSION}" in nar_1
    assert "config=hk-b" in nar_1
    assert "m/s" in nar_1
    assert "°C" in nar_1
    assert "hPa" in nar_1
    assert "CONFIG: hk-b" in kv_1
    assert '"config_id": "hk-b"' in js_1

    # Prohibited causal inventions and benchmark labels
    lowered = nar_1.lower()
    for forbidden in ("sensor failure", "power outage", "maintenance", "mcar", "station_outage"):
        assert forbidden not in lowered


def test_safe_adapter_from_to_model_inputs_normalized_batch():
    from src.dataset import to_model_inputs

    ds = HongKongSpatialTemporalDataset(split="test", config_id="hk-b", benchmark_scenario="mcar_30", normalize=True)
    batch = next(iter(DataLoader(ds, batch_size=2, shuffle=False)))
    # Strip x_physical_observed and target_physical via to_model_inputs -> adapter must invert normalized x_observed safely!
    model_only = to_model_inputs(batch)
    assert "x_physical_observed" not in model_only and "target_physical" not in model_only

    builder = EnvironmentalContextBuilder(config_id="hk-b", include_observed_aq=True)
    enc = MockSLMContextEncoder()
    b_from_phys = builder.encode_dataset_sample(batch, encoder=enc)
    b_from_norm = builder.encode_dataset_sample(
        model_only,
        encoder=enc,
        representation="normalized",
        normalization_mode="z_score",
    )
    assert b_from_phys.prompts == b_from_norm.prompts
    assert torch.equal(b_from_phys.embeddings, b_from_norm.embeddings)


def test_counterfactual_excluded_features_and_unavailable_remote_traffic():
    enc = MockSLMContextEncoder()

    # 1. Changing excluded meteorology & traffic in a 13-col dict under hk-a has zero effect
    row_base = {ch: [20.0] * 24 for ch in [
        "pm25", "pm10", "no2", "so2", "o3",
        "pressure", "relative_humidity", "temperature", "rainfall", "wind_direction", "wind_speed",
        "traffic_speed", "traffic_congestion",
    ]}
    row_base["pressure"] = [1012.0] * 24
    row_alt = {k: list(v) for k, v in row_base.items()}
    row_alt["temperature"] = [38.0] * 24
    row_alt["wind_speed"] = [16.0] * 24
    row_alt["traffic_speed"] = [12.0] * 24
    mask_dict = {ch: [1] * 24 for ch in row_base}
    meta = {"station_id": 66, "start_timestamp": "2020-06-01 00:00:00"}

    b_a = EnvironmentalContextBuilder(config_id="hk-a", include_observed_aq=True)
    p1 = b_a.build_prompt(row_base, mask_dict, meta)
    p2 = b_a.build_prompt(row_alt, mask_dict, meta)
    assert p1 == p2
    assert torch.equal(enc([p1]), enc([p2]))

    # 2. Mutating unavailable remote Tap Mun (#76) traffic cells under hk-c-local-mask-v1 has zero effect
    ds_loc = HongKongSpatialTemporalDataset(split="test", config_id="hk-c-local-mask-v1", benchmark_scenario="mcar_10")
    s1 = ds_loc[0]
    s2 = {k: (v.clone() if isinstance(v, torch.Tensor) else v) for k, v in s1.items()}
    idx_76 = s2["station_ids"].tolist().index(76)
    s2["x_physical_observed"] = s2["x_physical_observed"].clone()
    s2["x_physical_observed"][idx_76, :, 11] = 99.0
    s2["x_physical_observed"][idx_76, :, 12] = 0.95

    b_loc = EnvironmentalContextBuilder(config_id="hk-c-local-mask-v1", include_observed_aq=True)
    inv = b_loc.verify_counterfactual_invariance(s1, s2, encoder=enc, include_observed_aq=True)
    assert inv["invariant"] is True
