# Phase 4B-R.6 — Embedding Dimensions & Spatial Conditioning Specification (`Steps C & D`)

## 1. Reconciled Dimension Terminology (`EmbeddingDimensionSpec`)

Historical documents ambiguously overloaded `d_context` (`512`) and `d_diff` (`128`). Phase 4B-R.6 establishes six distinct, independently configurable symbols in [`src/architecture/contract.py`](../../../../src/architecture/contract.py):

| Symbol | Formal Definition | Provisional Default | Experimental Alternatives | Notes & Constraints |
| :--- | :--- | :---: | :---: | :--- |
| **`d_slm`** | Native pretrained language-model hidden dimension | Model-dependent (e.g., `896` reported for `Qwen/Qwen2.5-0.5B`) | `1536` (`Qwen2.5-1.5B`), `2048` (`Llama-3.2-1B`), `3072` (`Phi-3-mini`) | Determined from trusted `config.json` when local weights exist; local `Qwen/Qwen2.5-0.5B` `896` value is **NOT VERIFIED** by actual inference yet. |
| **`d_context`** | Projected semantic context dimension consumed by conditioning heads | **`128`** *(provisional CPU-friendly default)* | **`512`**, or native passthrough (`d_slm` when `use_projection=False`) | **Provisional engineering recommendation — NOT an empirically validated optimum.** Never hardcoded into downstream modules. Backward-compatible `d_diff` alias preserved in `slm_encoder.py`. |
| **`d_model`** | Spatial-temporal denoiser internal residual feature dimension | **`128`** | `64`, `256` | Must be divisible by `n_heads`. |
| **`n_heads` / `d_head`** | Multi-head attention head count & per-head dimension | `n_heads = 4`, **`d_head = 32`** | `d_head = d_model // n_heads` | Validated by `EmbeddingDimensionSpec`. |
| **`d_num_context`** | Numerical observation + observation-mask + diffusion-step encoding dimension | **`128`** | Independent of `d_context` | Separates numerical covariate features from semantic SLM embeddings. |
| **`d_cond`** | Final fused conditioning dimension fed to AdaLN / FiLM modulation layers | **`128`** | Matches conditioning projection output | Combines semantic conditioning `W_ctx z_context` and diffusion step embedding `e_k`. |

---

## 2. Projection Ownership & Gradient Isolation Contract

To resolve ambiguity over whether the SLM projection head is frozen, deterministic, pretrained, or trainable:

1. **Frozen Pretrained SLM Backbone (`requires_grad = False`)**: Executed strictly under `with torch.no_grad():` in `HuggingFaceSLMContextEncoder.encode_tokens()`, returning `outputs.last_hidden_state.detach().clone()`. Replacing Phase 4B-R.5's `torch.inference_mode()` with `torch.no_grad()` fixed a real PyTorch autograd failure (`RuntimeError: Inference tensors cannot be saved for backward` when a downstream trainable `nn.Linear` receives cloned inference tensors).
2. **Detached Native Pooled Embedding (`z_raw_slm`)**: Float32 tensor (`[B, 16, d_slm]` or `[B, d_slm]`) with `is_inference() == False` and `requires_grad == False`, enabling safe caching of frozen SLM features when dataset inputs and prompt/config digests match.
3. **Trainable Semantic Projection Adapter (`projection`)**: `nn.Linear(d_slm, d_context)` + `nn.LayerNorm(d_context)` owned jointly with the Phase `4C-2` imputation model. In the current codebase (before Phase `4C-2` training), the mock/untrained projection is a **deterministic software-testing initialization** (`projection_seed=42`, identity digested via `get_projection_digest()`) — it MUST NOT be represented as a trained semantic adapter.
4. **End-to-End Gradient Path (Phase `4C-2`)**:
   $$\mathcal{L}_{\text{total}} \xrightarrow{\nabla_{\theta_{\text{diff}}}} \text{Denoiser}(\theta_{\text{diff}}) \xrightarrow{\nabla_{\phi_{\text{proj}}}} \text{Projection / Conditioning Adapter}(\phi_{\text{proj}}) \dashrightarrow \text{stops cleanly at detached } \mathbf{z}_{\text{raw}}$$

---

## 3. Spatial Conditioning Granularity (`Step D`)

| Granularity Identifier | Tensor Shape | Default / Status | Explicit Rules & Prohibition |
| :--- | :---: | :---: | :--- |
| **`station_level`** | **`[B, 16, D_context]`** | **Primary Provisional Default** | Preserves per-station meteorological, microclimatic (roadside vs rural Tap Mun), and station missingness narratives across all `16` stations in canonical order `[66, 69, ..., 83]`. |
| **`regional`** | `[B, D_context]` | Explicit Experimental Alternative | Encodes one 16-station Hong Kong summary prompt per synchronized group; lower token/SLM compute ($16\times$ fewer SLM calls). Must be explicitly selected (`granularity="regional"`). |
| **`regional_broadcast`** | `[B, 16, D_context]` | Explicit Alias Only | Forbidden to mislabel a constant broadcast regional vector as `station_level`; validated explicitly when tested. |
| **`hierarchical_station_plus_regional`** | Station `[B, 16, D_context]` + Regional `[B, D_context]` | Optional Phase `4C-2` Ablation | Documented as a future ablation only; **not** a mandatory dependency prior to evaluating simpler station (`E8a`) vs regional (`E8b`) interfaces. |

---

## 4. Planned Future Fusion Mechanisms (Specification Only — Unimplemented in Phase 4B-R.6)

| Mechanism | Role | Tensor Shapes & Temporal Broadcast Rule | Trade-Offs |
| :--- | :---: | :--- | :--- |
| **1. Adaptive Layer Normalization (AdaLN / FiLM)** | **Primary Planned Mechanism** | `c_{b,s} = W_ctx z_{station,b,s} + e_{k,b} -> [B, 16, d_cond]`; expanded across hour axis **only** (`unsqueeze(2)`) $\to [B, 16, 1, d_{\text{model}}]$ to shift/scale $\mathbf{H} \in \mathbb{R}^{B \times 16 \times 24 \times d_{\text{model}}}$. Zero-initialized gate heads preserve identity behavior at step 0. | Minimal memory overhead; preserves strict 1-to-1 station alignment $s \in \{0,\dots,15\}$ across all `24` hourly tokens without mixing stations prematurely in conditioning. |
| **2. Per-Station Cross-Attention** | **Experimental Alternative** | Queries $\mathbf{H}_{b,s} \in \mathbb{R}^{B \times 24 \times d_{\text{model}}}$ attend specifically to station-matched token states $\mathbf{H}_{\text{slm}, b, s} \in \mathbb{R}^{B \times L \times d_{\text{slm}}}$. | Expressive token-level grounding (e.g. peak hours interacting with specific prompt clauses), at $L\times$ higher KV memory cost (`~16 x L` states per sample). |
| **3. Concatenation + `1x1` Projection** | **Experimental Alternative** | Expand `z_station[:, :, None, :].expand(B, 16, 24, D_context)` and concatenate with numerical encoder features `[B, 16, 24, d_num_context]`, projected via `1x1` linear layer to `d_model`. | Simple additive/multiplicative baseline; loses multiplicative scale-gate expressivity of AdaLN unless followed by nonlinear layers. |
