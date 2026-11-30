"""Environmental and spatial-temporal semantic context construction & SLM encoder module.

Provides:
- contract: Canonical context schema, safe HK dataset adapter, thresholds & provenance contract.
- context_features: Circular wind statistics, Asia/Hong_Kong temporal/seasonal extraction,
  physical-unit descriptors, non-exclusive missingness analysis, and feature extraction.
- context_serializer: Deterministic versioned serialization (narrative, key-value, JSON).
- context_builder / builder: EnvironmentalContextBuilder orchestrator & counterfactual verifier.
- slm_encoder: BaseSLMContextEncoder, MockSLMContextEncoder, HuggingFaceSLMContextEncoder,
  SLMEncodingOutput, and create_slm_encoder.
"""

from src.context.contract import (
    ALLOWED_REPRESENTATIONS,
    CANONICAL_TIMEZONE,
    CONTEXT_CONTRACT_NAME,
    CONTEXT_EXTRACTOR_VERSION,
    CONTEXT_SCHEMA_VERSION,
    CONTEXT_TEMPLATE_VERSION,
    DEFAULT_CONTEXT_CONTRACT_PATH,
    DEFAULT_METEOROLOGICAL_THRESHOLDS,
    FORBIDDEN_REPRESENTATIONS,
    MeteorologicalThresholds,
    SafeSynchronizedContextInput,
    SafeWindowContextInput,
    adapt_hk_dataset_sample,
    build_hk_context_contract,
    compute_context_cache_key,
    load_hk_context_contract,
    resolve_model_visible_physical_array,
    validate_hk_context_contract,
)
from src.context.context_features import (
    CHANNEL_NAMES,
    POLLUTANT_INDICES,
    MET_INDICES,
    TRAFFIC_INDICES,
    compute_circular_wind_stats,
    describe_temperature,
    describe_humidity,
    describe_rainfall,
    describe_wind,
    describe_traffic,
    describe_missingness,
    extract_synchronized_sample_context,
    extract_temporal_context,
    extract_window_features,
)
from src.context.context_serializer import (
    serialize_to_narrative,
    serialize_to_key_value,
    serialize_to_json,
    serialize_context,
    serialize_regional_summary,
    serialize_synchronized_context,
)
from src.context.context_builder import (
    ContextEncodingBundle,
    EnvironmentalContextBuilder,
    build_environmental_context,
)
from src.context.slm_encoder import (
    KNOWN_SLM_HIDDEN_DIMS,
    BaseSLMContextEncoder,
    MockSLMContextEncoder,
    HuggingFaceSLMContextEncoder,
    SLMEncodingOutput,
    create_slm_encoder,
)

__all__ = [
    "ALLOWED_REPRESENTATIONS",
    "FORBIDDEN_REPRESENTATIONS",
    "CANONICAL_TIMEZONE",
    "CONTEXT_CONTRACT_NAME",
    "CONTEXT_SCHEMA_VERSION",
    "CONTEXT_TEMPLATE_VERSION",
    "CONTEXT_EXTRACTOR_VERSION",
    "DEFAULT_CONTEXT_CONTRACT_PATH",
    "DEFAULT_METEOROLOGICAL_THRESHOLDS",
    "MeteorologicalThresholds",
    "SafeWindowContextInput",
    "SafeSynchronizedContextInput",
    "resolve_model_visible_physical_array",
    "adapt_hk_dataset_sample",
    "compute_context_cache_key",
    "build_hk_context_contract",
    "load_hk_context_contract",
    "validate_hk_context_contract",
    "CHANNEL_NAMES",
    "POLLUTANT_INDICES",
    "MET_INDICES",
    "TRAFFIC_INDICES",
    "compute_circular_wind_stats",
    "extract_temporal_context",
    "describe_temperature",
    "describe_humidity",
    "describe_rainfall",
    "describe_wind",
    "describe_traffic",
    "describe_missingness",
    "extract_window_features",
    "extract_synchronized_sample_context",
    "serialize_to_narrative",
    "serialize_to_key_value",
    "serialize_to_json",
    "serialize_context",
    "serialize_synchronized_context",
    "serialize_regional_summary",
    "ContextEncodingBundle",
    "EnvironmentalContextBuilder",
    "build_environmental_context",
    "KNOWN_SLM_HIDDEN_DIMS",
    "SLMEncodingOutput",
    "BaseSLMContextEncoder",
    "MockSLMContextEncoder",
    "HuggingFaceSLMContextEncoder",
    "create_slm_encoder",
]
