"""Phase 4B-R.6 regression tests: architecture, mask, loss, context, backend API, and frontend reconciliation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import importlib
import json
import math
from pathlib import Path
import re
import threading
from types import SimpleNamespace

from fastapi.testclient import TestClient
import numpy as np
import pytest
import torch
from torch.utils.data import DataLoader

import api as api_module
from api import SafeJSONResponse, _AuthoritativeHKStore, app, sanitize_for_json
from src.architecture.contract import (
    ARCHITECTURE_CONTRACT_NAME,
    CANONICAL_TARGET_POLLUTANTS,
    EmbeddingDimensionSpec,
    compute_canonical_masks,
    compute_masked_denoising_loss_spec,
    compute_physical_nonnegativity_loss_spec,
    convert_legacy_eval_mask,
    inverse_zscore_pollutants_torch,
    load_hk_architecture_contract,
    prepare_safe_observed_input_torch,
    validate_canonical_tensor_batch,
    validate_conditioning_granularity,
    validate_hk_architecture_contract,
    validate_mask_contract,
)
from src.context.context_builder import EnvironmentalContextBuilder
from src.context.context_features import describe_wind
from src.context.contract import validate_hk_context_contract
from src.context.slm_encoder import HuggingFaceSLMContextEncoder, MockSLMContextEncoder
from src.dataset.contract import validate_hong_kong_dataset_contract
from src.dataset.hk_dataset import HongKongSpatialTemporalDataset
from src.dataset.spatial import DEFAULT_SPATIAL_CONTRACT_PATH, HongKongSpatialContract

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="module")
def norm_stats() -> dict[str, list[float]]:
    raw = json.loads((PROJECT_ROOT / "configs" / "hk_normalization_stats_v1.json").read_text(encoding="utf-8"))
    channels = raw["configurations"]["hk-b"]["channels"]
    return {
        "mean": [float(channels[ch]["mean"]) for ch in CANONICAL_TARGET_POLLUTANTS],
        "std": [float(channels[ch]["std"]) for ch in CANONICAL_TARGET_POLLUTANTS],
    }


@pytest.fixture(scope="module")
def hk_b_test_ds() -> HongKongSpatialTemporalDataset:
    return HongKongSpatialTemporalDataset(split="test", config_id="hk-b", benchmark_scenario="mcar_30")


# ==============================================================================
# 1. Architecture & Tensor Contracts
# ==============================================================================


def test_architecture_contract_json_and_upstream_contracts_valid() -> None:
    assert validate_hong_kong_dataset_contract()["valid"] is True
    assert validate_hk_context_contract()["valid"] is True

    report = validate_hk_architecture_contract()
    assert report["valid"] is True, report
    contract = load_hk_architecture_contract()
    assert contract["contract_name"] == ARCHITECTURE_CONTRACT_NAME
    assert contract["embedding_and_conditioning_dimensions"]["provisional_defaults"]["d_context"] == 128
    assert 512 in contract["embedding_and_conditioning_dimensions"]["experimental_d_context_alternatives"]
    assert contract["spatial_conditioning_contract"]["primary_provisional_granularity"] == "station_level"
    assert len(contract["experimental_matrix"]["comparison_families"]) == 10


def test_new_architecture_modules_import_cleanly() -> None:
    for mod in ("src.architecture", "src.architecture.contract", "src.context.contract", "src.dataset.contract"):
        assert importlib.import_module(mod) is not None


def test_embedding_dimension_spec_valid_and_invalid() -> None:
    default_spec = EmbeddingDimensionSpec(d_slm=896, d_context=128, d_model=128, n_heads=4)
    assert default_spec.d_head == 32
    assert default_spec.d_num_context == 128
    assert default_spec.d_cond == 128
    assert default_spec.effective_semantic_dim == 128

    high_cap = EmbeddingDimensionSpec(d_slm=896, d_context=512, d_model=256, n_heads=8, d_num_context=128, d_cond=256)
    assert high_cap.d_head == 32
    assert high_cap.effective_semantic_dim == 512

    native_passthrough = EmbeddingDimensionSpec(
        d_slm=896, d_context=128, d_model=128, n_heads=4, use_semantic_projection=False
    )
    assert native_passthrough.effective_semantic_dim == 896

    with pytest.raises(ValueError, match="positive integer"):
        EmbeddingDimensionSpec(d_slm=896, d_context=0)

    with pytest.raises(ValueError, match="divisible"):
        EmbeddingDimensionSpec(d_slm=896, d_context=128, d_model=130, n_heads=4)


def test_conditioning_granularity_station_regional_and_hierarchical() -> None:
    b_size, d_ctx = 3, 128
    station_ctx = torch.randn(b_size, 16, d_ctx)
    regional_ctx = torch.randn(b_size, d_ctx)

    s_info = validate_conditioning_granularity(
        station_ctx, granularity="station_level", batch_size=b_size, expected_dim=d_ctx
    )
    assert s_info["num_stations"] == 16
    assert "T=24" in s_info["temporal_broadcast_rule"]

    r_info = validate_conditioning_granularity(
        regional_ctx, granularity="regional", batch_size=b_size, expected_dim=d_ctx
    )
    assert r_info["num_stations"] is None
    assert r_info["embedding_dim"] == d_ctx

    h_info = validate_conditioning_granularity(
        station_ctx,
        granularity="hierarchical_station_plus_regional",
        batch_size=b_size,
        expected_dim=d_ctx,
        z_regional=regional_ctx,
    )
    assert h_info["valid"] is True

    # Regional 2D tensor must NOT be accepted when station_level [B, 16, D] is claimed
    with pytest.raises(ValueError, match="3D shape"):
        validate_conditioning_granularity(regional_ctx, granularity="station_level", batch_size=b_size)

    # Hierarchical requires explicit z_regional tensor
    with pytest.raises(ValueError, match="requires explicit z_regional"):
        validate_conditioning_granularity(station_ctx, granularity="hierarchical_station_plus_regional")


@pytest.mark.parametrize("cfg_id,expected_c", [("hk-a", 5), ("hk-b", 11), ("hk-c", 13)])
def test_canonical_tensor_validator_on_live_dataset_batches(cfg_id: str, expected_c: int) -> None:
    ds = HongKongSpatialTemporalDataset(split="test", config_id=cfg_id, benchmark_scenario="mcar_30")
    batch = next(iter(DataLoader(ds, batch_size=2, shuffle=False)))

    encoder = MockSLMContextEncoder(d_slm=896, d_context=128, use_projection=True, projection_seed=42)
    station_emb = encoder.encode_synchronized([["station prompt"] * 16, ["station prompt"] * 16]).embeddings
    regional_emb = encoder.encode_with_provenance(["regional prompt", "regional prompt"]).embeddings
    pred_5ch = torch.zeros(2, 16, 24, 5, dtype=torch.float32)

    result = validate_canonical_tensor_batch(
        batch,
        config_id=cfg_id,
        z_context=station_emb,
        conditioning_granularity="station_level",
        expected_d_context=128,
        diffusion_state_or_pred=pred_5ch,
    )
    assert result["valid"] is True
    assert result["numerical_shape"] == [2, 16, 24, expected_c]
    assert result["target_pollutants"] == list(CANONICAL_TARGET_POLLUTANTS)

    # Also validate regional conditioning on the same batch
    reg_res = validate_canonical_tensor_batch(
        batch,
        config_id=cfg_id,
        z_context=regional_emb,
        conditioning_granularity="regional",
        expected_d_context=128,
    )
    assert reg_res["valid"] is True

    # Reject accidental C-channel diffusion target state when C != 5
    if expected_c != 5:
        with pytest.raises(ValueError, match="5-pollutant"):
            validate_canonical_tensor_batch(
                batch, config_id=cfg_id, diffusion_state_or_pred=torch.zeros(2, 16, 24, expected_c)
            )

    # Reject non-zero-diagonal spatial distance matrix
    bad_batch = dict(batch)
    bad_dist = batch["distance_matrix"].clone()
    bad_dist[0, 0, 0] = 1.5
    bad_batch["distance_matrix"] = bad_dist
    with pytest.raises(ValueError, match="zero diagonal"):
        validate_canonical_tensor_batch(bad_batch, config_id=cfg_id)


# ==============================================================================
# 2. Mask Notation & Ground-Truth Eligibility Contracts
# ==============================================================================


def test_mask_algebra_natural_missingness_vs_artificial_hiding_and_aux_exclusion() -> None:
    # Shape [B=1, S=16, T=24, C=11]
    m_nat = np.ones((1, 16, 24, 11), dtype=bool)
    m_nat[0, 0, 0:4, 0] = False  # Natural sensor dropout on PM2.5 hours 0..3

    m_hide = np.zeros((1, 16, 24, 11), dtype=bool)
    m_hide[0, 0, 2:8, 0] = True  # Overlap natural missing (2..3) + observed (4..7)
    m_hide[0, 0, 0:6, 6] = True  # Attempted hiding on auxiliary meteorology channel 6

    bundle = compute_canonical_masks(m_nat, m_hide)
    summary = validate_mask_contract(
        m_natural=bundle.m_natural,
        m_observed=bundle.m_observed,
        m_target=bundle.m_target,
    )
    assert summary["valid"] is True

    # Natural missing hours 0..3 must NEVER become supervised targets even if m_hide=True on 2..3
    assert not np.any(bundle.m_target[0, 0, 0:4, 0])
    # Hours 4..7 were naturally present AND hidden -> eligible supervised targets
    assert np.all(bundle.m_target[0, 0, 4:8, 0] == 1)
    assert summary["supervised_target_cells"] == 4

    # Deployment inference needed covers BOTH natural missing (0..3) AND artificially hidden (4..7) = 8 slots
    assert np.all(bundle.m_inference_needed[0, 0, 0:8, 0] == 1)
    assert summary["deployment_inference_cells"] == 8

    # m_target and m_inference_needed have trailing dim 5 (auxiliary channels strictly excluded)
    assert bundle.m_target.shape == (1, 16, 24, 5)
    assert bundle.m_inference_needed.shape == (1, 16, 24, 5)
    assert not np.any(bundle.target_channel_selector[5:])


def test_legacy_eval_mask_conversion_preserves_natural_missing_exclusion() -> None:
    # Stored benchmark masks use 1 = keep visible, 0 = hidden evaluation slot
    m_nat = np.array([[[[1, 0, 1, 1, 1]]]], dtype=np.uint8)  # channel 1 naturally missing
    m_eval = np.array([[[[0, 0, 1, 1, 1]]]], dtype=np.uint8)  # channels 0 and 1 marked 0 in eval mask

    bundle = convert_legacy_eval_mask(m_eval, m_natural=m_nat)
    # Channel 0 is naturally present and hidden -> supervised target
    assert int(bundle.m_target[0, 0, 0, 0]) == 1
    # Channel 1 is naturally missing -> excluded from M_target despite (1 - m_eval) == 1!
    assert int(bundle.m_target[0, 0, 0, 1]) == 0
    # Both channels 0 and 1 are unobserved for model input and require deployment inference
    assert int(bundle.m_observed[0, 0, 0, 0]) == 0
    assert int(bundle.m_observed[0, 0, 0, 1]) == 0
    assert int(bundle.m_inference_needed[0, 0, 0, 0]) == 1
    assert int(bundle.m_inference_needed[0, 0, 0, 1]) == 1


def test_empty_target_mask_and_cross_configuration_mask_consistency() -> None:
    m_nat = np.ones((1, 16, 24, 11), dtype=bool)
    bundle_empty = compute_canonical_masks(m_nat, m_hide=None)
    summary = validate_mask_contract(
        m_natural=bundle_empty.m_natural,
        m_observed=bundle_empty.m_observed,
        m_target=bundle_empty.m_target,
    )
    assert summary["supervised_target_cells"] == 0
    assert summary["target_is_empty"] is True

    # Cross-configuration consistency: pollutant target masks for group 0 under mcar_30 must match across hk-a/hk-b/hk-c
    s_a = HongKongSpatialTemporalDataset(split="test", config_id="hk-a", benchmark_scenario="mcar_30")[0]
    s_b = HongKongSpatialTemporalDataset(split="test", config_id="hk-b", benchmark_scenario="mcar_30")[0]
    s_c = HongKongSpatialTemporalDataset(split="test", config_id="hk-c", benchmark_scenario="mcar_30")[0]

    assert torch.equal(s_a["target_pollutants_mask"], s_b["target_pollutants_mask"])
    assert torch.equal(s_b["target_pollutants_mask"], s_c["target_pollutants_mask"])
    assert torch.equal(s_a["model_observation_mask"][..., :5], s_b["model_observation_mask"][..., :5])
    assert torch.equal(s_b["model_observation_mask"][..., :5], s_c["model_observation_mask"][..., :5])


# ==============================================================================
# 3. Mathematical Loss & Differentiability Specifications
# ==============================================================================


def test_physical_nonnegativity_loss_zero_for_negative_zscore_positive_physical(
    norm_stats: dict[str, list[float]],
) -> None:
    # -0.5 Z-score corresponds to mean - 0.5*sigma > 0 ug/m3 for Hong Kong pollutants
    z_pred = torch.full((1, 16, 24, 5), -0.5, dtype=torch.float32, requires_grad=True)
    x_phys = inverse_zscore_pollutants_torch(z_pred, norm_stats["mean"], norm_stats["std"])
    assert bool((x_phys > 0.0).all())

    m_tgt = torch.ones((1, 16, 24, 5), dtype=torch.bool)
    loss = compute_physical_nonnegativity_loss_spec(
        z_pred, norm_stats["mean"], norm_stats["std"], eligibility_mask=m_tgt
    )
    assert loss.requires_grad is True
    assert float(loss.item()) == 0.0
    loss.backward()
    assert z_pred.grad is not None
    assert torch.all(torch.isfinite(z_pred.grad))
    assert float(z_pred.grad.abs().max().item()) == 0.0


def test_physical_nonnegativity_loss_positive_and_differentiable_for_negative_physical(
    norm_stats: dict[str, list[float]],
) -> None:
    # -6.0 Z-score drives physical concentration strictly below 0 ug/m3
    z_pred = torch.full((1, 16, 24, 5), -6.0, dtype=torch.float32, requires_grad=True)
    x_phys = inverse_zscore_pollutants_torch(z_pred, norm_stats["mean"], norm_stats["std"])
    assert bool((x_phys < 0.0).all())

    m_tgt = torch.zeros((1, 16, 24, 5), dtype=torch.bool)
    m_tgt[0, 0, 0, :] = True
    loss = compute_physical_nonnegativity_loss_spec(
        z_pred, norm_stats["mean"], norm_stats["std"], eligibility_mask=m_tgt
    )
    expected = torch.relu(-x_phys[0, 0, 0, :]).pow(2).mean()
    assert torch.allclose(loss, expected, atol=1e-6)
    loss.backward()
    assert z_pred.grad is not None
    assert bool((z_pred.grad[0, 0, 0, :] < 0.0).all())  # Gradient pushes prediction upward toward >= 0
    assert float(z_pred.grad[0, 1:, :, :].abs().max().item()) == 0.0


def test_empty_supervision_mask_and_nan_safe_input_guard(norm_stats: dict[str, list[float]]) -> None:
    pred = torch.randn(2, 16, 24, 5, requires_grad=True)
    target = torch.full((2, 16, 24, 5), float("nan"))
    empty_mask = torch.zeros(2, 16, 24, 5, dtype=torch.bool)

    loss_denoise = compute_masked_denoising_loss_spec(target, pred, empty_mask)
    loss_phys = compute_physical_nonnegativity_loss_spec(
        pred, norm_stats["mean"], norm_stats["std"], eligibility_mask=empty_mask
    )
    total = loss_denoise + loss_phys
    assert float(total.item()) == 0.0
    assert not math.isnan(float(total.item()))
    total.backward()
    assert pred.grad is not None
    assert torch.all(pred.grad == 0.0)

    # NaN-safe input guard avoids NaN * 0.0 = NaN
    raw = torch.tensor([[[[1.5, float("nan"), -0.2]]]], dtype=torch.float32)
    obs_mask = torch.tensor([[[[True, False, True]]]])
    safe = prepare_safe_observed_input_torch(raw, obs_mask)
    assert torch.all(torch.isfinite(safe))
    assert float(safe[0, 0, 0, 1].item()) == 0.0


def test_frozen_slm_backbone_detached_output_allows_trainable_adapter_gradients() -> None:
    """Verify HuggingFaceSLMContextEncoder uses torch.no_grad() (NOT inference_mode) so projection can backprop."""
    encoder = HuggingFaceSLMContextEncoder(
        model_name_or_path="synthetic/frozen-backbone",
        d_slm=16,
        d_context=8,
        freeze_backbone=True,
        use_projection=True,
        projection_seed=7,
    )

    frozen_linear = torch.nn.Linear(4, 16)
    for p in frozen_linear.parameters():
        p.requires_grad_(False)

    class _DummyBackbone(torch.nn.Module):
        def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> SimpleNamespace:
            emb = frozen_linear(input_ids.float().unsqueeze(-1).expand(-1, -1, 4))
            return SimpleNamespace(last_hidden_state=emb)

    encoder.tokenizer = lambda prompts, **kw: {
        "input_ids": torch.tensor([[1, 2, 3, 0] for _ in prompts], dtype=torch.long),
        "attention_mask": torch.tensor([[1, 1, 1, 0] for _ in prompts], dtype=torch.long),
    }
    encoder.backbone = _DummyBackbone()
    encoder.target_device = torch.device("cpu")
    encoder._is_loaded = True

    tok_emb, _ = encoder.encode_tokens(["synthetic prompt"])
    assert tok_emb.is_inference() is False
    assert tok_emb.requires_grad is False

    res = encoder.encode_with_provenance(["synthetic prompt"])
    out = res.embeddings
    assert out.shape == (1, 8)
    assert out.is_inference() is False
    assert out.requires_grad is True

    loss = out.pow(2).mean()
    loss.backward()
    assert encoder.projection is not None
    assert encoder.projection.weight.grad is not None
    assert torch.all(torch.isfinite(encoder.projection.weight.grad))
    assert frozen_linear.weight.grad is None


# ==============================================================================
# 4. Context Provenance, Neutral Wind Semantics & Cache Identity
# ==============================================================================


def test_wind_descriptions_neutral_and_explicitly_heuristic() -> None:
    for wd in (30.0, 180.0, 270.0):
        _, _, regime = describe_wind(5.0, wd, resultant_length=0.95)
        text = regime.lower()
        assert "clean oceanic air" not in text
        assert "regional inland air" not in text
        assert "air-mass source unverified" in text


def test_context_cache_key_hidden_invariance_and_visible_value_sensitivity(
    hk_b_test_ds: HongKongSpatialTemporalDataset,
) -> None:
    sample_a = hk_b_test_ds[0]
    encoder_1 = MockSLMContextEncoder(d_slm=896, d_context=128, use_projection=True, projection_seed=42)
    builder = EnvironmentalContextBuilder(default_format="narrative")

    res_base = builder.encode_dataset_sample(sample_a, encoder=encoder_1)

    # 1. Counterfactual mutation on unobserved cells (model_observation_mask == 0): cache_keys & prompts MUST be invariant
    sample_hidden_mutated = {
        k: (v.clone() if isinstance(v, torch.Tensor) else v) for k, v in sample_a.items()
    }
    unobs = sample_hidden_mutated["model_observation_mask"] == 0
    assert int(unobs.sum().item()) > 0
    sample_hidden_mutated["x_physical_observed"][unobs] = 999.0
    sample_hidden_mutated["x_observed"][unobs] = 999.0
    res_hidden_mutated = builder.encode_dataset_sample(sample_hidden_mutated, encoder=encoder_1)
    assert res_hidden_mutated.prompts == res_base.prompts
    assert res_hidden_mutated.cache_keys == res_base.cache_keys

    # 2. Legitimate observed meteorology change (mask == 1) with identical window_id & mask: cache_key MUST change!
    sample_vis_mutated = {
        k: (v.clone() if isinstance(v, torch.Tensor) else v) for k, v in sample_a.items()
    }
    # Channel 7 is temperature (100% observed in ERA5)
    assert int(sample_vis_mutated["model_observation_mask"][0, 0, 7].item()) == 1
    sample_vis_mutated["x_physical_observed"][0, 0, 7] += 0.5
    res_vis_mutated = builder.encode_dataset_sample(sample_vis_mutated, encoder=encoder_1)
    assert res_vis_mutated.cache_keys[0] != res_base.cache_keys[0]
    # Unchanged stations keep their exact cache key
    assert res_vis_mutated.cache_keys[1:] == res_base.cache_keys[1:]

    # 3. Projection seed / weight change MUST change cache_keys
    encoder_2 = MockSLMContextEncoder(d_slm=896, d_context=128, use_projection=True, projection_seed=99)
    res_proj_changed = builder.encode_dataset_sample(sample_a, encoder=encoder_2)
    assert res_proj_changed.cache_keys != res_base.cache_keys


# ==============================================================================
# 5. Backend FastAPI Serialization, Timestamp & Capability Tests
# ==============================================================================


def test_safe_json_response_nan_inf_and_zero_preservation() -> None:
    payload = {
        "zero_float": 0.0,
        "neg_zero": -0.0,
        "nan_val": float("nan"),
        "pos_inf": float("inf"),
        "neg_inf": float("-inf"),
        "nested": [np.float32("nan"), np.float32(0.0), np.float64(12.3456), {"inf": np.float64("-inf")}],
    }
    sanitized = sanitize_for_json(payload)
    assert sanitized["zero_float"] == 0.0
    assert sanitized["neg_zero"] == 0.0
    assert sanitized["nan_val"] is None
    assert sanitized["pos_inf"] is None
    assert sanitized["neg_inf"] is None
    assert sanitized["nested"][0] is None
    assert sanitized["nested"][1] == 0.0
    assert math.isclose(sanitized["nested"][2], 12.3456, rel_tol=1e-6)
    assert sanitized["nested"][3]["inf"] is None

    resp = SafeJSONResponse(content=payload)
    raw_text = resp.body.decode("utf-8")
    assert "NaN" not in raw_text
    assert "Infinity" not in raw_text
    parsed = json.loads(raw_text)
    assert parsed["zero_float"] == 0.0
    assert parsed["nan_val"] is None


def test_backend_real_missing_windows_and_zero_preservation(client: TestClient) -> None:
    # Causeway Bay sample 0 has genuine natural pollutant missingness
    r_cb = client.get("/api/samples/0?station=CB&config_id=hk-b")
    assert r_cb.status_code == 200
    assert "NaN" not in r_cb.text
    d_cb = r_cb.json()
    total_nulls = 0
    for ch_payload in d_cb["pollutants"].values():
        actual = ch_payload["actual"]
        nat_mask = ch_payload["natural_mask"]
        assert len(actual) == 24 and len(nat_mask) == 24
        for val, m in zip(actual, nat_mask):
            if m == 0:
                assert val is None
                total_nulls += 1
            else:
                assert isinstance(val, (int, float)) and math.isfinite(val)
    assert total_nulls > 0

    # Coverage-masked traffic variant hk-c-local-mask-v1 masks traffic channels at rural Tap Mun (>10 km)
    r_tmn = client.get("/api/samples/100?station=TMN&config_id=hk-c-local-mask-v1")
    assert r_tmn.status_code == 200
    d_tmn = r_tmn.json()
    assert len(d_tmn["active_channel_names"]) == 13
    for traffic_ch in ("Traffic Speed", "Traffic Congestion"):
        tp = d_tmn["pollutants"][traffic_ch]
        assert all(v is None for v in tp["actual"])
        assert all(m == 0 for m in tp["natural_mask"])


def test_backend_split_boundaries_purge_buffers_and_hkt_timestamps(client: TestClient) -> None:
    expected_sids = list(HongKongSpatialContract.from_json(DEFAULT_SPATIAL_CONTRACT_PATH).station_ids)

    # Train boundaries: 0 .. 18384
    r_train_0 = client.get("/api/samples/0?station=CW&config_id=hk-b")
    assert r_train_0.status_code == 200
    assert r_train_0.json()["temporal_split"] == "train"
    assert r_train_0.json()["window_start_iso"] == "2019-01-01T00:00:00+08:00"
    assert r_train_0.json()["window_end_iso"] == "2019-01-01T23:00:00+08:00"

    r_train_last = client.get("/api/samples/18384?station=CW&config_id=hk-b")
    assert r_train_last.status_code == 200
    assert r_train_last.json()["temporal_split"] == "train"
    assert r_train_last.json()["synchronized_group_index"] == 18384

    # Purge buffer 1: 18385 .. 18431 -> HTTP 404 PURGED_BUFFER_WINDOW
    for buf_idx in (18385, 18400, 18431):
        r_buf = client.get(f"/api/samples/{buf_idx}?station=CW&config_id=hk-b")
        assert r_buf.status_code == 404
        detail = r_buf.json()["detail"]
        assert detail["error_code"] == "PURGED_BUFFER_WINDOW"
        assert detail["nearest_retained_before"] == 18384
        assert detail["nearest_retained_after"] == 18432

    # Val boundaries: 18432 .. 22344 (synchronized_group_index 0 .. 3912)
    r_val_first = client.get("/api/samples/18432?station=CW&config_id=hk-b")
    assert r_val_first.status_code == 200
    d_val = r_val_first.json()
    assert d_val["temporal_split"] == "val"
    assert d_val["synchronized_group_index"] == 0
    assert d_val["window_start_iso"].endswith("+08:00")

    # Purge buffer 2: 22345 .. 22391 -> HTTP 404 PURGED_BUFFER_WINDOW
    for buf_idx in (22345, 22391):
        r_buf2 = client.get(f"/api/samples/{buf_idx}?station=CW&config_id=hk-b")
        assert r_buf2.status_code == 404
        assert r_buf2.json()["detail"]["error_code"] == "PURGED_BUFFER_WINDOW"

    # Test boundaries: 22392 .. 26280 (synchronized_group_index 0 .. 3888)
    r_test_first = client.get("/api/samples/22392?station=CW&config_id=hk-b&scenario=mcar_30")
    assert r_test_first.status_code == 200
    d_test_first = r_test_first.json()
    assert d_test_first["temporal_split"] == "test"
    assert d_test_first["synchronized_group_index"] == 0
    assert d_test_first["benchmark_scenario"] == "mcar_30"
    assert sum(ch["eval_target_count"] for ch in d_test_first["pollutants"].values()) > 0

    r_test_last = client.get("/api/samples/26280?station=CW&config_id=hk-b")
    assert r_test_last.status_code == 200
    assert r_test_last.json()["temporal_split"] == "test"
    assert r_test_last.json()["synchronized_group_index"] == 3888
    assert r_test_last.json()["window_end_iso"] == "2021-12-31T23:00:00+08:00"

    # Explicit window_id and synchronized split-group lookups
    wid = d_val["window_id"]
    r_wid = client.get(f"/api/windows/by-id/{wid}?config_id=hk-b")
    assert r_wid.status_code == 200
    assert r_wid.json()["window_start_iso"] == d_val["window_start_iso"]

    r_grp = client.get("/api/splits/val/groups/0?config_id=hk-b")
    assert r_grp.status_code == 200
    assert r_grp.json()["tensor_shape"] == [16, 24, 11]
    assert r_grp.json()["station_ids"] == expected_sids


def test_backend_input_validation_and_capabilities_and_501_gates(client: TestClient) -> None:
    # Unknown station & out-of-range sample
    assert client.get("/api/samples/0?station=DELHI_01").status_code == 404
    assert client.get("/api/samples/999999?station=CW").status_code == 404
    assert client.get("/api/samples/-1?station=CW").status_code == 404

    # Invalid configuration or path injection rejected with 422
    assert client.get("/api/samples/0?station=CW&config_id=../../etc/passwd").status_code == 422
    assert client.get("/api/context/sample?sample_idx=0&station=CW&config_id=hk-v1.0-raw").status_code == 422
    # Valid context preview on hk-b
    r_ctx = client.get("/api/context/sample?sample_idx=0&station=CW&config_id=hk-b&include_mock_embedding=true")
    assert r_ctx.status_code == 200
    d_ctx = r_ctx.json()
    assert d_ctx["mock_encoder_verification"]["is_mock"] is True
    assert d_ctx["mock_encoder_verification"]["pretrained_inference_verified"] is False

    # Capability contract covers all 13 required items
    r_cap = client.get("/api/capabilities")
    assert r_cap.status_code == 200
    caps = r_cap.json()["capabilities"]
    expected_true = {
        "hk_dataset_browsing",
        "dataset_configuration_metadata",
        "station_analysis",
        "window_visualization",
        "spatial_metadata",
        "context_generation",
        "mock_encoder_verification",
    }
    expected_false = {
        "real_pretrained_slm_inference",
        "baseline_model_inference",
        "ctdi_inference",
        "diffusion_inference",
        "benchmark_execution",
        "experiment_history",
    }
    assert set(caps.keys()) == expected_true | expected_false
    for key in expected_true:
        assert caps[key]["available"] is True, key
    for key in expected_false:
        assert caps[key]["available"] is False, key
        assert len(caps[key]["reason"]) > 10

    # Unimplemented execution routes return HTTP 501 with zero fake predictions
    for path, body in (
        ("/api/impute", {"sample_idx": 0}),
        ("/api/impute/preview", {}),
        ("/api/impute/upload", {}),
        ("/api/models/select", {"model_id": "hk_ctdi"}),
        ("/api/comparison/run", {}),
        ("/api/comparison/run-upload", {}),
        ("/api/comparison/compare-runs", {}),
        ("/api/comparison/re-run/run_1", {}),
    ):
        resp = client.post(path, json=body)
        assert resp.status_code == 501, path
        detail = resp.json()["detail"]
        assert detail["available"] is False
        assert detail["error_code"] == "CAPABILITY_NOT_IMPLEMENTED"
        assert "imputed_values" not in resp.json()


def test_cold_start_concurrent_requests_no_station_duplication(monkeypatch: pytest.MonkeyPatch) -> None:
    """Concurrent requests into an uninitialized store must yield exactly 16 unique stations."""
    fresh_store = _AuthoritativeHKStore()
    monkeypatch.setattr(api_module, "STORE", fresh_store)

    local_client = TestClient(app)
    n_workers = 8
    barrier = threading.Barrier(n_workers)
    endpoints = [
        "/api/health",
        "/api/stations",
        "/api/metadata?config_id=hk-b",
        "/api/capabilities",
        "/api/stations",
        "/api/health",
        "/api/samples/0?station=CB&config_id=hk-b",
        "/api/samples/0?station=CW&config_id=hk-b",
    ]

    def _hit(ep: str) -> tuple[str, int, dict]:
        barrier.wait(timeout=10.0)
        resp = local_client.get(ep)
        return ep, resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=n_workers) as pool:
        results = list(pool.map(_hit, endpoints))

    for ep, status, data in results:
        assert status == 200, f"{ep} returned {status}"
        if ep == "/api/health":
            assert data["total_stations"] == 16
        elif ep == "/api/stations":
            stns = data["stations"]
            assert len(stns) == 16
            assert data["total"] == 16
            assert len({s["station_id"] for s in stns}) == 16
        elif ep.startswith("/api/samples/0"):
            assert len(data["active_channel_names"]) == 11

    # Re-check sequential /api/health and /api/stations after cold-start burst
    r_health = local_client.get("/api/health").json()
    r_stations = local_client.get("/api/stations").json()
    assert r_health["total_stations"] == 16
    assert len(r_stations["stations"]) == 16
    assert r_stations["total"] == 16
    assert len({s["station_id"] for s in r_stations["stations"]}) == 16


# ==============================================================================
# 6. Frontend Static Contract & Route Compatibility Tests
# ==============================================================================


def test_frontend_source_contains_zero_obsolete_legacy_identifiers() -> None:
    frontend_src = PROJECT_ROOT / "frontend" / "src"
    forbidden_patterns = [
        r"\bdelhi\b",
        r"\bbeijing\b",
        r"\bkeras\b",
        r"pytorch\s*2\.6",
        r"419,?496",
        r"best_temporal_transformer",
        r"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    ]
    combined = re.compile("|".join(forbidden_patterns), re.IGNORECASE)

    violations: list[str] = []
    for path in sorted(frontend_src.rglob("*")):
        if path.suffix in {".js", ".jsx", ".ts", ".tsx"}:
            text = path.read_text(encoding="utf-8")
            for match in combined.finditer(text):
                violations.append(f"{path.relative_to(PROJECT_ROOT)}: {match.group(0)!r}")
    assert violations == []


def test_frontend_api_endpoints_match_registered_backend_routes() -> None:
    api_js = (PROJECT_ROOT / "frontend" / "src" / "services" / "api.js").read_text(encoding="utf-8")
    # Strip `${buildQuery({...})}` and `${query}` query-string suffixes before extracting route paths
    stripped_js = re.sub(r"\$\{buildQuery\(\{[\s\S]*?\}\)\}|\$\{query\}", "", api_js)
    # Replace `${encodeURIComponent(foo)}` or `${foo}` path params with `{param}`
    stripped_js = re.sub(r"\$\{[^}]+\}", "{param}", stripped_js)
    raw_refs = re.findall(r"['\"`](/api/[a-zA-Z0-9_./{}-]+)", stripped_js)
    normalized_refs = {ref.rstrip("/") for ref in raw_refs if ref.rstrip("/") != "/api"}

    backend_routes = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api/"):
            backend_routes.add(re.sub(r"\{[^}]+\}", "{param}", path).rstrip("/"))

    missing_in_backend = normalized_refs - backend_routes
    assert missing_in_backend == set(), f"Frontend calls unregistered backend routes: {missing_in_backend}"


def test_frontend_contract_metadata_and_chart_null_gap_configuration() -> None:
    contract_js = (PROJECT_ROOT / "frontend" / "src" / "constants" / "datasetContract.js").read_text(encoding="utf-8")
    assert "DEFAULT_CONFIG_ID = 'hk-b'" in contract_js
    assert "total_windows: 420496" in contract_js
    assert "retained_windows: 418992" in contract_js
    assert "bed6e3412a7c0f1287d769c125a4bd774befccadfa28a47d609a4ef2eae6f6fc" in contract_js

    traj_jsx = (PROJECT_ROOT / "frontend" / "src" / "views" / "TrajectoryExplorerView.jsx").read_text(encoding="utf-8")
    multi_jsx = (PROJECT_ROOT / "frontend" / "src" / "views" / "MultiPollutantView.jsx").read_text(encoding="utf-8")
    assert "connectNulls={false}" in traj_jsx
    assert "connectNulls={false}" in multi_jsx
