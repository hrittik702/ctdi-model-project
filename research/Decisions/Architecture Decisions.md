# Architecture Decision Records

---

## Decision A01: Adoption of Small Language Model (SLM) Context Conditioning

- **Date**: 2026-09-12
- **Status**: **`ACCEPTED`**

### Context
Standard deep imputation models (CTDI, CSDI, SAITS) operate strictly on numerical tensor floats. In extreme missingness ($70\%$), numerical representations alone often collapse to climatological means because the local numerical covariance is obliterated.

### Evidence
Meteorological and urban processes are characterized by discrete synoptic regimes (e.g., "winter continental monsoon transport", "stagnant urban inversion"). Small Language Models (SLMs, e.g., Phi-3-Mini, Gemma-2B, Llama-3.2-1B) possess rich pre-trained representations of atmospheric, physical, and spatial concepts.

### Decision
Condition the reverse diffusion process on a dense semantic context vector $\mathbf{z}_C$ synthesized by an SLM from structured natural-language descriptions of 24-hour weather and traffic conditions.

### Alternatives Considered
1. *Pure numerical concatenation*: Concatenate weather floats directly into the diffusion state.
2. *Large Foundation LLMs (e.g., GPT-4o / Claude 3.5 Sonnet via API)*: Too computationally expensive, non-reproducible, and introduces high API latency.

### Why Alternatives Were Rejected
Tabular concatenation lacks high-level regime abstraction; cloud LLMs are too slow and expensive for batch training on $26,000+$ windows. Lightweight SLMs run locally with sub-millisecond inference per window.

### Consequences
Requires building a deterministic `EnvironmentalContextBuilder` and maintaining an SLM inference pipeline during training.

### Revisit Conditions
If empirical ablations show $\mathbf{z}_C$ does not improve over tabular concatenation.

---

## Decision A02: Conditional Denoising Diffusion Probabilistic Model (DDPM) Backbone

- **Date**: 2026-09-12
- **Status**: **`ACCEPTED`**

### Context
Selecting the generative architecture for missing air pollution imputation: GANs, VAEs, or Score-Based Diffusion.

### Evidence
1. GANs suffer from mode collapse and training instability on spatial-temporal time-series.
2. VAEs produce blurry, over-smoothed imputations due to variational bottleneck constraints and single-step latent sampling.
3. Diffusion models (CSDI, Tashiro et al. 2021; PriSTI, Du et al. 2023) achieve state-of-the-art results on continuous time-series, providing sharp sample diversity and calibrated uncertainty quantification (CRPS).

### Decision
Adopt a conditional Denoising Diffusion Probabilistic Model (DDPM) operating on 24-hour multi-modal window slices $[B, 16, 24, 13]$.

### Alternatives Considered
Spatial-Temporal VAE, Conditional GAN, Deterministic Transformer (CTDI).

### Why Alternatives Were Rejected
Diffusion models inherently generate full posterior distributions rather than single point estimates, enabling critical prediction intervals for public health applications.

### Consequences
Inference requires multiple sampling steps (e.g., 50 diffusion steps), increasing test-time latency compared to single-pass deterministic models.

### Revisit Conditions
If fast-sampling diffusion techniques (e.g., DDIM or flow matching) can reduce sampling steps to $<10$.

---

## Decision A03: Decoupled Spatial Graph and Temporal Transformer Denoising Layers

- **Date**: 2026-09-13
- **Status**: **`ACCEPTED`**

### Context
Joint spatio-temporal attention across $S = 16$ stations, $K = 24$ hours, and $C = 13$ channels requires evaluating attention over $16 \times 24 = 384$ tokens, which can blur spatial vs. temporal inductive biases.

### Evidence
PriSTI (Du et al., KDD 2023) and CTDI (Yu et al., IEEE TBD 2025) demonstrate that decoupling spatial representation (via distance graph priors) from temporal representation (via self-attention) yields superior inductive bias and lower computational overhead.

### Decision
Structure each residual denoising block with:
1. Spatial Graph Convolution / Spatial Attention using the verified Haversine distance matrix.
2. Temporal Self-Attention over the 24-hour sequence.
3. Adaptive Layer Normalization (AdaLN) or Cross-Attention conditioned on SLM context $\mathbf{z}_C$.

