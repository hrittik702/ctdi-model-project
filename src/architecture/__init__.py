"""Authoritative Hong Kong spatial-temporal imputation architecture contracts and validators.

Provides specification-level contracts, tensor/mask validators, and differentiable physical-unit
loss specification helpers for Phase 4B-R.6 without prematurely implementing Phase 4C models.
"""

from src.architecture.contract import (
    ARCHITECTURE_CONTRACT_NAME,
    ARCHITECTURE_CONTRACT_VERSION,
    CANONICAL_STATION_COUNT,
    CANONICAL_TARGET_POLLUTANTS,
    CANONICAL_WINDOW_HOURS,
    DEFAULT_ARCHITECTURE_CONTRACT_PATH,
    EXPERIMENTAL_D_CONTEXT_ALTERNATIVES,
    PROVISIONAL_DEFAULT_D_CONTEXT,
    PROVISIONAL_DEFAULT_GRANULARITY,
    CanonicalMaskBundle,
    EmbeddingDimensionSpec,
    build_hk_architecture_contract,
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

__all__ = [
    "ARCHITECTURE_CONTRACT_NAME",
    "ARCHITECTURE_CONTRACT_VERSION",
    "CANONICAL_STATION_COUNT",
    "CANONICAL_TARGET_POLLUTANTS",
    "CANONICAL_WINDOW_HOURS",
    "DEFAULT_ARCHITECTURE_CONTRACT_PATH",
    "EXPERIMENTAL_D_CONTEXT_ALTERNATIVES",
    "PROVISIONAL_DEFAULT_D_CONTEXT",
    "PROVISIONAL_DEFAULT_GRANULARITY",
    "CanonicalMaskBundle",
    "EmbeddingDimensionSpec",
    "build_hk_architecture_contract",
    "compute_canonical_masks",
    "compute_masked_denoising_loss_spec",
    "compute_physical_nonnegativity_loss_spec",
    "convert_legacy_eval_mask",
    "inverse_zscore_pollutants_torch",
    "load_hk_architecture_contract",
    "prepare_safe_observed_input_torch",
    "validate_canonical_tensor_batch",
    "validate_conditioning_granularity",
    "validate_hk_architecture_contract",
    "validate_mask_contract",
]
