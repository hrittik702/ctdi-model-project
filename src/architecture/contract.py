"""Machine-readable architecture contract and lightweight tensor/mask/loss validators.

Implements Steps B, C, D, E, F, G, and H of Phase 4B-R.6:
- Establishes `configs/hk_architecture_contract_v1.json` referencing dataset, context, spatial,
  and normalization contracts by SHA-256 without duplicating dataset tables.
- Resolves distinct dimension terminology (`d_slm`, `d_context`, `d_model`, `d_head`,
  `d_num_context`, `d_cond`) with provisional CPU-friendly `d_context = 128` and experimental `512`.
- Formalizes station-level `[B, 16, D_context]` primary conditioning vs regional `[B, D_context]`
  and hierarchical experimental alternatives without silent broadcast mislabeling.
- Enforces unambiguous Boolean mask semantics (`M_natural`, `M_hide`, `M_observed`, `M_target`,
  `M_inference_needed`) and differentiable physical-unit non-negativity specifications.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import torch
import torch.nn.functional as F

from src.context.contract import DEFAULT_CONTEXT_CONTRACT_PATH
from src.dataset.configurations import DEFAULT_CONFIGURATION_ID, resolve_configuration
from src.dataset.contract import DEFAULT_DATASET_CONTRACT_PATH
from src.dataset.normalization import DEFAULT_NORMALIZATION_ARTIFACT_PATH
from src.dataset.spatial import DEFAULT_SPATIAL_CONTRACT_PATH, HongKongSpatialContract


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ARCHITECTURE_CONTRACT_PATH = PROJECT_ROOT / "configs" / "hk_architecture_contract_v1.json"

ARCHITECTURE_CONTRACT_NAME = "HongKongImputationArchitectureContract"
ARCHITECTURE_CONTRACT_VERSION = "1.0.0"

CANONICAL_STATION_COUNT = 16
CANONICAL_WINDOW_HOURS = 24
CANONICAL_TARGET_POLLUTANTS: Tuple[str, ...] = ("pm25", "pm10", "no2", "so2", "o3")
CANONICAL_TARGET_COUNT = len(CANONICAL_TARGET_POLLUTANTS)

PROVISIONAL_DEFAULT_D_CONTEXT = 128
EXPERIMENTAL_D_CONTEXT_ALTERNATIVES: Tuple[int, ...] = (512,)
PROVISIONAL_DEFAULT_GRANULARITY = "station_level"
SUPPORTED_CONDITIONING_GRANULARITIES: Tuple[str, ...] = (
    "station_level",
    "regional",
    "regional_broadcast",
    "hierarchical_station_plus_regional",
)
COMPONENT_STATUS_VALUES: Tuple[str, ...] = (
    "implemented_and_verified",
    "implemented_unverified",
    "planned",
    "optional_experimental_alternative",
    "deferred",
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _to_numpy(x: Any) -> np.ndarray:
    if isinstance(x, torch.Tensor):
        return x.detach().cpu().numpy()
    return np.asarray(x)


# ==============================================================================
# 1. EMBEDDING & CONDITIONING DIMENSION SPECIFICATION (STEP C)
# ==============================================================================


@dataclass(frozen=True)
class EmbeddingDimensionSpec:
    """Distinct terminology for semantic, numerical, and denoiser dimensions.

    None of `d_slm`, `d_context`, `d_model`, `d_head`, `d_num_context`, or `d_cond` are
    forced to be equal unless chosen by configuration; `d_model` must be divisible by `n_heads`.
    """

    d_slm: int = 896
    d_context: int = PROVISIONAL_DEFAULT_D_CONTEXT
    d_model: int = 128
    n_heads: int = 4
    d_num_context: int = 128
    d_cond: int = 128
    use_semantic_projection: bool = True

    def __post_init__(self) -> None:
        for name in ("d_slm", "d_context", "d_model", "n_heads", "d_num_context", "d_cond"):
            val = getattr(self, name)
            if not isinstance(val, int) or isinstance(val, bool) or val <= 0:
                raise ValueError(f"Dimension '{name}' must be a positive integer, got {val!r}.")
        if self.d_model % self.n_heads != 0:
            raise ValueError(
                f"d_model ({self.d_model}) must be divisible by n_heads ({self.n_heads})."
            )

    @property
    def d_head(self) -> int:
        return self.d_model // self.n_heads

    @property
    def effective_semantic_dim(self) -> int:
        return self.d_context if self.use_semantic_projection else self.d_slm

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["d_head"] = self.d_head
        out["effective_semantic_dim"] = self.effective_semantic_dim
        return out


# ==============================================================================
# 2. SPATIAL CONDITIONING GRANULARITY VALIDATOR (STEP D)
# ==============================================================================


def validate_conditioning_granularity(
    z_context: Union[np.ndarray, torch.Tensor],
    *,
    granularity: str = PROVISIONAL_DEFAULT_GRANULARITY,
    batch_size: Optional[int] = None,
    num_stations: int = CANONICAL_STATION_COUNT,
    expected_dim: Optional[int] = None,
    z_regional: Optional[Union[np.ndarray, torch.Tensor]] = None,
) -> Dict[str, Any]:
    """Validate station-level `[B, 16, D]`, regional `[B, D]`, or hierarchical context shapes.

    Prohibits silently passing `[B, D]` under `granularity='station_level'` or passing
    constant broadcast `[B, 16, D]` derived from a regional vector without declaring
    `granularity='regional_broadcast'`.
    """
    gran = str(granularity).strip().lower()
    if gran not in SUPPORTED_CONDITIONING_GRANULARITIES:
        raise ValueError(
            f"Unsupported conditioning granularity '{granularity}'. "
            f"Expected one of {SUPPORTED_CONDITIONING_GRANULARITIES}."
        )
    arr = _to_numpy(z_context)
    if not np.all(np.isfinite(arr)):
        raise ValueError("Semantic context tensor contains NaN or Inf values.")

    if gran == "regional":
        if arr.ndim != 2:
            raise ValueError(
                f"Regional conditioning requires 2D shape [B, D_context], got {arr.shape}."
            )
        b_actual, d_actual = arr.shape
        s_actual: Optional[int] = None
    elif gran in ("station_level", "regional_broadcast"):
        if arr.ndim != 3:
            raise ValueError(
                f"'{gran}' conditioning requires 3D shape [B, {num_stations}, D_context], got {arr.shape}."
            )
        b_actual, s_actual, d_actual = arr.shape
        if s_actual != num_stations:
            raise ValueError(
                f"Station axis length {s_actual} != expected {num_stations} HK stations."
            )
    else:
        # hierarchical_station_plus_regional
        if arr.ndim != 3 or arr.shape[1] != num_stations:
            raise ValueError(
                f"Hierarchical station tensor must have shape [B, {num_stations}, D_context], got {arr.shape}."
            )
        b_actual, s_actual, d_actual = arr.shape
        if z_regional is None:
            raise ValueError(
                "granularity='hierarchical_station_plus_regional' requires explicit z_regional [B, D_regional]."
            )
        reg_arr = _to_numpy(z_regional)
        if reg_arr.ndim != 2 or reg_arr.shape[0] != b_actual:
            raise ValueError(
                f"z_regional must have shape [{b_actual}, D_regional], got {reg_arr.shape}."
            )
        if not np.all(np.isfinite(reg_arr)):
            raise ValueError("z_regional contains NaN or Inf values.")

    if batch_size is not None and b_actual != batch_size:
        raise ValueError(f"Context batch size {b_actual} != expected batch_size {batch_size}.")
    if expected_dim is not None and d_actual != expected_dim:
        raise ValueError(f"Context embedding dim {d_actual} != expected_dim {expected_dim}.")

    return {
        "valid": True,
        "granularity": gran,
        "batch_size": int(b_actual),
        "num_stations": s_actual,
        "embedding_dim": int(d_actual),
        "temporal_broadcast_rule": (
            "[B, 16, D] -> unsqueeze(2) -> [B, 16, 1, D] across T=24 hours"
            if s_actual is not None
            else "[B, D] -> unsqueeze(1).unsqueeze(2) -> [B, 1, 1, D] across S=16, T=24"
        ),
    }


# ==============================================================================
# 3. STANDARDIZED BOOLEAN MASK CONTRACT (STEP F)
# ==============================================================================


@dataclass(frozen=True)
class CanonicalMaskBundle:
    """Explicit Boolean mask family separating observation, supervision, and deployment inference."""

    m_natural: np.ndarray                    # [..., C] uint8: 1 = finite source observation exists
    m_hide: np.ndarray                       # [..., C] uint8: 1 = artificially hidden position
    m_observed: np.ndarray                   # [..., C] uint8: M_natural AND NOT M_hide
    m_target: np.ndarray                     # [..., 5] uint8: (M_natural AND M_hide) on 5 target pollutants
    m_inference_needed: np.ndarray           # [..., 5] uint8: NOT M_observed on 5 target pollutants
    m_natural_missing_pollutants: np.ndarray # [..., 5] uint8: NOT M_natural on 5 target pollutants
    target_channel_selector: np.ndarray      # [C] bool: True on indices 0..4, False on 5..C-1


def _validate_binary_array(arr: Any, name: str) -> np.ndarray:
    np_arr = _to_numpy(arr)
    uniq = np.unique(np_arr)
    if not np.all(np.isin(uniq, [0, 1, False, True])):
        raise ValueError(f"Mask '{name}' must contain binary values in {{0, 1}}, got {uniq.tolist()}.")
    return (np_arr > 0)


def compute_canonical_masks(
    m_natural: Any,
    m_hide: Optional[Any] = None,
    *,
    num_target_pollutants: int = CANONICAL_TARGET_COUNT,
    allow_auxiliary_hiding_in_observed: bool = True,
) -> CanonicalMaskBundle:
    """Compute canonical Boolean masks from `M_natural` and optional `M_hide`.

    Rules:
    - `M_observed = M_natural AND NOT M_hide` across all `C` channels.
    - `M_target = M_natural AND M_hide AND target_channel_selector`, sliced to `[..., 5]`.
      Auxiliary channels (`c >= 5`) are NEVER included in `M_target` even if hidden in `M_observed`.
    - `M_inference_needed = (NOT M_observed)[..., :5]` identifies all pollutant positions missing
      at model input time (union of naturally missing and artificially hidden pollutant cells).
    """
    nat_bool = _validate_binary_array(m_natural, "M_natural")
    num_channels = nat_bool.shape[-1]
    if num_channels < num_target_pollutants:
        raise ValueError(
            f"Channel axis {num_channels} < num_target_pollutants ({num_target_pollutants})."
        )

    if m_hide is None:
        hide_bool = np.zeros_like(nat_bool, dtype=bool)
    else:
        hide_raw = _validate_binary_array(m_hide, "M_hide")
        if hide_raw.shape == nat_bool.shape:
            hide_bool = hide_raw
        elif hide_raw.shape == (*nat_bool.shape[:-1], num_target_pollutants):
            hide_bool = np.zeros_like(nat_bool, dtype=bool)
            hide_bool[..., :num_target_pollutants] = hide_raw
        else:
            raise ValueError(
                f"M_hide shape {hide_raw.shape} incompatible with M_natural shape {nat_bool.shape}."
            )

    if not allow_auxiliary_hiding_in_observed and num_channels > num_target_pollutants:
        if np.any(hide_bool[..., num_target_pollutants:]):
            raise ValueError("Auxiliary channels (indices >= 5) must not be hidden when disallowed.")

    selector = np.zeros((num_channels,), dtype=bool)
    selector[:num_target_pollutants] = True

    obs_bool = nat_bool & (~hide_bool)
    target_full_bool = nat_bool & hide_bool & selector
    target_5_bool = target_full_bool[..., :num_target_pollutants]
    infer_5_bool = (~obs_bool)[..., :num_target_pollutants]
    nat_miss_5_bool = (~nat_bool)[..., :num_target_pollutants]

    return CanonicalMaskBundle(
        m_natural=nat_bool.astype(np.uint8),
        m_hide=hide_bool.astype(np.uint8),
        m_observed=obs_bool.astype(np.uint8),
        m_target=target_5_bool.astype(np.uint8),
        m_inference_needed=infer_5_bool.astype(np.uint8),
        m_natural_missing_pollutants=nat_miss_5_bool.astype(np.uint8),
        target_channel_selector=selector,
    )


def convert_legacy_eval_mask(
    m_eval_keep_polarity: Any,
    m_natural: Any,
    *,
    num_target_pollutants: int = CANONICAL_TARGET_COUNT,
) -> CanonicalMaskBundle:
    """Explicit conversion boundary from historical `M_eval` (`1=kept, 0=hidden`) to canonical masks.

    Historical docs wrote `1 - M_eval` as the loss mask, which erroneously assigns `1` to naturally
    missing positions (`M_natural == 0` -> `M_eval == 0` -> `1 - M_eval == 1`). Intersecting with
    `M_natural` prevents naturally missing NaNs from ever entering `M_target`.
    """
    keep_bool = _validate_binary_array(m_eval_keep_polarity, "M_eval_legacy")
    nat_bool = _validate_binary_array(m_natural, "M_natural")
    if keep_bool.shape != nat_bool.shape:
        raise ValueError(
            f"Legacy M_eval shape {keep_bool.shape} != M_natural shape {nat_bool.shape}."
        )
    if np.any(keep_bool & (~nat_bool)):
        raise ValueError(
            "Invalid legacy M_eval: marks positions as observed (1) where M_natural == 0."
        )
    m_hide = nat_bool & (~keep_bool)
    return compute_canonical_masks(nat_bool, m_hide, num_target_pollutants=num_target_pollutants)


def validate_mask_contract(
    *,
    m_natural: Any,
    m_observed: Any,
    m_target: Any,
    target_physical: Optional[Any] = None,
    num_target_pollutants: int = CANONICAL_TARGET_COUNT,
) -> Dict[str, Any]:
    """Validate mask invariants across natural missingness, model visibility, and supervision."""
    nat = _validate_binary_array(m_natural, "M_natural")
    obs = _validate_binary_array(m_observed, "M_observed")
    tgt = _validate_binary_array(m_target, "M_target")

    if nat.shape != obs.shape:
        raise ValueError(f"M_natural shape {nat.shape} != M_observed shape {obs.shape}.")
    expected_tgt_shape = (*nat.shape[:-1], num_target_pollutants)
    if tgt.shape != expected_tgt_shape:
        raise ValueError(
            f"M_target shape {tgt.shape} != expected 5-pollutant shape {expected_tgt_shape}."
        )

    # 1. Model can never observe a position that is naturally missing
    if np.any(obs & (~nat)):
        raise ValueError("Mask violation: M_observed == 1 where M_natural == 0.")

    # 2. Supervised target can never include naturally missing positions
    nat_5 = nat[..., :num_target_pollutants]
    if np.any(tgt & (~nat_5)):
        raise ValueError("Mask violation (Target Firewall): M_target == 1 where M_natural == 0.")

    # 3. Supervised target can never simultaneously be visible in M_observed (data leakage!)
    obs_5 = obs[..., :num_target_pollutants]
    if np.any(tgt & obs_5):
        raise ValueError("Mask violation (Leakage): M_target == 1 where M_observed == 1.")

    # 4. If target_physical is provided, every M_target == 1 cell MUST be finite
    if target_physical is not None:
        tp = _to_numpy(target_physical)
        if tp.shape != expected_tgt_shape:
            raise ValueError(
                f"target_physical shape {tp.shape} != expected {expected_tgt_shape}."
            )
        if np.any(tgt & (~np.isfinite(tp))):
            raise ValueError("Mask violation: target_physical is NaN/Inf at M_target == 1.")

    infer_5 = ~obs_5
    return {
        "valid": True,
        "observed_pollutant_cells": int(obs_5.sum()),
        "supervised_target_cells": int(tgt.sum()),
        "natural_missing_pollutant_cells": int((~nat_5).sum()),
        "deployment_inference_cells": int(infer_5.sum()),
        "target_is_empty": bool(tgt.sum() == 0),
    }


# ==============================================================================
# 4. CANONICAL TENSOR BATCH VALIDATOR (STEP E)
# ==============================================================================


def validate_canonical_tensor_batch(
    batch: Mapping[str, Any],
    *,
    config_id: str = DEFAULT_CONFIGURATION_ID,
    spatial_contract_path: Optional[Path] = None,
    z_raw_slm: Optional[Any] = None,
    z_context: Optional[Any] = None,
    conditioning_granularity: str = PROVISIONAL_DEFAULT_GRANULARITY,
    expected_d_context: Optional[int] = None,
    diffusion_state_or_pred: Optional[Any] = None,
) -> Dict[str, Any]:
    """Validate canonical `[B, 16, 24, C]` numerical, `[B, 16, 24, 5]` target, spatial & context tensors."""
    cfg = resolve_configuration(config_id)
    sc_path = Path(spatial_contract_path) if spatial_contract_path is not None else DEFAULT_SPATIAL_CONTRACT_PATH
    sc = HongKongSpatialContract.from_json(sc_path)

    for req_key in ("x_observed", "model_observation_mask", "station_ids", "distance_matrix"):
        if req_key not in batch:
            raise KeyError(f"Canonical batch missing required key '{req_key}'.")

    x_obs = _to_numpy(batch["x_observed"])
    m_obs = _to_numpy(batch["model_observation_mask"])
    if x_obs.ndim != 4:
        raise ValueError(f"x_observed must have 4D shape [B, 16, 24, C], got {x_obs.shape}.")
    bsz, n_st, n_hr, n_ch = x_obs.shape
    if (n_st, n_hr, n_ch) != (CANONICAL_STATION_COUNT, CANONICAL_WINDOW_HOURS, cfg.num_channels):
        raise ValueError(
            f"x_observed shape {x_obs.shape} != expected [B, {CANONICAL_STATION_COUNT}, "
            f"{CANONICAL_WINDOW_HOURS}, {cfg.num_channels}] for config '{cfg.config_id}'."
        )
    if m_obs.shape != x_obs.shape:
        raise ValueError(f"model_observation_mask shape {m_obs.shape} != x_observed shape {x_obs.shape}.")
    if not np.all(np.isfinite(x_obs)):
        raise ValueError(
            "x_observed contains NaN/Inf; unobserved positions must be masked safely via torch.where/fill."
        )
    _validate_binary_array(m_obs, "model_observation_mask")

    # Station alignment check
    sids = _to_numpy(batch["station_ids"]).astype(np.int64)
    expected_sids = np.asarray(sc.station_ids, dtype=np.int64)
    if sids.ndim == 1:
        if not np.array_equal(sids, expected_sids):
            raise ValueError(f"station_ids {sids.tolist()} != canonical {expected_sids.tolist()}.")
    elif sids.ndim == 2:
        if sids.shape != (bsz, CANONICAL_STATION_COUNT):
            raise ValueError(f"Batched station_ids shape {sids.shape} != {(bsz, CANONICAL_STATION_COUNT)}.")
        for b_i in range(bsz):
            if not np.array_equal(sids[b_i], expected_sids):
                raise ValueError(f"station_ids row {b_i} does not match canonical HK station ordering.")
    else:
        raise ValueError(f"Invalid station_ids ndim={sids.ndim}.")

    # Distance matrix check
    dmat = _to_numpy(batch["distance_matrix"])
    dmat_2d = dmat[0] if (dmat.ndim == 3 and dmat.shape[0] == bsz) else dmat
    if dmat_2d.shape != (CANONICAL_STATION_COUNT, CANONICAL_STATION_COUNT):
        raise ValueError(f"distance_matrix shape {dmat.shape} invalid; expected [16, 16].")
    if not np.allclose(dmat_2d, dmat_2d.T, atol=1e-4) or not np.allclose(np.diag(dmat_2d), 0.0, atol=1e-5):
        raise ValueError("distance_matrix must be symmetric with zero diagonal.")

    # Target & evaluation mask checks (canonical 5-pollutant [B, 16, 24, 5] contract)
    mask_report: Optional[Dict[str, Any]] = None
    has_5_keys = "target_pollutants_physical" in batch or "target_pollutants_mask" in batch
    has_full_keys = "target_physical" in batch or "evaluation_mask" in batch
    if has_5_keys or has_full_keys:
        exp_t_shape = (bsz, CANONICAL_STATION_COUNT, CANONICAL_WINDOW_HOURS, CANONICAL_TARGET_COUNT)
        if has_5_keys:
            if "target_pollutants_physical" not in batch or "target_pollutants_mask" not in batch:
                raise KeyError(
                    "Supervised batch must provide both 'target_pollutants_physical' and 'target_pollutants_mask'."
                )
            t_phys_5 = _to_numpy(batch["target_pollutants_physical"])
            e_mask_5 = _to_numpy(batch["target_pollutants_mask"])
            if t_phys_5.shape != exp_t_shape:
                raise ValueError(
                    f"target_pollutants_physical shape {t_phys_5.shape} != expected {exp_t_shape}."
                )
            if e_mask_5.shape != exp_t_shape:
                raise ValueError(
                    f"target_pollutants_mask shape {e_mask_5.shape} != expected {exp_t_shape}."
                )
        else:
            t_phys_5 = None
            e_mask_5 = None

        if has_full_keys:
            if "target_physical" not in batch or "evaluation_mask" not in batch:
                raise KeyError("Supervised batch must provide both 'target_physical' and 'evaluation_mask'.")
            t_full = _to_numpy(batch["target_physical"])
            e_full = _to_numpy(batch["evaluation_mask"])
            valid_full_shapes = (
                exp_t_shape,
                (bsz, CANONICAL_STATION_COUNT, CANONICAL_WINDOW_HOURS, cfg.num_channels),
            )
            if t_full.shape not in valid_full_shapes or e_full.shape != t_full.shape:
                raise ValueError(
                    f"target_physical {t_full.shape} / evaluation_mask {e_full.shape} incompatible "
                    f"with 5-pollutant {exp_t_shape} or full-channel {valid_full_shapes[1]}."
                )
            if e_full.shape[-1] > CANONICAL_TARGET_COUNT and np.any(e_full[..., CANONICAL_TARGET_COUNT:] != 0):
                raise ValueError("Auxiliary channels (indices >= 5) must never have evaluation_mask == 1.")
            if t_phys_5 is None:
                t_phys_5 = t_full[..., :CANONICAL_TARGET_COUNT]
                e_mask_5 = e_full[..., :CANONICAL_TARGET_COUNT]

        assert t_phys_5 is not None and e_mask_5 is not None
        if "natural_observation_mask" in batch:
            mask_report = validate_mask_contract(
                m_natural=batch["natural_observation_mask"],
                m_observed=m_obs,
                m_target=e_mask_5,
                target_physical=t_phys_5,
            )

    # Optional future diffusion state / imputation prediction shape check (strictly 5 pollutants!)
    if diffusion_state_or_pred is not None:
        pred_arr = _to_numpy(diffusion_state_or_pred)
        exp_pred_shape = (bsz, CANONICAL_STATION_COUNT, CANONICAL_WINDOW_HOURS, CANONICAL_TARGET_COUNT)
        if pred_arr.shape != exp_pred_shape:
            raise ValueError(
                f"Diffusion state / imputation output shape {pred_arr.shape} violates the 5-pollutant "
                f"target contract {exp_pred_shape}; auxiliary features must not enter prediction targets."
            )

    # Optional semantic context checks
    cond_report: Optional[Dict[str, Any]] = None
    if z_context is not None:
        cond_report = validate_conditioning_granularity(
            z_context,
            granularity=conditioning_granularity,
            batch_size=bsz,
            num_stations=CANONICAL_STATION_COUNT,
            expected_dim=expected_d_context,
        )
    if z_raw_slm is not None:
        raw_arr = _to_numpy(z_raw_slm)
        if raw_arr.ndim not in (2, 3) or raw_arr.shape[0] != bsz:
            raise ValueError(f"z_raw_slm shape {raw_arr.shape} incompatible with batch size {bsz}.")

    return {
        "valid": True,
        "config_id": cfg.config_id,
        "batch_size": int(bsz),
        "numerical_shape": list(x_obs.shape),
        "target_pollutants": list(CANONICAL_TARGET_POLLUTANTS),
        "mask_validation": mask_report,
        "conditioning_validation": cond_report,
    }


# ==============================================================================
# 5. MATHEMATICAL LOSS SPECIFICATIONS & DIFFERENTIABLE FIXTURES (STEP G)
# ==============================================================================


def prepare_safe_observed_input_torch(
    x_normalized: torch.Tensor,
    m_observed: torch.Tensor,
    *,
    fill_value: float = 0.0,
) -> torch.Tensor:
    """Safely mask unobserved entries without IEEE-754 `NaN * 0.0 == NaN` propagation."""
    if x_normalized.shape != m_observed.shape:
        raise ValueError(
            f"x_normalized shape {x_normalized.shape} != m_observed shape {m_observed.shape}."
        )
    mask_bool = m_observed.to(device=x_normalized.device) > 0
    fill_t = torch.full_like(x_normalized, float(fill_value))
    out = torch.where(mask_bool, x_normalized, fill_t)
    if not torch.all(torch.isfinite(out)):
        raise ValueError("Observed positions (m_observed == 1) contain non-finite NaN/Inf values.")
    return out


def inverse_zscore_pollutants_torch(
    x_normalized_pollutants: torch.Tensor,
    mean_5: Union[Sequence[float], np.ndarray, torch.Tensor],
    std_5: Union[Sequence[float], np.ndarray, torch.Tensor],
) -> torch.Tensor:
    """Differentiable PyTorch inverse Z-score mapping normalized 5-pollutant outputs to `ug/m3`.

    Never converts `x_normalized_pollutants` to NumPy, preserving autograd `grad_fn`.
    """
    if x_normalized_pollutants.shape[-1] != CANONICAL_TARGET_COUNT:
        raise ValueError(
            f"Expected trailing dimension {CANONICAL_TARGET_COUNT} (5 pollutants), "
            f"got shape {tuple(x_normalized_pollutants.shape)}."
        )
    mu = torch.as_tensor(mean_5, dtype=x_normalized_pollutants.dtype, device=x_normalized_pollutants.device)
    sigma = torch.as_tensor(std_5, dtype=x_normalized_pollutants.dtype, device=x_normalized_pollutants.device)
    if mu.shape != (CANONICAL_TARGET_COUNT,) or sigma.shape != (CANONICAL_TARGET_COUNT,):
        raise ValueError(
            f"mean_5 and std_5 must each have shape ({CANONICAL_TARGET_COUNT},), "
            f"got {tuple(mu.shape)} and {tuple(sigma.shape)}."
        )
    if torch.any(sigma <= 0):
        raise ValueError("Pollutant standard deviations std_5 must be strictly positive.")
    return x_normalized_pollutants * sigma + mu


def compute_masked_denoising_loss_spec(
    target: torch.Tensor,
    prediction: torch.Tensor,
    m_target: torch.Tensor,
) -> torch.Tensor:
    """Reference masked MSE specification strictly over `m_target == 1` with safe empty-mask zero."""
    if target.shape != prediction.shape or target.shape != m_target.shape:
        raise ValueError(
            f"Shape mismatch: target={tuple(target.shape)}, prediction={tuple(prediction.shape)}, "
            f"m_target={tuple(m_target.shape)}."
        )
    if target.shape[-1] != CANONICAL_TARGET_COUNT:
        raise ValueError(
            f"Denoising loss applies strictly to {CANONICAL_TARGET_COUNT} target pollutants, "
            f"got trailing dim {target.shape[-1]}."
        )
    mask_bool = m_target.to(device=prediction.device) > 0
    valid_count = int(mask_bool.sum().item())
    if valid_count == 0:
        return prediction.sum() * 0.0
    safe_target = torch.where(mask_bool, target.to(device=prediction.device, dtype=prediction.dtype), prediction.detach())
    sq_err = (prediction - safe_target) ** 2
    masked_sum = torch.where(mask_bool, sq_err, torch.zeros_like(sq_err)).sum()
    return masked_sum / float(valid_count)


def compute_physical_nonnegativity_loss_spec(
    x_hat_0_normalized: torch.Tensor,
    mean_5: Union[Sequence[float], np.ndarray, torch.Tensor],
    std_5: Union[Sequence[float], np.ndarray, torch.Tensor],
    *,
    eligibility_mask: Optional[torch.Tensor] = None,
    scale_by_std: bool = False,
) -> torch.Tensor:
    """Differentiable physical-unit non-negativity specification `mean(ReLU(-x_physical)^2)`.

    Applies ONLY after converting clean-sample normalized pollutant predictions `x_hat_0_normalized`
    into physical concentrations (`ug/m3`) via `x_physical = x_hat_0_normalized * std_5 + mean_5`.
    Valid below-mean positive concentrations (`-mean/std <= x_norm < 0`) incur exact zero penalty.
    """
    x_phys = inverse_zscore_pollutants_torch(x_hat_0_normalized, mean_5, std_5)
    violation = F.relu(-x_phys)
    if scale_by_std:
        sigma = torch.as_tensor(std_5, dtype=x_phys.dtype, device=x_phys.device)
        violation = violation / sigma
    sq_violation = violation ** 2

    if eligibility_mask is None:
        return sq_violation.mean()

    if eligibility_mask.shape != x_phys.shape:
        raise ValueError(
            f"eligibility_mask shape {tuple(eligibility_mask.shape)} != prediction shape {tuple(x_phys.shape)}."
        )
    mask_bool = eligibility_mask.to(device=x_phys.device) > 0
    count = int(mask_bool.sum().item())
    if count == 0:
        return x_hat_0_normalized.sum() * 0.0
    return torch.where(mask_bool, sq_violation, torch.zeros_like(sq_violation)).sum() / float(count)


# ==============================================================================
# 6. MACHINE-READABLE ARCHITECTURE CONTRACT BUILDER & VALIDATOR (STEPS B & H)
# ==============================================================================


def build_hk_architecture_contract(
    *,
    dataset_contract_path: Optional[Path] = None,
    context_contract_path: Optional[Path] = None,
    spatial_contract_path: Optional[Path] = None,
    normalization_stats_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Generate and persist `configs/hk_architecture_contract_v1.json`."""
    ds_file = Path(dataset_contract_path) if dataset_contract_path is not None else DEFAULT_DATASET_CONTRACT_PATH
    ctx_file = Path(context_contract_path) if context_contract_path is not None else DEFAULT_CONTEXT_CONTRACT_PATH
    sp_file = Path(spatial_contract_path) if spatial_contract_path is not None else DEFAULT_SPATIAL_CONTRACT_PATH
    nm_file = Path(normalization_stats_path) if normalization_stats_path is not None else DEFAULT_NORMALIZATION_ARTIFACT_PATH

    for req_file in (ds_file, ctx_file, sp_file, nm_file):
        if not req_file.exists():
            raise FileNotFoundError(f"Required upstream contract artifact missing: {req_file}")

    ds_json = json.loads(ds_file.read_text(encoding="utf-8"))
    ctx_json = json.loads(ctx_file.read_text(encoding="utf-8"))

    def _rel(p: Path) -> str:
        return str(p.relative_to(PROJECT_ROOT)) if p.is_relative_to(PROJECT_ROOT) else str(p)

    dim_default = EmbeddingDimensionSpec()

    contract: Dict[str, Any] = {
        "contract_name": ARCHITECTURE_CONTRACT_NAME,
        "contract_version": ARCHITECTURE_CONTRACT_VERSION,
        "phase_established": "Phase 4B-R.6",
        "overall_system_status": "SPECIFICATION_AND_DATA_INFRASTRUCTURE_READY_MODELS_UNIMPLEMENTED",
        "primary_research_domain": "Hong Kong EPD 16-Station Spatial-Temporal Air Pollution Imputation",
        "historical_reference_domains_excluded": ["Delhi CPCB", "Beijing Aotizhongxin"],
        "referenced_contracts": {
            "dataset_contract": {
                "path": _rel(ds_file),
                "version": ds_json["contract_version"],
                "sha256": _sha256_file(ds_file),
                "default_configuration": ds_json["default_configuration"],
            },
            "context_contract": {
                "path": _rel(ctx_file),
                "schema_version": ctx_json["context_schema_version"],
                "template_version": ctx_json["serialization_template_version"],
                "sha256": _sha256_file(ctx_file),
            },
            "spatial_contract": {
                "path": _rel(sp_file),
                "sha256": _sha256_file(sp_file),
            },
            "normalization_stats": {
                "path": _rel(nm_file),
                "sha256": _sha256_file(nm_file),
            },
        },
        "component_registry": {
            "hk_dataset_loader": {
                "status": "implemented_and_verified",
                "module": "src/dataset/hk_dataset.py::HongKongSpatialTemporalDataset",
                "responsibility": "Assemble synchronized [16, 24, C] numerical observations, masks, and [16, 24, 5] physical targets.",
            },
            "numerical_observation_preparation": {
                "status": "implemented_and_verified",
                "module": "src/dataset/normalization.py::FeatureNormalizer",
                "responsibility": "Zero-leakage train-only Z-score/log1p/min_max/robust scaling and leak-free to_model_inputs() filtering.",
            },
            "natural_and_artificial_missingness_handling": {
                "status": "implemented_and_verified",
                "module": "src/architecture/contract.py::compute_canonical_masks",
                "responsibility": "Enforce M_observed = M_natural AND NOT M_hide and M_target = M_natural AND M_hide AND target_selector.",
            },
            "spatial_metadata": {
                "status": "implemented_and_verified",
                "module": "src/dataset/spatial.py::HongKongSpatialContract",
                "responsibility": "Provide verified 16-station coordinates, types, and symmetric [16, 16] Haversine distance matrix.",
            },
            "traditional_baseline_models": {
                "status": "planned",
                "target_phase": "Phase 4C-0",
                "module": "src/models/ (unimplemented)",
                "responsibility": "Mean, 1D Linear Interpolation, Spatial IDW/KNN, MLP, and BRITS baselines on HK Dataset v1.0.",
            },
            "ctdi_spatial_temporal_architecture": {
                "status": "planned",
                "target_phase": "Phase 4C-0",
                "module": "src/models/ (unimplemented)",
                "responsibility": "16-station Hong Kong spatial-temporal CNN-Transformer baseline benchmark.",
            },
            "numerical_conditioning_encoder": {
                "status": "planned",
                "target_phase": "Phase 4C-1",
                "module": "src/models/ (unimplemented)",
                "responsibility": "Encode masked numerical observations [B, 16, 24, C], M_observed [B, 16, 24, C], and diffusion step k.",
            },
            "semantic_context_builder": {
                "status": "implemented_and_verified",
                "module": "src/context/context_builder.py::EnvironmentalContextBuilder",
                "responsibility": "Extract deterministic, configuration-aware, leak-free atmospheric narratives from model-visible physical inputs.",
            },
            "pretrained_slm_backbone": {
                "status": "implemented_unverified",
                "target_phase": "Phase 4C-2",
                "module": "src/context/slm_encoder.py::HuggingFaceSLMContextEncoder",
                "responsibility": "Frozen causal SLM contextual representation encoder (local_files_only=True; no local weights present yet).",
            },
            "semantic_projection_adapter": {
                "status": "planned",
                "target_phase": "Phase 4C-2",
                "module": "src/context/slm_encoder.py (untrained test head present; end-to-end training planned)",
                "responsibility": "Trainable Linear + LayerNorm / AdaLN adapter mapping frozen z_raw [B, 16, d_slm] -> z_context [B, 16, d_context].",
            },
            "conditional_diffusion_architecture": {
                "status": "planned",
                "target_phase": "Phase 4C-1 / Phase 4C-2",
                "module": "src/models/ (unimplemented)",
                "responsibility": "Spatial graph prior + 24h temporal Transformer denoiser predicting 5 target pollutants [B, 16, 24, 5].",
            },
            "physical_output_constraints": {
                "status": "planned",
                "target_phase": "Phase 4C-1 / Phase 4C-2",
                "module": "src/architecture/contract.py (specification validated on synthetic fixtures)",
                "responsibility": "Differentiable physical-space non-negativity penalty after inverse Z-score; photochemical penalty disabled by default.",
            },
            "evaluation_infrastructure": {
                "status": "planned",
                "target_phase": "Phase 4C-0",
                "module": "src/evaluation/metrics.py (NotImplementedError placeholder)",
                "responsibility": "Physical-unit MAE, RMSE, MRE, CRPS, PICP_95, MPIW_95 strictly over M_target == 1.",
            },
            "experimental_provenance": {
                "status": "implemented_and_verified",
                "module": "src/dataset/contract.py, src/context/contract.py, src/architecture/contract.py",
                "responsibility": "SHA-256 artifact chain, fixed benchmark seeds [42, 123, 2026], and visible-value-bound context cache keys.",
            },
            "backend_and_visualization_application": {
                "status": "implemented_and_verified",
                "module": "api.py, frontend/src/",
                "responsibility": "Serve verified HK dataset/station/window/spatial/context exploration and explicitly gate unimplemented Phase 4C inference.",
            },
        },
        "embedding_and_conditioning_dimensions": {
            "terminology": {
                "d_slm": "Native pretrained language-model hidden size (determined from trusted model config; e.g. 896 reported for Qwen/Qwen2.5-0.5B, unverified locally).",
                "d_context": "Projected semantic context embedding dimension (provisional engineering default 128; 512 retained as experimental alternative).",
                "d_model": "Diffusion denoiser internal spatial-temporal hidden dimension.",
                "d_head": "Per-head attention dimension (d_model // n_heads).",
                "d_num_context": "Low-level numerical observation + mask + diffusion-step conditioning embedding dimension.",
                "d_cond": "Final fused conditioning vector dimension consumed by modulation heads.",
            },
            "provisional_defaults": dim_default.to_dict(),
            "experimental_d_context_alternatives": list(EXPERIMENTAL_D_CONTEXT_ALTERNATIVES),
            "native_passthrough_supported": True,
            "is_scientifically_validated_optimal": False,
            "projection_ownership": {
                "slm_backbone": "frozen_requires_grad_false_under_torch_no_grad",
                "native_pooled_embedding": "detached_float32_tensor_cacheable_without_backbone_gradients",
                "semantic_projection_adapter": "trainable_with_imputation_model_in_phase_4c2_currently_untrained_deterministic_test_init",
                "gradient_flow": "L_total -> denoiser (theta_diff) -> conditioning/projection adapter (phi_proj) -> stops at detached z_raw.",
            },
        },
        "spatial_conditioning_contract": {
            "primary_provisional_granularity": PROVISIONAL_DEFAULT_GRANULARITY,
            "primary_shape": ["B", CANONICAL_STATION_COUNT, "D_context"],
            "experimental_alternatives": {
                "regional": {
                    "status": "optional_experimental_alternative",
                    "shape": ["B", "D_context"],
                    "rule": "Must never be silently broadcast and labelled station_level.",
                },
                "hierarchical_station_plus_regional": {
                    "status": "optional_experimental_alternative",
                    "shape": {
                        "station": ["B", CANONICAL_STATION_COUNT, "D_context"],
                        "regional": ["B", "D_context"],
                    },
                    "rule": "Optional Phase 4C-2 ablation only after simpler station and regional interfaces are evaluated.",
                },
            },
            "future_fusion_mechanisms": {
                "adaln_film_primary": {
                    "status": "planned",
                    "conditioning_input": "c_{b,s} = W_ctx z_{station,b,s} + e_{k,b} in [B, 16, d_cond]",
                    "temporal_broadcast": "[B, 16, d_cond] -> [B, 16, 1, d_model] modulating H in [B, 16, 24, d_model]",
                },
                "cross_attention_alternative": {
                    "status": "optional_experimental_alternative",
                    "conditioning_input": "Token states H_slm in [B, 16, L, d_slm]",
                    "station_association": "Per-station temporal queries [B, 24, d_model] attend to station-matched token keys/values [B, L, d_model].",
                },
                "concatenation_projection_alternative": {
                    "status": "optional_experimental_alternative",
                    "temporal_broadcast": "z_station[:, :, None, :].expand(B, 16, 24, D_context) concatenated along channel axis before 1x1 projection.",
                },
            },
        },
        "canonical_tensors": {
            "x_observed": {
                "shape": ["B", 16, 24, "C"],
                "axes": ["batch", "station", "hour", "feature"],
                "dtype": "torch.float32",
                "representation": "normalized (z_score default; unobserved cells set to 0.0 via torch.where)",
                "channels_by_config": {"hk-a": 5, "hk-b": 11, "hk-c": 13, "hk-c-local-mask-v1": 13},
                "default_config": DEFAULT_CONFIGURATION_ID,
                "producer": "HongKongSpatialTemporalDataset / to_model_inputs",
                "consumer": "Baseline / CTDI / Diffusion numerical encoder",
                "requires_grad": False,
            },
            "model_observation_mask": {
                "symbol": "M_observed",
                "shape": ["B", 16, 24, "C"],
                "axes": ["batch", "station", "hour", "feature"],
                "dtype": "torch.float32 or torch.uint8",
                "semantics": "1 = genuinely observed and visible to model; 0 = naturally missing or artificially hidden",
                "requires_grad": False,
            },
            "target_physical": {
                "shape": ["B", 16, 24, 5],
                "axes": ["batch", "station", "hour", "target_pollutant"],
                "dtype": "torch.float32",
                "representation": "physical concentration units (ug/m3); NaN where M_natural == 0",
                "feature_ordering": list(CANONICAL_TARGET_POLLUTANTS),
                "producer": "HongKongSpatialTemporalDataset (excluded from to_model_inputs)",
                "consumer": "Supervised training loss & Phase 4C-0 evaluation harness only",
                "requires_grad": False,
            },
            "evaluation_mask": {
                "symbol": "M_target",
                "shape": ["B", 16, 24, 5],
                "axes": ["batch", "station", "hour", "target_pollutant"],
                "dtype": "torch.float32 or torch.uint8",
                "semantics": "1 = M_natural AND M_hide on 5 target pollutants; 0 = observed or naturally missing",
                "requires_grad": False,
            },
            "distance_matrix": {
                "shape": [16, 16],
                "axes": ["station_i", "station_j"],
                "dtype": "torch.float32",
                "representation": "Haversine geographic distance in km",
                "requires_grad": False,
            },
            "station_ids": {
                "shape": ["B", 16],
                "axes": ["batch", "station"],
                "dtype": "torch.int64",
                "ordering": [66, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83],
                "requires_grad": False,
            },
            "z_raw_slm": {
                "shape_station": ["B", 16, "d_slm"],
                "shape_regional": ["B", "d_slm"],
                "dtype": "torch.float32",
                "representation": "Attention-mask-pooled frozen SLM hidden state",
                "requires_grad": False,
            },
            "z_context": {
                "shape_station": ["B", 16, "D_context"],
                "shape_regional": ["B", "D_context"],
                "dtype": "torch.float32",
                "representation": "Projected & LayerNorm semantic conditioning embedding",
                "requires_grad": True,
            },
            "diffusion_noisy_state_and_noise_prediction": {
                "symbols": ["x_k", "epsilon", "epsilon_hat"],
                "shape": ["B", 16, 24, 5],
                "axes": ["batch", "station", "hour", "target_pollutant"],
                "dtype": "torch.float32",
                "representation": "Normalized 5-pollutant state/noise (auxiliary meteorology & traffic excluded from diffusion target state)",
                "requires_grad_on_prediction": True,
            },
            "imputation_predictions": {
                "symbols": ["x_hat_physical", "x_hat_ensemble"],
                "shape_point": ["B", 16, 24, 5],
                "shape_ensemble": ["N_samples", "B", 16, 24, 5],
                "dtype": "torch.float32",
                "representation": "Physical concentration units (ug/m3) on 5 criteria pollutants; observed values preserved at M_observed == 1",
                "requires_grad": False,
            },
        },
        "mask_semantics": {
            "M_natural": "1 = valid finite source measurement exists; 0 = naturally missing in source dataset",
            "M_hide": "1 = controlled artificial hiding indicator; 0 = not artificially hidden",
            "M_observed": "M_natural AND NOT M_hide (shape [B, 16, 24, C])",
            "M_target": "M_natural AND M_hide AND target_channel_selector (shape [B, 16, 24, 5])",
            "M_inference_needed": "(NOT M_observed)[..., :5] (all unobserved pollutant positions requiring deployment imputation)",
            "legacy_1_minus_M_eval_resolution": "Deprecated in active specs; if legacy M_eval (1=kept) is encountered, convert via convert_legacy_eval_mask() intersecting with M_natural.",
        },
        "loss_and_constraint_specification": {
            "primary_denoising_objective": {
                "candidate_parameterizations": ["epsilon_prediction_ddpm_csdi", "x0_clean_prediction", "v_prediction"],
                "recommended_starting_point": "epsilon_prediction_ddpm_csdi_with_x0_ablation_option",
                "supervised_mask": "M_target == 1 strictly on 5 target pollutants [B, 16, 24, 5]",
                "empty_mask_policy": "Return differentiable 0.0 (never divide by 0)",
                "training_space": "Z-score normalized target space (train-split statistics)",
                "evaluation_space": "Physical concentration units (ug/m3) primary; normalized secondary",
            },
            "physical_nonnegativity_regularizer": {
                "status": "supported_after_inverse_normalization",
                "historical_defect_corrected": "ReLU(-x_hat_0_norm)^2 penalized valid below-mean positive concentrations.",
                "corrected_formula": "x_phys = x_hat_0_norm * sigma_train + mu_train; L_nonneg = mean_{M_elig}(ReLU(-x_phys)^2)",
                "differentiability_requirement": "Must execute strictly in PyTorch autograd without NumPy conversions; if derived from epsilon_hat via Tweedie x_hat_0, require SNR weighting or low-noise step gating.",
            },
            "photochemical_no2_o3_regularizer": {
                "classification": "heuristic_experimental_disabled_by_default",
                "scientific_status": "unsupported_as_universal_constraint_requires_investigation",
                "enabled_by_default": False,
                "default_weight_lambda_photo": 0.0,
                "empirical_evidence_hk_train": {
                    "evaluated_midnight_windows_08_to_17_hkt": 12026,
                    "mean_pearson_r": -0.403,
                    "fraction_exceeding_minus_0_3_threshold": 0.358,
                    "fraction_strictly_positive_r": 0.223,
                    "mong_kok_roadside_fraction_exceeding_minus_0_3": 0.523,
                    "autumn_regional_transport_fraction_exceeding_minus_0_3": 0.448,
                },
            },
        },
        "experimental_matrix": {
            "roadmap_alignment": {
                "Phase_4C_0": ["E1_statistical_baselines", "E2_conventional_ml_dl_baselines", "E3_hk_ctdi_reproduction"],
                "Phase_4C_1": ["E4_unconditioned_diffusion", "E5_numerical_context_diffusion", "E10_feature_config_abc"],
                "Phase_4C_2": [
                    "E6_structured_non_lm_context_diffusion",
                    "E7_real_pretrained_slm_diffusion",
                    "E8_station_vs_regional_granularity",
                    "E9_embedding_dim_128_vs_512",
                ],
            },
            "comparison_families": [
                {"id": "E1", "name": "Traditional statistical baselines", "models": ["MeanImputer", "LinearInterpolation1D", "SpatialIDW"]},
                {"id": "E2", "name": "Conventional ML / sequence baselines", "models": ["SpatialKNNImputer", "MLPImputer", "BRITS"]},
                {"id": "E3", "name": "Hong Kong CTDI spatial-temporal baseline", "models": ["HK_CTDI_SpatialTemporalTransformer"]},
                {"id": "E4", "name": "Diffusion without semantic conditioning", "models": ["Diffusion_Unconditioned_PollutantsOnly"]},
                {"id": "E5", "name": "Diffusion with conventional numerical context", "models": ["Diffusion_NumericalCovariates_ConfigB"]},
                {"id": "E6", "name": "Diffusion with structured context (no pretrained LM)", "models": ["Diffusion_SummaryVector_SmallMLP"]},
                {"id": "E7", "name": "Diffusion with real pretrained SLM semantic conditioning", "models": ["Diffusion_PretrainedSLM_AdaLN"]},
                {"id": "E8", "name": "Spatial conditioning granularity ablation", "models": ["Station_16xD", "Regional_1xD", "Hierarchical_StationPlusRegional"]},
                {"id": "E9", "name": "Semantic projection dimension ablation", "models": ["d_context_128", "d_context_512", "native_d_slm"]},
                {"id": "E10", "name": "Feature configuration A/B/C & coverage ablation", "models": ["hk-a (5ch)", "hk-b (11ch default)", "hk-c (13ch proxy)", "hk-c-local-mask-v1"]},
            ],
            "mandatory_scientific_controls": [
                "random_frozen_embedding_control",
                "shuffled_semantic_context_control",
                "parameter_matched_mlp_context_encoder_control",
                "mock_encoder_prohibited_as_scientific_evidence",
            ],
            "invariance_requirements": {
                "splits": ["train (294,160)", "val (62,608)", "test (62,224)"],
                "benchmark_scenarios": 12,
                "random_seeds": [42, 123, 2026],
                "target_pollutants": list(CANONICAL_TARGET_POLLUTANTS),
                "primary_evaluation_units": "ug/m3",
            },
        },
    }

    out = Path(output_path) if output_path is not None else DEFAULT_ARCHITECTURE_CONTRACT_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(contract, indent=2) + "\n", encoding="utf-8")
    return contract


