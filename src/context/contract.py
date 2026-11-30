"""Canonical data contract, safe dataset adapter, and provenance schema for HK context generation.

Implements Steps B, G, H, J, and L of Phase 4B-R.5:
- Distinguishes physical representations (`model_visible_physical`, `transformed_physical`,
  `normalized`) and strictly rejects evaluation ground truth (`target_physical`).
- Adapts synchronized `[16, 24, C]` and batched `[B, 16, 24, C]` samples from
  `HongKongSpatialTemporalDataset` (or `to_model_inputs`) without ever reading
  `target_physical`, `evaluation_mask`, or `benchmark_scenario`.
- Enforces configuration boundaries (`hk-a`, `hk-b` default, `hk-c`, `hk-c-local-mask-v1`).
- Persists and validates the machine-readable context contract `configs/hk_context_contract_v1.json`
  and collision-resistant cache keys that incorporate mask digests.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from src.dataset.configurations import (
    DEFAULT_CONFIGURATION_ID,
    EXPECTED_SOURCE_UNITS,
    FeatureConfiguration,
    resolve_configuration,
)
from src.dataset.contract import DEFAULT_DATASET_CONTRACT_PATH
from src.dataset.normalization import (
    DEFAULT_NORMALIZATION_ARTIFACT_PATH,
    FeatureNormalizer,
    load_configuration_normalizer,
)
from src.dataset.spatial import (
    DEFAULT_SPATIAL_CONTRACT_PATH,
    HongKongSpatialContract,
    build_spatial_contract,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONTEXT_CONTRACT_PATH = PROJECT_ROOT / "configs" / "hk_context_contract_v1.json"

CONTEXT_CONTRACT_NAME = "HongKongSemanticContextContract"
CONTEXT_SCHEMA_VERSION = "2.1.0"
CONTEXT_TEMPLATE_VERSION = "hk-semantic-v2.1"
CONTEXT_EXTRACTOR_VERSION = "2.1.0"
CANONICAL_TIMEZONE = "Asia/Hong_Kong"

ALLOWED_REPRESENTATIONS = (
    "model_visible_physical",
    "transformed_physical",
    "normalized",
)
FORBIDDEN_REPRESENTATIONS = (
    "target_physical",
    "evaluation_ground_truth",
    "unmasked_ground_truth",
    "original_uncorrected_raw",
)
SUPPORTED_NORMALIZATION_MODES = ("z_score", "log1p", "min_max", "robust")
SUPPORTED_GRANULARITIES = (
    "station_window",
    "synchronized_station",
    "synchronized_regional",
)


def _to_numpy(arr: Any, *, dtype: Any = None) -> np.ndarray:
    if hasattr(arr, "detach") and hasattr(arr, "cpu"):
        out = arr.detach().cpu().numpy()
    else:
        out = np.asarray(arr)
    return out.astype(dtype, copy=True) if dtype is not None else np.array(out, copy=True)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class MeteorologicalThresholds:
    """Explicit physical-unit thresholds for context descriptors (Step E).

    Provenance distinction:
    - Statutory HKO warning bounds: cold_c (<=12.0 degC), very_hot_c (>=33.0 degC),
      rain_amber_mm_h (>=30.0 mm/h), strong_wind_ms (>=10.8 m/s Beaufort 6 / Signal 3),
      gale_wind_ms (>=13.9 m/s Beaufort 7+ / Signal 8).
    - Bioclimatic / empirical heuristics: intermediate comfort bins for temperature,
      humidity, corridor traffic speed/congestion, and directional concentration R_min.
    """

    intensely_cold_c: float = 8.0
    cold_c: float = 12.0
    cool_c: float = 18.0
    mild_c: float = 24.0
    warm_c: float = 28.0
    hot_c: float = 33.0

    very_dry_rh_pct: float = 40.0
    dry_rh_pct: float = 60.0
    comfortable_rh_pct: float = 80.0
    humid_rh_pct: float = 90.0

    measurable_rain_mm: float = 0.1
    moderate_rain_hourly_mm: float = 5.0
    moderate_rain_total_mm: float = 10.0
    heavy_rain_hourly_mm: float = 15.0
    heavy_rain_total_mm: float = 30.0
    torrential_rain_hourly_mm: float = 30.0
    torrential_rain_total_mm: float = 70.0

    calm_direction_cutoff_ms: float = 0.5
    calm_wind_ms: float = 1.5
    light_breeze_ms: float = 3.4
    moderate_breeze_ms: float = 8.0
    fresh_wind_ms: float = 10.8
    strong_wind_ms: float = 13.9
    min_directional_resultant_length: float = 0.25

    heavy_traffic_speed_kmh: float = 40.0
    moderate_traffic_speed_kmh: float = 60.0
    low_congestion_index: float = 0.10
    moderate_congestion_index: float = 0.25

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


DEFAULT_METEOROLOGICAL_THRESHOLDS = MeteorologicalThresholds()


# Physical sanity envelopes used strictly on finite physical observations (never to guess normalization)
PHYSICAL_PLAUSIBILITY_BOUNDS: Dict[str, Tuple[float, float]] = {
    "pm25": (0.0, 2000.0),
    "pm10": (0.0, 3000.0),
    "no2": (0.0, 2000.0),
    "so2": (0.0, 2000.0),
    "o3": (0.0, 2000.0),
    "pressure": (850.0, 1085.0),
    "relative_humidity": (0.0, 105.0),
    "temperature": (-45.0, 60.0),
    "rainfall": (0.0, 1000.0),
    "wind_direction": (0.0, 360.0),
    "wind_speed": (0.0, 100.0),
    "traffic_speed": (0.0, 200.0),
    "traffic_congestion": (0.0, 1.0),
}


def validate_physical_units_and_bounds(
    x_physical: np.ndarray,
    feature_names: Sequence[str],
    physical_units: Mapping[str, str],
) -> None:
    """Validate explicit unit metadata and physical plausibility bounds on finite values."""
    if x_physical.shape[-1] != len(feature_names):
        raise ValueError(
            f"Tensor trailing channel count ({x_physical.shape[-1]}) != len(feature_names) ({len(feature_names)})."
        )

    for idx, ch in enumerate(feature_names):
        if ch not in EXPECTED_SOURCE_UNITS:
            raise ValueError(f"Unrecognized feature channel '{ch}'.")
        expected_unit = EXPECTED_SOURCE_UNITS[ch]
        actual_unit = physical_units.get(ch)
        if actual_unit != expected_unit:
            raise ValueError(
                f"Invalid physical unit metadata for '{ch}': got {actual_unit!r}, "
                f"expected canonical unit {expected_unit!r}."
            )

        if ch in PHYSICAL_PLAUSIBILITY_BOUNDS:
            lo, hi = PHYSICAL_PLAUSIBILITY_BOUNDS[ch]
            col = x_physical[..., idx]
            finite = col[np.isfinite(col)]
            if finite.size > 0:
                min_v = float(np.min(finite))
                max_v = float(np.max(finite))
                if min_v < lo - 1e-4 or max_v > hi + 1e-4:
                    raise ValueError(
                        f"Out-of-bounds physical values for channel '{ch}' ({expected_unit}): "
                        f"observed range [{min_v:.4f}, {max_v:.4f}] outside plausible [{lo}, {hi}]. "
                        "If passing normalized tensors, specify representation='normalized' and normalization_mode explicitly."
                    )


def resolve_model_visible_physical_array(
    data: Any,
    model_observation_mask: Any,
    *,
    config: FeatureConfiguration,
    representation: str = "model_visible_physical",
    normalization_mode: Optional[str] = None,
    normalizer: Optional[FeatureNormalizer] = None,
    physical_units: Optional[Mapping[str, str]] = None,
    stats_artifact_path: Optional[Path] = None,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, str]]:
    """Convert and validate observations into leak-free model-visible physical units.

    Any cell where `model_observation_mask == 0` is unconditionally overwritten with `np.nan`
    so hidden ground truth or normalized fill values (e.g. `0.0`) can never enter context extraction.
    """
    rep = str(representation).strip().lower()
    if rep in FORBIDDEN_REPRESENTATIONS:
        raise ValueError(
            f"Forbidden context input representation '{representation}': evaluation ground truth "
            "or unvalidated raw data must never enter context extraction."
        )
    if rep not in ALLOWED_REPRESENTATIONS:
        raise ValueError(
            f"Unsupported representation '{representation}'. Expected one of {ALLOWED_REPRESENTATIONS}."
        )

    arr = _to_numpy(data, dtype=np.float32)
    mask_raw = _to_numpy(model_observation_mask)
    if arr.shape != mask_raw.shape:
        raise ValueError(
            f"Data shape {arr.shape} does not match model_observation_mask shape {mask_raw.shape}."
        )
    if arr.shape[-1] != config.num_channels:
        raise ValueError(
            f"Configuration '{config.config_id}' expects {config.num_channels} channels "
            f"({list(config.feature_names)}), got shape {arr.shape}."
        )

    unique_mask = np.unique(mask_raw)
    if not np.all(np.isin(unique_mask, [0, 1])):
        raise ValueError(f"model_observation_mask must be binary in {{0, 1}}, got values {unique_mask.tolist()}")
    mask = mask_raw.astype(np.uint8, copy=True)

    resolved_units = (
        {str(k): str(v) for k, v in physical_units.items()}
        if physical_units is not None
        else {name: unit for name, unit in zip(config.feature_names, config.physical_units)}
    )

    if rep == "normalized":
        if normalization_mode is None:
            raise ValueError(
                "representation='normalized' requires explicit normalization_mode "
                f"in {SUPPORTED_NORMALIZATION_MODES}."
            )
        norm_mode = str(normalization_mode).strip().lower()
        if norm_mode not in SUPPORTED_NORMALIZATION_MODES:
            raise ValueError(
                f"Unsupported normalization_mode '{normalization_mode}'. Expected {SUPPORTED_NORMALIZATION_MODES}."
            )
        active_norm = (
            normalizer
            if normalizer is not None
            else load_configuration_normalizer(config.config_id, stats_artifact_path=stats_artifact_path)
        )
        # Denormalize (reversing log1p + expm1 on rainfall when norm_mode == 'log1p')
        # and IMMEDIATELY re-mask unobserved/hidden cells to NaN so fill_value (0.0) never becomes physical mean!
        phys = active_norm.denormalize(arr, mode=norm_mode, channels=list(config.feature_names))
        phys = np.where(mask == 1, phys, np.nan).astype(np.float32)
    else:
        # Both 'model_visible_physical' and 'transformed_physical' enforce hard mask wipe
        phys = np.where(mask == 1, arr, np.nan).astype(np.float32)

    # Also synchronize mask if natural NaNs existed inside mask==1 cells
    nan_where_obs = (mask == 1) & ~np.isfinite(phys)
    if np.any(nan_where_obs):
        raise ValueError(
            "Inconsistent context input: model_observation_mask == 1 at positions containing NaN/Inf."
        )

    validate_physical_units_and_bounds(phys, config.feature_names, resolved_units)
    return phys, mask, resolved_units


@dataclass(frozen=True)
class SafeWindowContextInput:
    """Validated single-station 24-hour model-visible physical context input."""

    x_physical_visible: np.ndarray          # (T, C) float32, NaN where model_observation_mask == 0
    model_observation_mask: np.ndarray      # (T, C) uint8 in {0, 1}
    feature_names: Tuple[str, ...]
    physical_units: Dict[str, str]
    config_id: str
    applied_transformations: Tuple[str, ...]
    station_id: int
    window_start: str
    window_end: Optional[str] = None
    station_metadata: Dict[str, Any] = field(default_factory=dict)
    source_representation: str = "model_visible_physical"


@dataclass(frozen=True)
class SafeSynchronizedContextInput:
    """Validated synchronized `[S, T, C]` or batched `[B, S, T, C]` context input."""

    x_physical_visible: np.ndarray          # (S, T, C) or (B, S, T, C) float32
    model_observation_mask: np.ndarray      # (S, T, C) or (B, S, T, C) uint8
    feature_names: Tuple[str, ...]
    physical_units: Dict[str, str]
    config_id: str
    applied_transformations: Tuple[str, ...]
    station_ids: Tuple[int, ...]            # length S
    window_starts: Tuple[str, ...]          # length 1 (unbatched) or B (batched)
    window_ends: Tuple[Optional[str], ...]
    station_metadata_by_id: Dict[int, Dict[str, Any]]
    is_batched: bool
    source_representation: str = "model_visible_physical"
    distance_matrix: Optional[np.ndarray] = None


def load_default_station_catalog(
    spatial_contract_path: Optional[Path] = None,
    raw_station_csv_path: Optional[Path] = None,
) -> Tuple[HongKongSpatialContract, Dict[int, Dict[str, Any]]]:
    """Load validated 16-station spatial contract and station metadata dictionary."""
    sc_path = Path(spatial_contract_path) if spatial_contract_path is not None else DEFAULT_SPATIAL_CONTRACT_PATH
    if sc_path.exists():
        sc = HongKongSpatialContract.from_json(sc_path)
    else:
        sc = build_spatial_contract(output_json_path=None)

    catalog: Dict[int, Dict[str, Any]] = {}
    for idx, sid in enumerate(sc.station_ids):
        catalog[int(sid)] = {
            "station_id": int(sid),
            "station_code": sc.station_codes[idx],
            "station_name": sc.station_names[idx],
            "station_type": sc.station_types[idx],
            "latitude": float(sc.latitudes[idx]),
            "longitude": float(sc.longitudes[idx]),
            "district": "Hong Kong",
            "sampling_height_m": 15.0,
        }

    # Enrich district & sampling height from station_metadata.csv if present
    candidates = [
        Path(raw_station_csv_path) if raw_station_csv_path is not None else None,
        PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0" / "metadata" / "station_metadata.csv",
        PROJECT_ROOT / "data" / "raw" / "station_metadata" / "air_quality_stations.csv",
    ]
    for cpath in candidates:
        if cpath is not None and cpath.exists():
            df = pd.read_csv(cpath)
            for _, row in df.iterrows():
                sid = int(row["station_id"])
                if sid in catalog:
                    if "district" in row and pd.notnull(row["district"]):
                        catalog[sid]["district"] = str(row["district"])
                    if "sampling_height_m" in row and pd.notnull(row["sampling_height_m"]):
                        catalog[sid]["sampling_height_m"] = float(row["sampling_height_m"])
            break

    return sc, catalog


def adapt_hk_dataset_sample(
    sample_or_batch: Mapping[str, Any],
    *,
    config_id: Optional[str] = None,
    representation: Optional[str] = None,
    normalization_mode: Optional[str] = None,
    normalizer: Optional[FeatureNormalizer] = None,
    spatial_contract_path: Optional[Path] = None,
    stats_artifact_path: Optional[Path] = None,
) -> SafeSynchronizedContextInput:
    """Safely adapt a `HongKongSpatialTemporalDataset` sample or batch into a leak-free context input.

    Explicitly ignores `target_physical`, `evaluation_mask`, `natural_observation_mask`, and
    `benchmark_scenario` even if present in `sample_or_batch`.
    """
    if not isinstance(sample_or_batch, Mapping):
        raise TypeError(f"Expected Mapping from dataset/DataLoader, got {type(sample_or_batch)}")

    if "model_observation_mask" not in sample_or_batch:
        raise KeyError("Dataset sample/batch must contain 'model_observation_mask'.")
    if "station_ids" not in sample_or_batch:
        raise KeyError("Dataset sample/batch must contain 'station_ids'.")
    if "window_start" not in sample_or_batch:
        raise KeyError("Dataset sample/batch must contain 'window_start'.")

    cfg = resolve_configuration(config_id)
    mask_arr = _to_numpy(sample_or_batch["model_observation_mask"])

    if mask_arr.ndim not in (3, 4):
        raise ValueError(
            f"Expected synchronized sample (S, T, C) or batch (B, S, T, C), got shape {mask_arr.shape}."
        )
    is_batched = mask_arr.ndim == 4

    # Prefer explicit x_physical_observed; otherwise require x_observed + explicit normalization_mode
    if representation == "normalized" or ("x_physical_observed" not in sample_or_batch):
        if "x_observed" not in sample_or_batch:
            raise KeyError(
                "Sample must provide either 'x_physical_observed' or ('x_observed' with explicit normalization_mode)."
            )
        chosen_data = sample_or_batch["x_observed"]
        chosen_rep = "normalized" if representation is None else representation
    else:
        chosen_data = sample_or_batch["x_physical_observed"]
        chosen_rep = "model_visible_physical" if representation is None else representation

    phys, clean_mask, units = resolve_model_visible_physical_array(
        chosen_data,
        mask_arr,
        config=cfg,
        representation=chosen_rep,
        normalization_mode=normalization_mode,
        normalizer=normalizer,
        stats_artifact_path=stats_artifact_path,
    )

    sc, catalog = load_default_station_catalog(spatial_contract_path=spatial_contract_path)

    st_raw = _to_numpy(sample_or_batch["station_ids"], dtype=np.int64)
    if is_batched:
        if st_raw.ndim != 2:
            raise ValueError(f"Expected 2D station_ids (B, S) for batched sample, got {st_raw.shape}")
        first_row = st_raw[0]
        for b_idx in range(1, st_raw.shape[0]):
            if not np.array_equal(st_raw[b_idx], first_row):
                raise ValueError(f"Inconsistent station ordering across batch item {b_idx}.")
        station_ids_tuple = tuple(int(x) for x in first_row.tolist())
    else:
        if st_raw.ndim != 1:
            raise ValueError(f"Expected 1D station_ids (S,) for synchronized sample, got {st_raw.shape}")
        station_ids_tuple = tuple(int(x) for x in st_raw.tolist())

    n_stations = phys.shape[1] if is_batched else phys.shape[0]
    if len(station_ids_tuple) != n_stations:
        raise ValueError(f"station_ids length ({len(station_ids_tuple)}) != tensor S ({n_stations}).")
    if len(set(station_ids_tuple)) != len(station_ids_tuple):
        raise ValueError(f"Duplicate station_ids in sample: {station_ids_tuple}")
    unknown_ids = sorted(set(station_ids_tuple) - set(sc.station_ids))
    if unknown_ids:
        raise ValueError(f"Unknown station_ids {unknown_ids} absent from HK spatial contract {sc.station_ids}.")
    if n_stations != len(sc.station_ids):
        raise ValueError(
            f"Incomplete synchronized sample: expected all {len(sc.station_ids)} HK stations, got {n_stations}."
        )

    ws_raw = sample_or_batch["window_start"]
    we_raw = sample_or_batch.get("window_end")
    if is_batched:
        b_size = phys.shape[0]
        if isinstance(ws_raw, (str, bytes)) or len(ws_raw) != b_size:
            raise ValueError(f"Batched window_start must be sequence of length {b_size}.")
        w_starts = tuple(str(x) for x in ws_raw)
        w_ends = (
            tuple(str(x) if x is not None else None for x in we_raw)
            if we_raw is not None
            else tuple(None for _ in range(b_size))
        )
    else:
        w_starts = (str(ws_raw),)
        w_ends = (str(we_raw) if we_raw is not None else None,)

    dmat = None
    if "distance_matrix" in sample_or_batch and sample_or_batch["distance_matrix"] is not None:
        dm_arr = _to_numpy(sample_or_batch["distance_matrix"], dtype=np.float32)
        dmat = dm_arr[0] if (is_batched and dm_arr.ndim == 3) else dm_arr

    st_meta_subset = {sid: dict(catalog[sid]) for sid in station_ids_tuple}
    return SafeSynchronizedContextInput(
        x_physical_visible=phys,
        model_observation_mask=clean_mask,
        feature_names=cfg.feature_names,
        physical_units=units,
        config_id=cfg.config_id,
        applied_transformations=cfg.applied_transformations,
        station_ids=station_ids_tuple,
        window_starts=w_starts,
        window_ends=w_ends,
        station_metadata_by_id=st_meta_subset,
        is_batched=is_batched,
        source_representation=chosen_rep,
        distance_matrix=dmat,
    )


def _canonical_visible_values_digest(
    model_visible_values: Optional[Any],
    mask_arr: np.ndarray,
) -> Optional[str]:
    """Compute SHA-256 over strictly model-visible float32 values with canonical NaN bit pattern.

    Every position where `mask_arr == 0` (or value is non-finite) is mapped to canonical IEEE-754
    quiet NaN (`0x7fc00000`) and `-0.0` is normalized to `+0.0`, guaranteeing:
    1. Mutating any hidden or unavailable value (`mask_arr == 0`) produces zero change in digest.
    2. Mutating any legitimately observed value (`mask_arr == 1`) produces a distinct digest.
    """
    if model_visible_values is None:
        return None
    vals = _to_numpy(model_visible_values, dtype=np.float32)
    if vals.shape != mask_arr.shape:
        raise ValueError(
            f"model_visible_values shape {vals.shape} != model_observation_mask shape {mask_arr.shape}."
        )
    masked = np.where(mask_arr == 1, vals, np.float32(np.nan)).astype(np.float32, copy=True)
    # Normalize -0.0 -> +0.0 and any NaN payload -> canonical 0x7fc00000
    zero_pos = masked == 0.0
    if np.any(zero_pos):
        masked[zero_pos] = np.float32(0.0)
    raw_u32 = np.ascontiguousarray(masked).view(np.uint32).copy()
    nan_pos = ~np.isfinite(masked)
    if np.any(nan_pos):
        raw_u32[nan_pos] = np.uint32(0x7FC00000)
    return _sha256_bytes(raw_u32.tobytes())


def compute_context_cache_key(
    *,
    window_start: str,
    station_ids: Sequence[int],
    config_id: str,
    applied_transformations: Sequence[str],
    model_observation_mask: np.ndarray,
    model_visible_values: Optional[Any] = None,
    serialized_prompt: Optional[Union[str, Sequence[str]]] = None,
    dataset_version: str = "1.0.0",
    window_end: Optional[str] = None,
    source_representation: str = "model_visible_physical",
    station_metadata: Optional[Mapping[str, Any]] = None,
    granularity: str = "synchronized_station",
    format_type: str = "narrative",
    include_observed_aq: bool = False,
    schema_version: str = CONTEXT_SCHEMA_VERSION,
    extractor_version: str = CONTEXT_EXTRACTOR_VERSION,
    template_version: str = CONTEXT_TEMPLATE_VERSION,
    encoder_backend: Optional[str] = None,
    encoder_model_id: Optional[str] = None,
    encoder_revision: Optional[str] = None,
    pooling_strategy: Optional[str] = None,
    max_length: Optional[int] = None,
    native_embedding_dim: Optional[int] = None,
    output_dim: Optional[int] = None,
    use_projection: Optional[bool] = None,
    projection_seed: Optional[int] = None,
    projection_digest: Optional[str] = None,
) -> str:
    """Compute collision-safe cache digest binding sample, visible values, mask, metadata, and encoder.

    Never keys on `window_id` or mask alone: changing any legitimately observed numerical value,
    station metadata, representation, template version, encoder identity, or projection weights
    invalidates the key, while changing hidden ground truth (`mask == 0`) leaves it invariant.
    """
    mask_arr = np.ascontiguousarray(np.asarray(model_observation_mask, dtype=np.uint8))
    mask_digest = _sha256_bytes(mask_arr.tobytes())
    visible_digest = _canonical_visible_values_digest(model_visible_values, mask_arr)
    prompt_digest: Optional[str] = None
    if serialized_prompt is not None:
        if isinstance(serialized_prompt, str):
            prompt_digest = _sha256_bytes(serialized_prompt.encode("utf-8"))
        else:
            prompt_digest = _sha256_bytes(json.dumps(list(serialized_prompt)).encode("utf-8"))

    meta_digest: Optional[str] = None
    if station_metadata is not None:
        meta_digest = _sha256_bytes(
            json.dumps(dict(station_metadata), sort_keys=True, default=str).encode("utf-8")
        )

    payload = {
        "dataset_version": str(dataset_version),
        "window_start": str(window_start),
        "window_end": str(window_end) if window_end is not None else None,
        "station_ids": [int(s) for s in station_ids],
        "config_id": str(config_id),
        "applied_transformations": [str(t) for t in applied_transformations],
        "source_representation": str(source_representation),
        "granularity": str(granularity),
        "mask_shape": list(mask_arr.shape),
        "mask_sha256": mask_digest,
        "visible_values_sha256": visible_digest,
        "prompt_sha256": prompt_digest,
        "station_metadata_sha256": meta_digest,
        "format_type": str(format_type),
        "include_observed_aq": bool(include_observed_aq),
        "schema_version": str(schema_version),
        "extractor_version": str(extractor_version),
        "template_version": str(template_version),
        "encoder_backend": encoder_backend,
        "encoder_model_id": encoder_model_id,
        "encoder_revision": encoder_revision,
        "pooling_strategy": pooling_strategy,
        "max_length": max_length,
        "native_embedding_dim": native_embedding_dim,
        "output_dim": output_dim,
        "use_projection": use_projection,
        "projection_seed": projection_seed,
        "projection_digest": projection_digest,
    }
    return _sha256_bytes(json.dumps(payload, sort_keys=True).encode("utf-8"))


def build_hk_context_contract(
    *,
    dataset_contract_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Generate and persist `configs/hk_context_contract_v1.json` (Step L)."""
    ds_contract_file = (
        Path(dataset_contract_path)
        if dataset_contract_path is not None
        else DEFAULT_DATASET_CONTRACT_PATH
    )
    if not ds_contract_file.exists():
        raise FileNotFoundError(f"Authoritative HK dataset contract not found: {ds_contract_file}")

    ds_bytes = ds_contract_file.read_bytes()
    ds_contract = json.loads(ds_bytes.decode("utf-8"))

    contract: Dict[str, Any] = {
        "contract_name": CONTEXT_CONTRACT_NAME,
        "context_schema_version": CONTEXT_SCHEMA_VERSION,
        "serialization_template_version": CONTEXT_TEMPLATE_VERSION,
        "context_extractor_version": CONTEXT_EXTRACTOR_VERSION,
        "source_dataset_contract": {
            "path": str(ds_contract_file.relative_to(PROJECT_ROOT))
            if ds_contract_file.is_relative_to(PROJECT_ROOT)
            else str(ds_contract_file),
            "contract_version": ds_contract["contract_version"],
            "sha256": _sha256_bytes(ds_bytes),
            "source_dataset_name": ds_contract["source_dataset"]["name"],
            "source_dataset_version": ds_contract["source_dataset"]["version"],
        },
        "default_dataset_configuration": DEFAULT_CONFIGURATION_ID,
        "supported_dataset_configurations": {
            "hk-a": {
                "allowed_domains": ["temporal", "spatial", "missingness", "optional_observed_pollutants"],
                "excluded_domains": ["meteorological", "traffic"],
                "ablation_rule": "Never read meteorological or traffic covariates from underlying 13-channel storage.",
            },
            "hk-b": {
                "is_default": True,
                "allowed_domains": ["temporal", "spatial", "meteorological", "missingness", "optional_observed_pollutants"],
                "excluded_domains": ["traffic"],
                "ablation_rule": "Default primary HK semantic context; excludes 6-link harbour traffic proxy.",
            },
            "hk-c": {
                "allowed_domains": ["temporal", "spatial", "meteorological", "traffic", "missingness", "optional_observed_pollutants"],
                "excluded_domains": [],
                "required_transformations": ["hk-traffic-double-aggregation-fix-v1"],
                "traffic_semantics": "Limited 6-link Cross-Harbour/Eastern/Western tunnel IDW proxy; never described as station-local street intensity.",
            },
            "hk-c-local-mask-v1": {
                "allowed_domains": ["temporal", "spatial", "meteorological", "traffic", "missingness", "optional_observed_pollutants"],
                "excluded_domains": [],
                "required_transformations": ["hk-traffic-double-aggregation-fix-v1", "hk-local-radius-traffic-mask-v1"],
                "traffic_semantics": "Masks remote stations (>10 km: 69, 70, 76, 78, 82) as unavailable; covered stations remain 6-link harbour proxy.",
            },
        },
        "representation_policy": {
            "primary_representation": "model_visible_physical",
            "allowed_representations": list(ALLOWED_REPRESENTATIONS),
            "forbidden_representations": list(FORBIDDEN_REPRESENTATIONS),
            "supported_inverse_normalization_modes": list(SUPPORTED_NORMALIZATION_MODES),
            "physical_units": ds_contract["physical_units"],
            "thresholds": DEFAULT_METEOROLOGICAL_THRESHOLDS.to_dict(),
        },
        "circular_wind_policy": {
            "direction_convention": "meteorological_coming_from_degrees_clockwise_from_true_north",
            "range_degrees": [0.0, 360.0],
            "estimator": "unweighted_unit_vector_circular_mean_atan2_mean_sin_mean_cos",
            "concentration_metric": "resultant_vector_length_R",
            "degenerate_cutoff": 1e-6,
            "ambiguous_concentration_threshold": DEFAULT_METEOROLOGICAL_THRESHOLDS.min_directional_resultant_length,
            "calm_speed_threshold_ms": DEFAULT_METEOROLOGICAL_THRESHOLDS.calm_wind_ms,
            "calm_direction_cutoff_ms": DEFAULT_METEOROLOGICAL_THRESHOLDS.calm_direction_cutoff_ms,
            "missing_wind_rule": "Missing wind observations emit 'unavailable', never 'calm'.",
        },
        "temporal_and_seasonal_policy": {
            "canonical_timezone": CANONICAL_TIMEZONE,
            "window_anchor_policy": "window_start_with_explicit_interval_boundary_flags",
            "season_definition": "nh_meteorological_calendar_djf_mam_jja_son",
            "season_months": {
                "winter": [12, 1, 2],
                "spring": [3, 4, 5],
                "summer": [6, 7, 8],
                "autumn": [9, 10, 11],
            },
            "conflict_handling": "Explicit calendar metadata conflicting with start_timestamp (or month=0) raises ValueError.",
        },
        "missingness_policy": {
            "mask_source": "model_observation_mask (1=observed_by_model, 0=unavailable_or_held_out)",
            "contiguous_block_min_hours": 2,
            "non_exclusive_descriptors": True,
            "causal_attribution_prohibited": True,
            "benchmark_scenario_labels_excluded_from_prompt": True,
        },
        "supported_granularities": list(SUPPORTED_GRANULARITIES),
        "serialization_policy": {
            "language": "en",
            "supported_formats": ["narrative", "key_value", "json"],
            "default_format": "narrative",
            "default_include_observed_aq": False,
            "max_token_budget": 512,
            "deterministic": True,
        },
        "leakage_prevention_policy": {
            "adapter_strips": ["target_physical", "evaluation_mask", "natural_observation_mask", "benchmark_scenario"],
            "hard_mask_wipe": "x_physical_visible[model_observation_mask == 0] = NaN prior to feature extraction",
            "counterfactual_invariance_required": True,
        },
        "encoder_infrastructure": {
            "supported_backends": {
                "mock_sha256": {
                    "class": "MockSLMContextEncoder",
                    "is_mock": True,
                    "deterministic_seed_default": 42,
                    "scientific_status": "VERIFIED_FOR_SOFTWARE_TESTING_ONLY",
                },
                "huggingface_pretrained": {
                    "class": "HuggingFaceSLMContextEncoder",
                    "is_mock": False,
                    "default_candidate_model": "Qwen/Qwen2.5-0.5B",
                    "local_files_only_default": True,
                    "trust_remote_code_default": False,
                    "silent_fallback_to_mock": False,
                    "local_pretrained_weights_present": False,
                    "pretrained_inference_status": "NOT_VERIFIED_NO_LOCAL_WEIGHTS",
                },
            },
            "pooling_strategies": ["mean", "last_token", "attention_pool"],
            "default_pooling_strategy": "mean",
            "default_max_length": 512,
            "dimension_status": {
                "candidate_native_d_slm": {
                    "Qwen/Qwen2.5-0.5B": 896,
                    "Qwen/Qwen2.5-1.5B": 1536,
                    "meta-llama/Llama-3.2-1B": 2048,
                    "microsoft/Phi-3-mini-4k-instruct": 3072,
                },
                "provisional_default_d_context": 128,
                "experimental_alternative_d_context": 512,
                "native_embedding_passthrough_supported": True,
                "final_conditioning_dimension_decision": (
                    "PROVISIONAL_DEFAULT_128_EXPERIMENTAL_512_RECONCILED_IN_PHASE_4B_R6"
                ),
            },
        },
        "semantic_attribution_policy": {
            "wind_sector_descriptions": "neutral_directional_sector_primary",
            "monsoon_regime_labels": "explicitly_marked_heuristic_climatology_unverified_air_mass_source",
            "prohibited_unverified_claims": [
                "clean oceanic air",
                "regional inland air",
                "regional inland pollution",
                "sensor failure",
                "power outage",
            ],
        },
        "caching_policy": {
            "precompute_full_dataset_in_phase_4b_r5": False,
            "precompute_full_dataset_in_phase_4b_r6": False,
            "window_id_only_caching": "PROHIBITED",
            "mask_only_without_visible_values_caching": "PROHIBITED_FOR_MUTABLE_OBSERVATIONS",
            "required_key_fields": [
                "dataset_version",
                "window_start",
                "window_end",
                "station_ids",
                "config_id",
                "applied_transformations",
                "source_representation",
                "granularity",
                "mask_sha256",
                "visible_values_sha256",
                "prompt_sha256",
                "station_metadata_sha256",
                "format_type",
                "include_observed_aq",
                "schema_version",
                "extractor_version",
                "template_version",
                "encoder_backend",
                "encoder_model_id",
                "encoder_revision",
                "pooling_strategy",
                "max_length",
                "native_embedding_dim",
                "output_dim",
                "use_projection",
                "projection_seed",
                "projection_digest",
            ],
        },
        "known_limitations": [
            "No local pretrained SLM weights exist in the workspace; actual HuggingFace pretrained SLM inference remains NOT VERIFIED.",
            "Empirical benefit of semantic SLM conditioning over numerical conditioning has not yet been tested and requires Phase 4C controlled ablations.",
            "d_context=128 and station-level [B, 16, D_context] conditioning are provisional engineering defaults subject to Phase 4C experimental validation against 512 and regional alternatives.",
            "Traffic context in hk-c reflects a 6-link harbour-tunnel proxy rather than station-local road monitoring.",
        ],
    }

    out = Path(output_path) if output_path is not None else DEFAULT_CONTEXT_CONTRACT_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(contract, indent=2) + "\n", encoding="utf-8")
    return contract


