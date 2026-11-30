"""Environmental Context Builder and unified Hong Kong semantic conditioning API.

Implements Steps B, G, H, J, and M of Phase 4B-R.5:
- Single unified context builder orchestrating safe dataset adaptation, configuration-aware
  feature extraction (`hk-b` default), deterministic serialization, and explicit SLM encoding.
- Supports single-station `(24, C)` windows, synchronized `[16, 24, C]` multi-station samples,
  and `[B, 16, 24, C]` batches without introducing duplicate context subsystems.
- Enforces strict data-flow isolation from `target_physical`, `evaluation_mask`, and excluded
  ablation features, backed by programmatic counterfactual invariance verification.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd
import torch

from src.context.contract import (
    CONTEXT_EXTRACTOR_VERSION,
    CONTEXT_SCHEMA_VERSION,
    CONTEXT_TEMPLATE_VERSION,
    DEFAULT_METEOROLOGICAL_THRESHOLDS,
    MeteorologicalThresholds,
    SafeSynchronizedContextInput,
    adapt_hk_dataset_sample,
    compute_context_cache_key,
    load_default_station_catalog,
)
from src.context.context_features import (
    CHANNEL_NAMES,
    extract_synchronized_sample_context,
    extract_window_features,
)
from src.context.context_serializer import (
    serialize_context,
    serialize_regional_summary,
    serialize_synchronized_context,
)
from src.context.slm_encoder import BaseSLMContextEncoder, SLMEncodingOutput
from src.dataset.configurations import FeatureConfiguration, resolve_configuration
from src.dataset.normalization import FeatureNormalizer


DEFAULT_STATION_META_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "raw" / "station_metadata" / "air_quality_stations.csv"
)


@dataclass(frozen=True)
class ContextEncodingBundle:
    """Model-facing semantic conditioning bundle free of evaluation ground truth."""

    embeddings: torch.Tensor
    raw_pooled_embeddings: torch.Tensor
    prompts: Union[List[str], List[List[str]]]
    structured_context: Union[Dict[str, Any], List[Dict[str, Any]]]
    provenance: Dict[str, Any]
    cache_keys: Union[List[str], List[List[str]]]


def window_row_to_numpy(
    row: Union[pd.Series, Mapping[str, Any]],
    feature_names: Sequence[str] = CHANNEL_NAMES,
) -> np.ndarray:
    """Extract only the approved `feature_names` columns from a row into a `(24, C)` float32 array."""
    cols = [row[ch] for ch in feature_names]
    return np.column_stack(cols).astype(np.float32)


def mask_row_to_numpy(
    row: Union[pd.Series, Mapping[str, Any]],
    feature_names: Sequence[str] = CHANNEL_NAMES,
) -> np.ndarray:
    """Extract only the approved `feature_names` mask columns into a `(24, C)` uint8 array."""
    cols = [row[ch] for ch in feature_names]
    return np.column_stack(cols).astype(np.uint8)


class EnvironmentalContextBuilder:
    """Deterministic, configuration-aware, leak-free environmental context builder."""

    def __init__(
        self,
        station_metadata_path: Optional[Union[str, Path]] = None,
        default_format: str = "narrative",
        include_observed_aq: bool = False,
        *,
        config_id: Optional[str] = None,
        thresholds: MeteorologicalThresholds = DEFAULT_METEOROLOGICAL_THRESHOLDS,
    ):
        self.config: FeatureConfiguration = resolve_configuration(config_id)
        self.config_id: str = self.config.config_id
        self.default_format: str = default_format
        self.include_observed_aq: bool = bool(include_observed_aq)
        self.thresholds: MeteorologicalThresholds = thresholds
        self.station_info: Dict[int, Dict[str, Any]] = {}

        if station_metadata_path is not None:
            meta_path = Path(station_metadata_path)
            if meta_path.exists():
                self._load_station_csv_into_info(meta_path)
        else:
            try:
                _, catalog = load_default_station_catalog()
                self.station_info = catalog
            except Exception:
                if DEFAULT_STATION_META_PATH.exists():
                    self._load_station_csv_into_info(DEFAULT_STATION_META_PATH)

    def _load_station_csv_into_info(self, meta_path: Path) -> None:
        df_st = pd.read_csv(meta_path)
        for _, row in df_st.iterrows():
            st_id = int(row["station_id"])
            self.station_info[st_id] = {
                "station_id": st_id,
                "station_name": str(row.get("display_name", row.get("station_name", ""))),
                "station_code": str(row.get("station_code", "")),
                "station_type": str(row.get("station_type", "General")),
                "latitude": float(row.get("latitude", 0.0)),
                "longitude": float(row.get("longitude", 0.0)),
                "sampling_height_m": (
                    float(row.get("sampling_height_m", 0.0))
                    if pd.notnull(row.get("sampling_height_m"))
                    else 15.0
                ),
                "district": str(row.get("district", "Hong Kong")),
            }

    def _enrich_metadata(self, metadata: Mapping[str, Any]) -> Dict[str, Any]:
        enriched = dict(metadata)
        if "station_id" in enriched and enriched["station_id"] is not None:
            st_id = int(enriched["station_id"])
            if st_id in self.station_info:
                info = self.station_info[st_id]
                if "station_name" not in enriched or not enriched["station_name"]:
                    enriched["station_name"] = info["station_name"]
                if "station_code" not in enriched or not enriched["station_code"]:
                    enriched["station_code"] = info.get("station_code", "")
                if "station_type" not in enriched:
                    enriched["station_type"] = info["station_type"]
                if "district" not in enriched:
                    enriched["district"] = info["district"]
                enriched.setdefault("latitude", info["latitude"])
                enriched.setdefault("longitude", info["longitude"])
                enriched.setdefault("sampling_height_m", info["sampling_height_m"])
        return enriched

    def _ensure_window_array(
        self,
        data: Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor],
        *,
        cfg: FeatureConfiguration,
        is_mask: bool = False,
    ) -> np.ndarray:
        if isinstance(data, torch.Tensor):
            arr = data.detach().cpu().numpy()
        elif isinstance(data, np.ndarray):
            arr = data
        elif isinstance(data, (pd.Series, Mapping)):
            # Strictly select ONLY cfg.feature_names (never read excluded met/traffic columns!)
            if is_mask:
                return mask_row_to_numpy(data, feature_names=cfg.feature_names)
            return window_row_to_numpy(data, feature_names=cfg.feature_names)
        else:
            raise TypeError(f"Unsupported window data type: {type(data)}")

        if arr.ndim != 2 or arr.shape[1] != cfg.num_channels:
            raise ValueError(
                f"Expected 2D array (T, {cfg.num_channels}) for configuration '{cfg.config_id}', "
                f"got shape {arr.shape}."
            )
        return arr.astype(np.uint8 if is_mask else np.float32, copy=True)

    # ------------------------------------------------------------------
    # Single-Window Context & Prompt Construction
    # ------------------------------------------------------------------

    def build_context(
        self,
        window_data: Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor],
        mask_data: Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor],
        metadata: Mapping[str, Any],
        eval_mask: Optional[Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor]] = None,
        *,
        config_id: Optional[str] = None,
        representation: str = "model_visible_physical",
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
        physical_units: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, Any]:
        """Build structured context dictionary for a single `(24, C)` station window."""
        active_cfg = resolve_configuration(config_id) if config_id is not None else self.config
        w_arr = self._ensure_window_array(window_data, cfg=active_cfg, is_mask=False)
        m_arr = self._ensure_window_array(mask_data, cfg=active_cfg, is_mask=True)
        em_arr = (
            self._ensure_window_array(eval_mask, cfg=active_cfg, is_mask=True)
            if eval_mask is not None
            else None
        )

        enriched_meta = self._enrich_metadata(metadata)
        return extract_window_features(
            window_data=w_arr,
            mask_data=m_arr,
            metadata=enriched_meta,
            eval_mask=em_arr,
            config_id=active_cfg.config_id,
            representation=representation,
            normalization_mode=normalization_mode,
            normalizer=normalizer,
            physical_units=physical_units,
            thresholds=self.thresholds,
        )

    def build_prompt(
        self,
        window_data: Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor],
        mask_data: Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor],
        metadata: Mapping[str, Any],
        eval_mask: Optional[Union[np.ndarray, pd.Series, Mapping[str, Any], torch.Tensor]] = None,
        format_type: Optional[str] = None,
        *,
        config_id: Optional[str] = None,
        representation: str = "model_visible_physical",
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
        include_observed_aq: Optional[bool] = None,
    ) -> str:
        """Build deterministic serialized prompt string for a single station window."""
        fmt = format_type if format_type is not None else self.default_format
        inc_aq = self.include_observed_aq if include_observed_aq is None else bool(include_observed_aq)
        ctx = self.build_context(
            window_data,
            mask_data,
            metadata,
            eval_mask=eval_mask,
            config_id=config_id,
            representation=representation,
            normalization_mode=normalization_mode,
            normalizer=normalizer,
        )
        return serialize_context(ctx, format_type=fmt, include_observed_aq=inc_aq)

    def build_batch_prompts(
        self,
        windows: Sequence[Any],
        masks: Sequence[Any],
        metadatas: Sequence[Mapping[str, Any]],
        eval_masks: Optional[Sequence[Any]] = None,
        format_type: Optional[str] = None,
        *,
        config_id: Optional[str] = None,
        representation: str = "model_visible_physical",
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
    ) -> List[str]:
        """Build serialized prompts for a sequence of `B` individual station windows."""
        prompts: List[str] = []
        for i, meta in enumerate(metadatas):
            em = eval_masks[i] if eval_masks is not None else None
            prompts.append(
                self.build_prompt(
                    windows[i],
                    masks[i],
                    meta,
                    eval_mask=em,
                    format_type=format_type,
                    config_id=config_id,
                    representation=representation,
                    normalization_mode=normalization_mode,
                    normalizer=normalizer,
                )
            )
        return prompts

    # ------------------------------------------------------------------
    # Canonical Synchronized Hong Kong Sample & Batch API (`[16, 24, C]` / `[B, 16, 24, C]`)
    # ------------------------------------------------------------------

    def adapt_dataset_sample(
        self,
        sample_or_batch: Mapping[str, Any],
        *,
        config_id: Optional[str] = None,
        representation: Optional[str] = None,
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
    ) -> SafeSynchronizedContextInput:
        """Adapt a `HongKongSpatialTemporalDataset` sample/batch into a validated safe context input."""
        active_cid = config_id if config_id is not None else self.config_id
        safe_in = adapt_hk_dataset_sample(
            sample_or_batch,
            config_id=active_cid,
            representation=representation,
            normalization_mode=normalization_mode,
            normalizer=normalizer,
        )
        # Overlay any custom station_info overrides if provided on this builder
        if self.station_info:
            merged_meta = dict(safe_in.station_metadata_by_id)
            for sid in safe_in.station_ids:
                if sid in self.station_info:
                    merged_meta[sid] = {**merged_meta.get(sid, {}), **self.station_info[sid]}
            return SafeSynchronizedContextInput(
                x_physical_visible=safe_in.x_physical_visible,
                model_observation_mask=safe_in.model_observation_mask,
                feature_names=safe_in.feature_names,
                physical_units=safe_in.physical_units,
                config_id=safe_in.config_id,
                applied_transformations=safe_in.applied_transformations,
                station_ids=safe_in.station_ids,
                window_starts=safe_in.window_starts,
                window_ends=safe_in.window_ends,
                station_metadata_by_id=merged_meta,
                is_batched=safe_in.is_batched,
                source_representation=safe_in.source_representation,
                distance_matrix=safe_in.distance_matrix,
            )
        return safe_in

    def build_synchronized_context(
        self,
        sample_or_batch: Union[Mapping[str, Any], SafeSynchronizedContextInput],
        *,
        config_id: Optional[str] = None,
        representation: Optional[str] = None,
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
    ) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """Extract structured 16-station context(s) from a synchronized HK sample or batch."""
        safe_in = (
            sample_or_batch
            if isinstance(sample_or_batch, SafeSynchronizedContextInput)
            else self.adapt_dataset_sample(
                sample_or_batch,
                config_id=config_id,
                representation=representation,
                normalization_mode=normalization_mode,
                normalizer=normalizer,
            )
        )
        if not safe_in.is_batched:
            return extract_synchronized_sample_context(safe_in, thresholds=self.thresholds)

        b_size = safe_in.x_physical_visible.shape[0]
        return [
            extract_synchronized_sample_context(safe_in, batch_index=b, thresholds=self.thresholds)
            for b in range(b_size)
        ]

    def build_station_context_from_sample(
        self,
        sample: Union[Mapping[str, Any], SafeSynchronizedContextInput],
        *,
        station_id: int,
        config_id: Optional[str] = None,
        representation: Optional[str] = None,
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
    ) -> Dict[str, Any]:
        """Extract structured context for one specific `station_id` from a synchronized sample."""
        sync_ctx = self.build_synchronized_context(
            sample,
            config_id=config_id,
            representation=representation,
            normalization_mode=normalization_mode,
            normalizer=normalizer,
        )
        if isinstance(sync_ctx, list):
            raise ValueError("build_station_context_from_sample expects an unbatched synchronized sample.")
        target_sid = int(station_id)
        if target_sid not in sync_ctx["station_ids"]:
            raise ValueError(f"Station ID {target_sid} not in sample station_ids {sync_ctx['station_ids']}.")
        pos = sync_ctx["station_ids"].index(target_sid)
        return sync_ctx["stations"][pos]

    def build_synchronized_prompts(
        self,
        sample_or_batch: Union[Mapping[str, Any], SafeSynchronizedContextInput],
        *,
        format_type: Optional[str] = None,
        include_observed_aq: Optional[bool] = None,
        granularity: str = "synchronized_station",
        config_id: Optional[str] = None,
        representation: Optional[str] = None,
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
    ) -> Union[List[str], List[List[str]]]:
        """Serialize synchronized sample (`List[str]`) or batch (`List[List[str]]` / regional `List[str]`)."""
        fmt = format_type if format_type is not None else self.default_format
        inc_aq = self.include_observed_aq if include_observed_aq is None else bool(include_observed_aq)
        gran = str(granularity).strip().lower()
        if gran not in ("synchronized_station", "station", "synchronized_regional", "regional"):
            raise ValueError(
                f"Unsupported granularity '{granularity}'. Expected 'synchronized_station' or 'synchronized_regional'."
            )

        sync_ctx = self.build_synchronized_context(
            sample_or_batch,
            config_id=config_id,
            representation=representation,
            normalization_mode=normalization_mode,
            normalizer=normalizer,
        )
        is_regional = gran in ("synchronized_regional", "regional")

        if isinstance(sync_ctx, dict):
            if is_regional:
                return [serialize_regional_summary(sync_ctx, format_type=fmt)]
            return serialize_synchronized_context(sync_ctx, format_type=fmt, include_observed_aq=inc_aq)

        if is_regional:
            return [serialize_regional_summary(item, format_type=fmt) for item in sync_ctx]
        return [
            serialize_synchronized_context(item, format_type=fmt, include_observed_aq=inc_aq)
            for item in sync_ctx
        ]

    def encode_dataset_sample(
        self,
        sample_or_batch: Union[Mapping[str, Any], SafeSynchronizedContextInput],
        *,
        encoder: BaseSLMContextEncoder,
        format_type: Optional[str] = None,
        include_observed_aq: Optional[bool] = None,
        granularity: str = "synchronized_station",
        config_id: Optional[str] = None,
        representation: Optional[str] = None,
        normalization_mode: Optional[str] = None,
        normalizer: Optional[FeatureNormalizer] = None,
    ) -> ContextEncodingBundle:
        """Full safe pipeline: Dataset Sample/Batch -> SafeInput -> Context -> Prompts -> SLM Embeddings."""
        fmt = format_type if format_type is not None else self.default_format
        inc_aq = self.include_observed_aq if include_observed_aq is None else bool(include_observed_aq)
        gran = str(granularity).strip().lower()
        is_regional = gran in ("synchronized_regional", "regional")

        safe_in = (
            sample_or_batch
            if isinstance(sample_or_batch, SafeSynchronizedContextInput)
            else self.adapt_dataset_sample(
                sample_or_batch,
                config_id=config_id,
                representation=representation,
                normalization_mode=normalization_mode,
                normalizer=normalizer,
            )
        )
        structured = self.build_synchronized_context(safe_in)
        prompts = self.build_synchronized_prompts(
            safe_in,
            format_type=fmt,
            include_observed_aq=inc_aq,
            granularity=gran,
        )

        enc_meta = encoder.get_provenance_metadata()
        if is_regional:
            enc_out: SLMEncodingOutput = encoder.encode_with_provenance(prompts)  # type: ignore[arg-type]
        else:
            enc_out = encoder.encode_synchronized(prompts)

        # Build collision-resistant cache keys binding visible values, prompts, masks, metadata & encoder
        common_enc_kwargs: Dict[str, Any] = {
            "source_representation": safe_in.source_representation,
            "format_type": fmt,
            "include_observed_aq": inc_aq,
            "encoder_backend": enc_meta["backend_id"],
            "encoder_model_id": enc_meta["model_identifier"],
            "encoder_revision": enc_meta["revision"],
            "pooling_strategy": enc_meta["pooling_strategy"],
            "max_length": enc_meta["max_length"],
            "native_embedding_dim": enc_meta.get("native_embedding_dim"),
            "output_dim": enc_meta["output_dim"],
            "use_projection": enc_meta.get("use_projection"),
            "projection_seed": enc_meta.get("projection_seed"),
            "projection_digest": enc_meta.get("projection_digest"),
        }
        if not safe_in.is_batched:
            if is_regional:
                cache_keys: Union[List[str], List[List[str]]] = [
                    compute_context_cache_key(
                        window_start=safe_in.window_starts[0],
                        window_end=safe_in.window_ends[0],
                        station_ids=safe_in.station_ids,
                        config_id=safe_in.config_id,
                        applied_transformations=safe_in.applied_transformations,
                        model_observation_mask=safe_in.model_observation_mask,
                        model_visible_values=safe_in.x_physical_visible,
                        serialized_prompt=prompts[0],  # type: ignore[arg-type]
                        station_metadata=safe_in.station_metadata_by_id,
                        granularity="synchronized_regional",
                        **common_enc_kwargs,
                    )
                ]
            else:
                cache_keys = [
                    compute_context_cache_key(
                        window_start=safe_in.window_starts[0],
                        window_end=safe_in.window_ends[0],
                        station_ids=[sid],
                        config_id=safe_in.config_id,
                        applied_transformations=safe_in.applied_transformations,
                        model_observation_mask=safe_in.model_observation_mask[s_pos],
                        model_visible_values=safe_in.x_physical_visible[s_pos],
                        serialized_prompt=prompts[s_pos],  # type: ignore[arg-type]
                        station_metadata=safe_in.station_metadata_by_id.get(sid),
                        granularity="synchronized_station",
                        **common_enc_kwargs,
                    )
                    for s_pos, sid in enumerate(safe_in.station_ids)
                ]
        else:
            b_size = safe_in.x_physical_visible.shape[0]
            if is_regional:
                cache_keys = [
                    compute_context_cache_key(
                        window_start=safe_in.window_starts[b],
                        window_end=safe_in.window_ends[b],
                        station_ids=safe_in.station_ids,
                        config_id=safe_in.config_id,
                        applied_transformations=safe_in.applied_transformations,
                        model_observation_mask=safe_in.model_observation_mask[b],
                        model_visible_values=safe_in.x_physical_visible[b],
                        serialized_prompt=prompts[b],  # type: ignore[arg-type]
                        station_metadata=safe_in.station_metadata_by_id,
                        granularity="synchronized_regional",
                        **common_enc_kwargs,
                    )
                    for b in range(b_size)
                ]
            else:
                cache_keys = [
                    [
                        compute_context_cache_key(
                            window_start=safe_in.window_starts[b],
                            window_end=safe_in.window_ends[b],
                            station_ids=[sid],
                            config_id=safe_in.config_id,
                            applied_transformations=safe_in.applied_transformations,
                            model_observation_mask=safe_in.model_observation_mask[b, s_pos],
                            model_visible_values=safe_in.x_physical_visible[b, s_pos],
                            serialized_prompt=prompts[b][s_pos],  # type: ignore[index]
                            station_metadata=safe_in.station_metadata_by_id.get(sid),
                            granularity="synchronized_station",
                            **common_enc_kwargs,
                        )
                        for s_pos, sid in enumerate(safe_in.station_ids)
                    ]
                    for b in range(b_size)
                ]

        bundle_prov = {
            "context_schema_version": CONTEXT_SCHEMA_VERSION,
            "context_extractor_version": CONTEXT_EXTRACTOR_VERSION,
            "serialization_template_version": CONTEXT_TEMPLATE_VERSION,
            "dataset_config_id": safe_in.config_id,
            "applied_transformations": list(safe_in.applied_transformations),
            "source_representation": safe_in.source_representation,
            "station_ids": list(safe_in.station_ids),
            "is_batched": safe_in.is_batched,
            "granularity": "synchronized_regional" if is_regional else "synchronized_station",
            "format_type": fmt,
            "include_observed_aq": inc_aq,
            "encoder": enc_out.provenance,
        }
        return ContextEncodingBundle(
            embeddings=enc_out.embeddings,
            raw_pooled_embeddings=enc_out.raw_pooled_embeddings,
            prompts=prompts,
            structured_context=structured,
            provenance=bundle_prov,
            cache_keys=cache_keys,
        )

    # ------------------------------------------------------------------
    # Leakage Audit & Counterfactual Verification (Step J)
    # ------------------------------------------------------------------

    @staticmethod
    def audit_leakage(
        window_data: np.ndarray,
        eval_mask: np.ndarray,
        prompt: str,
        pollutant_indices: Union[List[int], Tuple[int, ...]] = (0, 1, 2, 3, 4),
    ) -> bool:
        """Supplementary string-level check verifying hidden decimal values do not appear verbatim."""
        for p_idx in pollutant_indices:
            hidden_hours = np.where(eval_mask[:, p_idx] == 0)[0]
            for h in hidden_hours:
                hidden_val = window_data[h, p_idx]
                if not np.isnan(hidden_val):
                    for fmt_str in (f"{hidden_val:.2f}", f"{hidden_val:.1f} ug/m3"):
                        if fmt_str in prompt:
                            raise AssertionError(
                                f"LEAKAGE DETECTED: Hidden ground truth pollutant value {fmt_str} "
                                f"(channel {p_idx}, hour {h}) found in context prompt!"
                            )
        return True

    def verify_counterfactual_invariance(
        self,
        sample_1: Mapping[str, Any],
        sample_2: Mapping[str, Any],
        *,
        encoder: BaseSLMContextEncoder,
        format_type: Optional[str] = None,
        include_observed_aq: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Verify exact invariance of features, prompts, and embeddings across counterfactual hidden targets."""
        b1 = self.encode_dataset_sample(
            sample_1,
            encoder=encoder,
            format_type=format_type,
            include_observed_aq=include_observed_aq,
        )
        b2 = self.encode_dataset_sample(
            sample_2,
            encoder=encoder,
            format_type=format_type,
            include_observed_aq=include_observed_aq,
        )
        if b1.structured_context != b2.structured_context:
            raise AssertionError("Counterfactual leakage failure: structured_context changed when hidden values changed.")
        if b1.prompts != b2.prompts:
            raise AssertionError("Counterfactual leakage failure: serialized prompts changed when hidden values changed.")
        if b1.cache_keys != b2.cache_keys:
            raise AssertionError("Counterfactual leakage failure: cache_keys changed unexpectedly.")
        max_diff = float(torch.max(torch.abs(b1.embeddings - b2.embeddings)).item())
        tol = 0.0 if encoder.is_mock else 1e-6
        if max_diff > tol:
            raise AssertionError(
                f"Counterfactual leakage failure: encoder embeddings diverged by {max_diff} > {tol}."
            )
        return {
            "invariant": True,
            "max_embedding_abs_diff": max_diff,
            "checked_stations": len(b1.provenance["station_ids"]),
            "include_observed_aq": b1.provenance["include_observed_aq"],
            "encoder_backend": b1.provenance["encoder"]["backend_id"],
        }


def build_environmental_context(
    window_data: Union[np.ndarray, pd.Series, Mapping[str, Any]],
    mask_data: Union[np.ndarray, pd.Series, Mapping[str, Any]],
    metadata: Mapping[str, Any],
    eval_mask: Optional[Union[np.ndarray, pd.Series, Mapping[str, Any]]] = None,
    format_type: str = "narrative",
    *,
    config_id: Optional[str] = None,
) -> str:
    """Convenience function matching legacy interface (defaults to config_id='hk-b')."""
    builder = EnvironmentalContextBuilder(default_format=format_type, config_id=config_id)
    return builder.build_prompt(window_data, mask_data, metadata, eval_mask=eval_mask)
