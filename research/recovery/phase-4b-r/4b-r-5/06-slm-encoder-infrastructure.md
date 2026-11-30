# Phase 4B-R.5 — SLM Encoder Infrastructure (`Step K`)

## 1. Encoder Architecture & Explicit Backend Separation (`src/context/slm_encoder.py`)
`BaseSLMContextEncoder` maps serialized prompt strings (`Sequence[str]`, rejecting raw dicts/tensors) into pooled backbone representations `z_raw` (`R^d_slm`) and optional projected conditioning vectors `z_C` (`R^d_diff`). It never predicts pollutant concentrations directly.

| Property | `MockSLMContextEncoder` | `HuggingFaceSLMContextEncoder` |
| :--- | :--- | :--- |
| **`backend_id`** | `"mock_sha256"` | `"huggingface_pretrained"` |
| **`is_mock`** | **`True`** | **`False`** |
| **Token Synthesis / Loading** | SHA-256 digest seeded `torch.Generator("cpu")` + `projection_seed=42` | `AutoTokenizer` + `AutoModel` (`local_files_only=True`, `trust_remote_code=False`) |
| **Silent Fallback on Failure** | N/A | **Prohibited** (raises `FileNotFoundError` / `RuntimeError`) |
| **Local Weights Present** | Not required | **None found on disk** (`~/.cache/huggingface` absent) |
| **Pretrained Inference Status** | `False` (software verification only) | **`NOT VERIFIED`** (`pretrained_inference_verified == False`) |

---

## 2. Tokenization, Pooling & Determinism Improvements
1. **Cross-Instance Mock Determinism**: `projection_seed=42` initializes `self.projection` (`nn.Linear`) and `self.pool_query` via a local `torch.Generator`, guaranteeing identical outputs across independent `MockSLMContextEncoder()` instances without mutating global PyTorch RNG state while keeping `projection` gradients active when needed.
2. **Padding-Side-Safe `last_token` Pooling**: Replaced `attention_mask.sum(dim=1) - 1` (which broke under left-padding) with position-index maximization over `attention_mask > 0`, ensuring both left-padded and right-padded sequences select the exact final valid token.
3. **Offline & Code-Execution Safety**: `HuggingFaceSLMContextEncoder` defaults `local_files_only=True`, explicitly rejects `trust_remote_code=True` (`ValueError`), enforces `backbone.eval()` and `torch.inference_mode()` when `freeze_backbone=True`, and checks `backbone.config.hidden_size == d_slm`.

---

## 3. Output Dimensions & Deferred Phase 4B-R.6 Reconciliation
- `native_embedding_dim` (`d_slm`): Exposed explicitly (`896` for `Qwen/Qwen2.5-0.5B`, `1536` for `Qwen/Qwen2.5-1.5B`, `2048` for `Llama-3.2-1B`, `3072` for `Phi-3-mini-4k-instruct`).
- `output_dim`: Equals `d_diff` (`128` current default) when `use_projection=True`, or `d_slm` when `use_projection=False` (also exposed directly via `SLMEncodingOutput.raw_pooled_embeddings`).
- **Deferred Architecture Conflict**: `System Architecture.md` cites `d_context = 512` whereas `SLM Context Architecture.md` and `slm_encoder.py` use `d_diff = 128`. Both dimensions and `[B, 16, D]` vs `[B, D]` conditioning granularity remain configurable and are explicitly deferred to **Phase 4B-R.6**.