def load_hk_context_contract(contract_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load `configs/hk_context_contract_v1.json`."""
    p = Path(contract_path) if contract_path is not None else DEFAULT_CONTEXT_CONTRACT_PATH
    if not p.exists():
        raise FileNotFoundError(
            f"HK context contract not found: {p}. Run build_hk_context_contract() first."
        )
    return json.loads(p.read_text(encoding="utf-8"))


def validate_hk_context_contract(
    contract_path: Optional[Path] = None,
    *,
    project_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate structure, dataset contract reference SHA-256, and policy invariants."""
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    contract = load_hk_context_contract(contract_path=contract_path)

    if contract.get("default_dataset_configuration") != "hk-b":
        raise ValueError("Context contract default_dataset_configuration must be 'hk-b'.")
    if contract.get("temporal_and_seasonal_policy", {}).get("canonical_timezone") != CANONICAL_TIMEZONE:
        raise ValueError(f"Canonical timezone must be '{CANONICAL_TIMEZONE}'.")
    if contract.get("representation_policy", {}).get("physical_units", {}).get("wind_speed") != "m/s":
        raise ValueError("Canonical wind_speed unit in context contract must be 'm/s'.")

    ds_ref = contract["source_dataset_contract"]
    ds_path = Path(ds_ref["path"])
    if not ds_path.is_absolute():
        ds_path = root / ds_path
    if not ds_path.exists():
        raise FileNotFoundError(f"Referenced dataset contract missing: {ds_path}")
    actual_sha = _sha256_bytes(ds_path.read_bytes())
    if actual_sha != ds_ref["sha256"]:
        raise ValueError(
            f"Dataset contract SHA-256 mismatch in context contract: {actual_sha} != {ds_ref['sha256']}"
        )

    enc_hf = contract["encoder_infrastructure"]["supported_backends"]["huggingface_pretrained"]
    if enc_hf.get("silent_fallback_to_mock") is not False:
        raise ValueError("huggingface_pretrained silent_fallback_to_mock must be False.")

    return {
        "valid": True,
        "context_schema_version": contract["context_schema_version"],
        "template_version": contract["serialization_template_version"],
        "default_dataset_configuration": contract["default_dataset_configuration"],
        "pretrained_inference_status": enc_hf["pretrained_inference_status"],
    }