### Alternatives Considered
Full 2D spatio-temporal flattened self-attention.

### Why Alternatives Were Rejected
Flattened attention destroys physical inductive biases and increases parameter count unnecessarily.

### Consequences
Clean, modular layer architecture in PyTorch.

### Revisit Conditions
None expected.

---

## Phase 4B-R.5 Context & Encoder Governance Reconciliation (`2026-11-29`)

- **Context Input & Ablation Parity**: `src/context/` obeys the exact feature boundaries of `configs/hong_kong_dataset_contract.json` (`hk-b` 11-channel default, `hk-a` 5-channel pollution-only, `hk-c` 13-channel harbour-tunnel proxy, `hk-c-local-mask-v1` >10 km masked) via [hk_context_contract_v1.json](../../configs/hk_context_contract_v1.json). Semantic encoding never accesses excluded features or `target_physical`.
- **Mock vs. Real SLM Status**: `MockSLMContextEncoder` (`is_mock=True`) is strictly for deterministic software verification. `HuggingFaceSLMContextEncoder` (`local_files_only=True`, zero silent fallback) remains **`NOT VERIFIED`** for actual pretrained SLM inference until trusted local model weights are provisioned.
- **Hypothesis & Deferred Decisions**: Whether SLM semantic embeddings improve imputation over numerical meteorological/missingness conditioning remains an untested hypothesis for Phase 4C controlled ablations. Final conditioning dimension reconciliation (`d_diff = 128` vs `d_context = 512`) and `[B, 16, D]` vs `[B, D]` AdaLN wiring are deferred to **Phase 4B-R.6**.

---

## Phase 4B-R.6 Authoritative Architecture, Loss & Application Reconciliation (`2026-11-29`)

- **Supersession of Decision A02 13-Channel Target State**: Decision A02's historical statement ("operating on 24-hour multi-modal window slices `[B, 16, 24, 13]`") is refined by [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json): numerical observation conditioning takes `(x_observed, M_observed)` of shape `[B, 16, 24, C]` (`C = 11` default under `hk-b`), while the diffusion state and supervised targets cover **strictly the 5 criteria pollutants `[B, 16, 24, 5]`** (`PM2.5`, `PM10`, `NO2`, `SO2`, `O3`).
- **Provisional Embedding & Granularity Contract**: Distinct dimensions (`d_slm`, `d_context`, `d_model`, `d_head`, `d_num_context`, `d_cond`) are standardized with **provisional CPU-friendly defaults** `d_context = 128` (`512` retained as experimental alternative; native `d_slm` passthrough preserved) and **station-level `[B, 16, D_context]`** primary conditioning (`regional [B, D_context]` and `hierarchical_station_plus_regional` preserved as explicit experimental alternatives without silent broadcast mislabeling). Frozen SLM backbones run under `torch.no_grad()` returning detached tensors so gradients flow into trainable projection adapters in Phase 4C-2.
- **Mask & Physical Loss Corrections**: Standardized Boolean masks (`M_natural`, `M_hide`, `M_observed = M_natural AND NOT M_hide`, `M_target = M_natural AND M_hide AND target_selector`) supersede `1 - M_eval`. Non-negativity regularization applies strictly after differentiable PyTorch inverse Z-score (`x_phys = x_norm * sigma + mu`, `mean(ReLU(-x_phys)^2)`). Universal daytime `NO2–O3` negative-correlation regularization (`L_photo`) is empirically invalidated (`35.8%` of HK daytime train windows exceed `-0.3`; `22.3%` have $r > 0$) and classified as **`heuristic_experimental_disabled_by_default`** (`lambda_photo = 0.0`).
- **Truthful Application & Capability Gating**: FastAPI (`api.py`) enforces `SafeJSONResponse` (`NaN`/`+/-Inf` $\to$ `null`, `0.0` preserved), authoritative `window_metadata.parquet` lookup in `Asia/Hong_Kong` (`+08:00`) with HTTP `404` rejection of purged buffer windows, `/api/capabilities` discovery, and HTTP `501` gating on all unimplemented Phase 4C inference/benchmark endpoints.
