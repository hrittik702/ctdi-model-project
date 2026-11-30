"""SLM Context Encoder interface, deterministic mock backend, and offline-safe HF wrapper.

Implements Step K of Phase 4B-R.5:
- Maps serialized semantic context prompts `C` into contextual embeddings without ever
  predicting numerical pollutant concentrations directly.
- Strictly separates `MockSLMContextEncoder` (`is_mock=True`, SHA-256 deterministic software
  verification backend) from `HuggingFaceSLMContextEncoder` (`is_mock=False`, explicit
  offline-by-default `local_files_only=True`, `trust_remote_code=False`, zero silent fallback).
- Exposes both native backbone pooled representations (`z_raw` in `R^d_slm`) and projected
  vectors (`z_C` in `R^d_diff`), deferring the final `128` vs `512` diffusion conditioning
  dimension reconciliation to Phase 4B-R.6.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import torch
import torch.nn as nn
import torch.nn.functional as F


KNOWN_SLM_HIDDEN_DIMS: Dict[str, int] = {
    "Qwen/Qwen2.5-0.5B": 896,
    "Qwen/Qwen2.5-1.5B": 1536,
    "meta-llama/Llama-3.2-1B": 2048,
    "microsoft/Phi-3-mini-4k-instruct": 3072,
    "google/gemma-2-2b": 2304,
    "TinyLlama/TinyLlama-1.1B-Chat-v1.0": 2048,
}


@dataclass(frozen=True)
class SLMEncodingOutput:
    """Container pairing encoded tensors with explicit backend and dimension provenance."""

    embeddings: torch.Tensor
    raw_pooled_embeddings: torch.Tensor
    attention_mask: torch.Tensor
    provenance: Dict[str, Any]


def _validate_prompt_list(prompts: Sequence[str]) -> List[str]:
    if isinstance(prompts, (str, bytes, dict)):
        raise TypeError(
            "Encoder expects a sequence of serialized prompt strings (List[str]), not a single string "
            "or raw dataset dictionary. Use SafeContextInput / EnvironmentalContextBuilder first."
        )
    out = list(prompts)
    if len(out) == 0:
        raise ValueError("prompts sequence must be non-empty.")
    for idx, item in enumerate(out):
        if not isinstance(item, str):
            raise TypeError(
                f"Prompt at index {idx} must be str, got {type(item)}. "
                "Never pass raw dataset dictionaries or numerical arrays into the SLM encoder."
            )
    return out


class BaseSLMContextEncoder(nn.Module, ABC):
    """Abstract base class for semantic context encoders."""

    backend_id: str = "abstract"
    is_mock: bool = False

    def __init__(
        self,
        d_slm: int = 896,
        d_diff: int = 128,
        pooling_strategy: str = "mean",
        freeze_backbone: bool = True,
        use_layer_norm: bool = True,
        use_projection: bool = True,
        projection_seed: Optional[int] = None,
        *,
        d_context: Optional[int] = None,
    ):
        super().__init__()
        resolved_d_context = int(d_context) if d_context is not None else int(d_diff)
        if d_context is not None and d_diff != 128 and int(d_context) != int(d_diff):
            raise ValueError(
                f"Conflicting projected semantic dimensions: d_context={d_context} vs d_diff={d_diff}."
            )
        if d_slm <= 0 or resolved_d_context <= 0:
            raise ValueError(
                f"Dimensions must be positive, got d_slm={d_slm}, d_context={resolved_d_context}."
            )
        self.d_slm = int(d_slm)
        self.d_context = resolved_d_context
        self.d_diff = resolved_d_context  # Legacy alias retained for backward compatibility
        self.pooling_strategy = str(pooling_strategy).lower().strip()
        self.freeze_backbone = bool(freeze_backbone)
        self.use_layer_norm = bool(use_layer_norm)
        self.use_projection = bool(use_projection)
        self.projection_seed = int(projection_seed) if projection_seed is not None else None

        if self.pooling_strategy not in ("mean", "last_token", "attention_pool"):
            raise ValueError(f"Unsupported pooling strategy: {self.pooling_strategy}")

        if self.use_projection:
            self.projection: nn.Module = nn.Linear(self.d_slm, self.d_context, bias=True)
            self.layer_norm: nn.Module = nn.LayerNorm(self.d_context) if self.use_layer_norm else nn.Identity()
        else:
            self.projection = nn.Identity()
            self.layer_norm = nn.LayerNorm(self.d_slm) if self.use_layer_norm else nn.Identity()

        if self.pooling_strategy == "attention_pool":
            self.pool_query = nn.Parameter(torch.empty(1, 1, self.d_slm))
        else:
            self.register_parameter("pool_query", None)

        self._reset_head_parameters()

    def _reset_head_parameters(self) -> None:
        if self.projection_seed is not None:
            gen = torch.Generator()
            gen.manual_seed(self.projection_seed)
            if isinstance(self.projection, nn.Linear):
                bound = self.d_slm ** -0.5
                with torch.no_grad():
                    self.projection.weight.uniform_(-bound, bound, generator=gen)
                    if self.projection.bias is not None:
                        self.projection.bias.uniform_(-bound, bound, generator=gen)
            if self.pool_query is not None:
                with torch.no_grad():
                    self.pool_query.normal_(mean=0.0, std=0.02, generator=gen)
        else:
            if self.pool_query is not None:
                with torch.no_grad():
                    self.pool_query.normal_(mean=0.0, std=0.02)

    @property
    def native_embedding_dim(self) -> int:
        return self.d_slm

    @property
    def projected_context_dim(self) -> int:
        return self.d_context

    @property
    def output_dim(self) -> int:
        return self.d_context if self.use_projection else self.d_slm

    def get_projection_digest(self) -> Optional[str]:
        """Compute SHA-256 digest of projection/LayerNorm parameters for cache-key safety."""
        if not self.use_projection and not self.use_layer_norm and self.pool_query is None:
            return None
        hasher = hashlib.sha256()
        for name, param in sorted(self.named_parameters()):
            if name.startswith("backbone."):
                continue
            arr = param.detach().cpu().to(dtype=torch.float32).contiguous().numpy()
            hasher.update(name.encode("utf-8"))
            hasher.update(arr.tobytes())
        return hasher.hexdigest()

    @property
    @abstractmethod
    def pretrained_inference_verified(self) -> bool:
        """True strictly when real pretrained SLM weights have been loaded and executed."""

    def pool_tokens(
        self,
        token_embeddings: torch.Tensor,
        attention_mask: torch.Tensor,
    ) -> torch.Tensor:
        """Pool token representations `(B, L, d_slm)` into `(B, d_slm)` respecting `attention_mask`."""
        if token_embeddings.ndim != 3:
            raise ValueError(f"Expected 3D token_embeddings (B, L, D), got {token_embeddings.shape}")
        b, seq_len, d = token_embeddings.shape
        if attention_mask.shape != (b, seq_len):
            raise ValueError(
                f"attention_mask shape {attention_mask.shape} != expected {(b, seq_len)}"
            )

        if self.pooling_strategy == "mean":
            mask_f = (attention_mask > 0).unsqueeze(-1).to(dtype=token_embeddings.dtype)
            sum_emb = torch.sum(token_embeddings * mask_f, dim=1)
            denom = torch.clamp(mask_f.sum(dim=1), min=1e-9)
            return sum_emb / denom

        if self.pooling_strategy == "last_token":
            # Padding-side agnostic: locate the highest sequence index where attention_mask > 0
            positions = torch.arange(seq_len, device=attention_mask.device).unsqueeze(0).expand(b, seq_len)
            valid_positions = torch.where(attention_mask > 0, positions, torch.full_like(positions, -1))
            last_indices = torch.clamp(valid_positions.max(dim=1).values, min=0)
            batch_indices = torch.arange(b, device=token_embeddings.device)
            return token_embeddings[batch_indices, last_indices]

        if self.pooling_strategy == "attention_pool":
            assert self.pool_query is not None
            q = self.pool_query.to(device=token_embeddings.device, dtype=token_embeddings.dtype).expand(b, -1, -1)
            scores = torch.bmm(q, token_embeddings.transpose(1, 2)) / (d ** 0.5)
            scores = scores.masked_fill((attention_mask == 0).unsqueeze(1), -1e9)
            attn_weights = F.softmax(scores, dim=-1)
            return torch.bmm(attn_weights, token_embeddings).squeeze(1)

        raise ValueError(f"Unknown pooling strategy: {self.pooling_strategy}")

    def project_context(self, z_raw: torch.Tensor) -> torch.Tensor:
        """Apply optional projection head and LayerNorm."""
        return self.layer_norm(self.projection(z_raw))

    @abstractmethod
    def encode_tokens(self, prompts: List[str]) -> Tuple[torch.Tensor, torch.Tensor]:
        """Tokenize validated prompt list and compute token hidden states `(B, L, d_slm)`."""

    @abstractmethod
    def get_provenance_metadata(self) -> Dict[str, Any]:
        """Return explicit backend, model, pooling, and dimension metadata."""

    def encode_raw(self, prompts: Sequence[str]) -> torch.Tensor:
        """Return pooled native-dimension embeddings `z_raw` of shape `(B, d_slm)`."""
        clean_prompts = _validate_prompt_list(prompts)
        token_embeddings, attention_mask = self.encode_tokens(clean_prompts)
        return self.pool_tokens(token_embeddings, attention_mask)

    def forward(self, prompts: Sequence[str]) -> torch.Tensor:
        """Map list of `B` prompt strings to conditioning tensor `(B, output_dim)`."""
        clean_prompts = _validate_prompt_list(prompts)
        token_embeddings, attention_mask = self.encode_tokens(clean_prompts)
        z_raw = self.pool_tokens(token_embeddings, attention_mask)
        return self.project_context(z_raw)

    def encode_with_provenance(self, prompts: Sequence[str]) -> SLMEncodingOutput:
        """Encode a 1D list of prompts and bundle output with provenance metadata."""
        clean_prompts = _validate_prompt_list(prompts)
        token_embeddings, attention_mask = self.encode_tokens(clean_prompts)
        z_raw = self.pool_tokens(token_embeddings, attention_mask)
        z_out = self.project_context(z_raw)
        prov = self.get_provenance_metadata()
        prov["input_prompt_count"] = len(clean_prompts)
        prov["output_shape"] = list(z_out.shape)
        prov["raw_pooled_shape"] = list(z_raw.shape)
        return SLMEncodingOutput(
            embeddings=z_out,
            raw_pooled_embeddings=z_raw,
            attention_mask=attention_mask,
            provenance=prov,
        )

    def encode_synchronized(
        self,
        station_prompts: Union[Sequence[str], Sequence[Sequence[str]]],
    ) -> SLMEncodingOutput:
        """Encode 16-station prompts `[S, D]` or batched synchronized prompts `[B, S, D]`."""
        if isinstance(station_prompts, (str, bytes, dict)):
            raise TypeError("station_prompts must be Sequence[str] (S,) or Sequence[Sequence[str]] (B, S).")
        outer = list(station_prompts)
        if len(outer) == 0:
            raise ValueError("station_prompts must be non-empty.")

        if isinstance(outer[0], str):
            res_1d = self.encode_with_provenance(outer)  # type: ignore[arg-type]
            prov = dict(res_1d.provenance)
            prov["granularity_shape_mode"] = "[S, D]"
            return SLMEncodingOutput(
                embeddings=res_1d.embeddings,
                raw_pooled_embeddings=res_1d.raw_pooled_embeddings,
                attention_mask=res_1d.attention_mask,
                provenance=prov,
            )

        b_size = len(outer)
        s_size = len(outer[0])  # type: ignore[arg-type]
        if s_size == 0:
            raise ValueError("Inner station prompt list must be non-empty.")
        flat: List[str] = []
        for b_idx, row in enumerate(outer):
            if isinstance(row, (str, bytes, dict)) or len(row) != s_size:  # type: ignore[arg-type]
                raise ValueError(f"Inconsistent station prompt count at batch index {b_idx}.")
            flat.extend(_validate_prompt_list(row))  # type: ignore[arg-type]

        res_flat = self.encode_with_provenance(flat)
        emb_3d = res_flat.embeddings.reshape(b_size, s_size, self.output_dim)
        raw_3d = res_flat.raw_pooled_embeddings.reshape(b_size, s_size, self.native_embedding_dim)
        mask_3d = res_flat.attention_mask.reshape(b_size, s_size, -1)
        prov = dict(res_flat.provenance)
        prov["output_shape"] = list(emb_3d.shape)
        prov["raw_pooled_shape"] = list(raw_3d.shape)
        prov["granularity_shape_mode"] = "[B, S, D]"
        return SLMEncodingOutput(
            embeddings=emb_3d,
            raw_pooled_embeddings=raw_3d,
            attention_mask=mask_3d,
            provenance=prov,
        )


class MockSLMContextEncoder(BaseSLMContextEncoder):
    """Deterministic SHA-256 Mock SLM Context Encoder for software & pipeline verification.

    Explicitly marked `is_mock = True` and `pretrained_inference_verified = False`.
    Must never be presented as a scientifically meaningful pretrained language-model representation.
    """

    backend_id = "mock_sha256"
    is_mock = True

    def __init__(
        self,
        d_slm: int = 896,
        d_diff: int = 128,
        pooling_strategy: str = "mean",
        freeze_backbone: bool = True,
        use_layer_norm: bool = True,
        use_projection: bool = True,
        projection_seed: int = 42,
        simulated_seq_len: int = 32,
        *,
        d_context: Optional[int] = None,
    ):
        super().__init__(
            d_slm=d_slm,
            d_diff=d_diff,
            d_context=d_context,
            pooling_strategy=pooling_strategy,
            freeze_backbone=freeze_backbone,
            use_layer_norm=use_layer_norm,
            use_projection=use_projection,
            projection_seed=projection_seed,
        )
        self.simulated_seq_len = int(simulated_seq_len)

    @property
    def pretrained_inference_verified(self) -> bool:
        return False

    def _resolve_device(self) -> torch.device:
        for param in self.parameters():
            return param.device
        return torch.device("cpu")

    def encode_tokens(self, prompts: List[str]) -> Tuple[torch.Tensor, torch.Tensor]:
        """Synthesize deterministic SHA-256 seeded token sequences on CPU without network calls."""
        clean_prompts = _validate_prompt_list(prompts)
        max_len = self.simulated_seq_len
        target_dev = self._resolve_device()

        tokens_list: List[torch.Tensor] = []
        masks_list: List[torch.Tensor] = []

        for p in clean_prompts:
            digest = hashlib.sha256(p.encode("utf-8")).digest()
            seed = int.from_bytes(digest[:8], "big") & 0x7FFFFFFFFFFFFFFF
            gen = torch.Generator(device="cpu")
            gen.manual_seed(seed)
            seq = torch.randn(max_len, self.d_slm, generator=gen, dtype=torch.float32)

            active_len = min(max_len, max(8, (digest[8] % (max_len - 7)) + 8))
            mask = torch.zeros(max_len, dtype=torch.long)
            mask[:active_len] = 1

            tokens_list.append(seq)
            masks_list.append(mask)

        token_embeddings = torch.stack(tokens_list, dim=0).to(target_dev)
        attention_mask = torch.stack(masks_list, dim=0).to(target_dev)

        if self.freeze_backbone:
            token_embeddings = token_embeddings.detach()

        return token_embeddings, attention_mask

    def get_provenance_metadata(self) -> Dict[str, Any]:
        dev = self._resolve_device()
        return {
            "backend_id": self.backend_id,
            "encoder_class": self.__class__.__name__,
            "is_mock": True,
            "pretrained_inference_verified": False,
            "scientific_validity": "software_verification_only_not_pretrained_lm",
            "model_identifier": "mock://sha256-deterministic",
            "revision": "1.0.0",
            "projection_seed": self.projection_seed,
            "projection_ownership": "deterministic_random_test_projection_not_trained_adapter",
            "projection_digest": self.get_projection_digest(),
            "pooling_strategy": self.pooling_strategy,
            "max_length": self.simulated_seq_len,
            "native_embedding_dim": self.native_embedding_dim,
            "projected_context_dim": self.projected_context_dim,
            "output_dim": self.output_dim,
            "use_projection": self.use_projection,
            "freeze_backbone": self.freeze_backbone,
            "dtype": "torch.float32",
            "device": str(dev),
            "dimension_reconciliation_note": (
                "Provisional default d_context=128 (CPU-friendly); 512 retained as experimental alternative."
            ),
        }


class HuggingFaceSLMContextEncoder(BaseSLMContextEncoder):
    """Offline-safe HuggingFace pretrained SLM Context Encoder wrapper.

    Enforces:
    - `local_files_only=True` by default so unauthorized weight downloads cannot occur.
    - `trust_remote_code=False` by default so arbitrary remote Python code is never executed.
    - Explicit failure when local weights are unavailable (zero silent fallback to mock).
    """

    backend_id = "huggingface_pretrained"
    is_mock = False

    def __init__(
        self,
        model_name_or_path: Union[str, Path] = "Qwen/Qwen2.5-0.5B",
        *,
        revision: Optional[str] = None,
        local_files_only: bool = True,
        trust_remote_code: bool = False,
        d_slm: Optional[int] = None,
        d_diff: int = 128,
        d_context: Optional[int] = None,
        pooling_strategy: str = "mean",
        freeze_backbone: bool = True,
        use_layer_norm: bool = True,
        use_projection: bool = True,
        projection_seed: Optional[int] = None,
        torch_dtype: Optional[torch.dtype] = None,
        device: Optional[Union[str, torch.device]] = None,
        max_length: int = 512,
        is_trusted_pretrained_artifact: bool = False,
    ):
        if trust_remote_code:
            raise ValueError(
                "trust_remote_code=True is prohibited by repository security policy; "
                "use standard native transformers architectures only."
            )
        model_str = str(model_name_or_path)
        resolved_d_slm = int(d_slm) if d_slm is not None else KNOWN_SLM_HIDDEN_DIMS.get(model_str, 896)

        super().__init__(
            d_slm=resolved_d_slm,
            d_diff=d_diff,
            d_context=d_context,
            pooling_strategy=pooling_strategy,
            freeze_backbone=freeze_backbone,
            use_layer_norm=use_layer_norm,
            use_projection=use_projection,
            projection_seed=projection_seed,
        )
        self.model_name = model_str
        self.revision = revision
        self.local_files_only = bool(local_files_only)
        self.trust_remote_code = False
        self.max_length = int(max_length)
        self.target_device = torch.device(device) if device is not None else torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )
        self.torch_dtype = torch_dtype or torch.float32
        self._is_trusted_pretrained_artifact = bool(is_trusted_pretrained_artifact)

        self.tokenizer: Any = None
        self.backbone: Any = None
        self._is_loaded: bool = False
        self._has_executed_forward: bool = False

    @property
    def pretrained_inference_verified(self) -> bool:
        return bool(self._is_loaded and self._has_executed_forward and self._is_trusted_pretrained_artifact)

    def load_model(self) -> None:
        """Load local HuggingFace tokenizer and frozen backbone weights without network calls."""
        if self._is_loaded:
            return

        candidate_path = Path(self.model_name)
        if ("/" in self.model_name or self.model_name.startswith(".")) and candidate_path.suffix == "":
            # If caller explicitly passed an existing or clearly local path prefix, check early
            if self.model_name.startswith(("/", "./", "../")) and not candidate_path.exists():
                raise FileNotFoundError(
                    f"Local pretrained SLM directory does not exist: {candidate_path}. "
                    "Silent fallback to MockSLMContextEncoder is disabled."
                )

        from transformers import AutoModel, AutoTokenizer

        try:
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                revision=self.revision,
                local_files_only=self.local_files_only,
                trust_remote_code=False,
            )
            if self.tokenizer.pad_token is None:
                if self.tokenizer.eos_token is not None:
                    self.tokenizer.pad_token = self.tokenizer.eos_token
                elif self.tokenizer.unk_token is not None:
                    self.tokenizer.pad_token = self.tokenizer.unk_token
            self.tokenizer.padding_side = "right"

            self.backbone = AutoModel.from_pretrained(
                self.model_name,
                revision=self.revision,
                local_files_only=self.local_files_only,
                trust_remote_code=False,
                dtype=self.torch_dtype,
            ).to(self.target_device)
        except (OSError, ValueError) as exc:
            raise FileNotFoundError(
                f"Unable to load pretrained SLM '{self.model_name}' (revision={self.revision!r}, "
                f"local_files_only={self.local_files_only}): {exc}. "
                "No local pretrained weights are available and silent fallback to mock encoding is prohibited."
            ) from exc

        actual_hidden = getattr(self.backbone.config, "hidden_size", None)
        if actual_hidden is not None and int(actual_hidden) != self.d_slm:
            raise ValueError(
                f"Loaded backbone hidden_size ({actual_hidden}) != configured d_slm ({self.d_slm}) "
                f"for '{self.model_name}'. Pass d_slm={actual_hidden} explicitly."
            )

        self.to(self.target_device)
        if self.freeze_backbone:
            for param in self.backbone.parameters():
                param.requires_grad = False
            self.backbone.eval()

        self._is_loaded = True

    def encode_tokens(self, prompts: List[str]) -> Tuple[torch.Tensor, torch.Tensor]:
        """Tokenize prompts and execute backbone forward pass in evaluation/inference mode."""
        clean_prompts = _validate_prompt_list(prompts)
        if not self._is_loaded:
            raise RuntimeError(
                f"HuggingFaceSLMContextEncoder('{self.model_name}') is not loaded. "
                "Call encoder.load_model() with verified local model artifacts first; "
                "silent fallback to MockSLMContextEncoder is prohibited."
            )

        encoded = self.tokenizer(
            clean_prompts,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        encoded = {k: v.to(self.target_device) for k, v in encoded.items()}

        if self.freeze_backbone:
            self.backbone.eval()
            with torch.no_grad():
                outputs = self.backbone(**encoded)
                token_embeddings = outputs.last_hidden_state.detach().clone()
        else:
            outputs = self.backbone(**encoded)
            token_embeddings = outputs.last_hidden_state

        self._has_executed_forward = True
        return token_embeddings.to(dtype=torch.float32), encoded["attention_mask"]

    def get_provenance_metadata(self) -> Dict[str, Any]:
        return {
            "backend_id": self.backend_id,
            "encoder_class": self.__class__.__name__,
            "is_mock": False,
            "is_loaded": self._is_loaded,
            "pretrained_inference_verified": self.pretrained_inference_verified,
            "scientific_validity": (
                "pretrained_lm_verified"
                if self.pretrained_inference_verified
                else "unverified_no_trusted_local_pretrained_weights_executed"
            ),
            "model_identifier": self.model_name,
            "revision": self.revision,
            "local_files_only": self.local_files_only,
            "trust_remote_code": self.trust_remote_code,
            "projection_seed": self.projection_seed,
            "projection_ownership": (
                "untrained_random_projection_requires_phase_4c_training"
                if self.use_projection
                else "identity_no_projection"
            ),
            "projection_digest": self.get_projection_digest(),
            "pooling_strategy": self.pooling_strategy,
            "max_length": self.max_length,
            "native_embedding_dim": self.native_embedding_dim,
            "projected_context_dim": self.projected_context_dim,
            "output_dim": self.output_dim,
            "use_projection": self.use_projection,
            "freeze_backbone": self.freeze_backbone,
            "dtype": str(self.torch_dtype),
            "device": str(self.target_device),
            "dimension_reconciliation_note": (
                "Provisional default d_context=128 (CPU-friendly); 512 retained as experimental alternative."
            ),
        }


def create_slm_encoder(
    backend: str = "mock",
    *,
    eager_load: bool = False,
    **kwargs: Any,
) -> BaseSLMContextEncoder:
    """Explicit backend factory preventing accidental or silent fallback between real and mock encoders."""
    b_norm = str(backend).strip().lower()
    if b_norm in ("mock", "mock_sha256"):
        return MockSLMContextEncoder(**kwargs)
    if b_norm in ("huggingface", "huggingface_pretrained", "hf", "real"):
        enc = HuggingFaceSLMContextEncoder(**kwargs)
        if eager_load:
            enc.load_model()
        return enc
    raise ValueError(
        f"Unknown SLM encoder backend '{backend}'. Expected 'mock' or 'huggingface'."
    )