def load_hk_architecture_contract(contract_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load `configs/hk_architecture_contract_v1.json`."""
    p = Path(contract_path) if contract_path is not None else DEFAULT_ARCHITECTURE_CONTRACT_PATH
    if not p.exists():
        raise FileNotFoundError(
            f"HK architecture contract not found: {p}. Run build_hk_architecture_contract() first."
        )
    return json.loads(p.read_text(encoding="utf-8"))


def validate_hk_architecture_contract(
    contract_path: Optional[Path] = None,
    *,
    project_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate structure, referenced contract SHA-256 checksums, component statuses, and invariants."""
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    contract = load_hk_architecture_contract(contract_path=contract_path)

    if contract.get("contract_name") != ARCHITECTURE_CONTRACT_NAME:
        raise ValueError(f"Unexpected contract_name: {contract.get('contract_name')!r}")

    # Verify all 4 referenced contract SHA-256 digests
    refs = contract["referenced_contracts"]
    for ref_name in ("dataset_contract", "context_contract", "spatial_contract", "normalization_stats"):
        ref_entry = refs[ref_name]
        ref_path = Path(ref_entry["path"])
        if not ref_path.is_absolute():
            ref_path = root / ref_path
        if not ref_path.exists():
            raise FileNotFoundError(f"Referenced contract '{ref_name}' missing at {ref_path}")
        actual_sha = _sha256_file(ref_path)
        if actual_sha != ref_entry["sha256"]:
            raise ValueError(
                f"SHA-256 mismatch for '{ref_name}' ({ref_path}): "
                f"actual {actual_sha} != recorded {ref_entry['sha256']}"
            )

    if refs["dataset_contract"]["default_configuration"] != "hk-b":
        raise ValueError("Default dataset configuration in architecture contract must be 'hk-b'.")

    # Validate component statuses
    comp_reg = contract["component_registry"]
    if len(comp_reg) < 15:
        raise ValueError(f"Expected >= 15 components in component_registry, got {len(comp_reg)}.")
    for c_name, c_spec in comp_reg.items():
        st = c_spec.get("status")
        if st not in COMPONENT_STATUS_VALUES:
            raise ValueError(f"Invalid status '{st}' for component '{c_name}'.")

    # Validate provisional defaults & photochemical disablement
    dims = contract["embedding_and_conditioning_dimensions"]
    if dims["provisional_defaults"]["d_context"] != PROVISIONAL_DEFAULT_D_CONTEXT:
        raise ValueError("Provisional default d_context must be 128.")
    if 512 not in dims["experimental_d_context_alternatives"]:
        raise ValueError("512 must be retained in experimental_d_context_alternatives.")
    if dims["is_scientifically_validated_optimal"] is not False:
        raise ValueError("is_scientifically_validated_optimal must remain False.")

    photo = contract["loss_and_constraint_specification"]["photochemical_no2_o3_regularizer"]
    if photo["enabled_by_default"] is not False or photo["default_weight_lambda_photo"] != 0.0:
        raise ValueError("Unsupported universal photochemical regularizer must be disabled by default.")

    target_order = contract["canonical_tensors"]["target_physical"]["feature_ordering"]
    if tuple(target_order) != CANONICAL_TARGET_POLLUTANTS:
        raise ValueError(f"Invalid target pollutant ordering: {target_order}")

    return {
        "valid": True,
        "contract_version": contract["contract_version"],
        "component_count": len(comp_reg),
        "default_configuration": refs["dataset_contract"]["default_configuration"],
        "provisional_d_context": dims["provisional_defaults"]["d_context"],
        "primary_granularity": contract["spatial_conditioning_contract"]["primary_provisional_granularity"],
    }
