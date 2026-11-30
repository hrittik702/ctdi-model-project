# End-to-End System Architecture

> [!IMPORTANT]
> **Phase 4B-R.6 Authoritative Architecture Reconciliation (`2026-11-29`):**
> The historical conceptual draft in Sections 1–2 below (`X_0 in R^{16 x 24 x 13}`, `x_0 = X_0 odot M_eval`, `z_C in [B, 512]`, `[B, 16, 24, 13]` output) is **superseded** by [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json) and `src/architecture/contract.py`:
> 1. **Component Implementation Status**: Dataset loading (`src/dataset/`), spatial metadata (`[16, 16]` Haversine km), leakage-safe context extraction (`src/context/`), `MockSLMContextEncoder` (`is_mock=True`), and the FastAPI/React dataset exploration app are **implemented and verified**. `HuggingFaceSLMContextEncoder` is **implemented but unverified** for real pretrained inference (no local weights in workspace). **All baseline, CTDI, and conditional diffusion models (`src/models/`) and benchmark evaluation metrics (`src/evaluation/metrics.py`) remain UNIMPLEMENTED (`planned` for Phase 4C-0 / 4C-1 / 4C-2).**
> 2. **Canonical Numerical & Target Tensors**: Model-visible numerical input is `x_observed` $\in \mathbb{R}^{B \times 16 \times 24 \times C}$ paired with `M_observed` $\in \{0,1\}^{B \times 16 \times 24 \times C}$ (`C = 11` default under `hk-b`, `C = 5` under `hk-a`, `C = 13` under `hk-c`). Future diffusion states and supervised targets cover **strictly the 5 criteria pollutants** (`PM2.5`, `PM10`, `NO2`, `SO2`, `O3`) with shape **`[B, 16, 24, 5]`** — auxiliary meteorological/traffic channels never enter diffusion prediction targets.
> 3. **Distinct Embedding Terminology & Provisional Defaults**:
>    - `d_slm`: Native pretrained SLM hidden size (determined from trusted model config; e.g., `896` reported for `Qwen/Qwen2.5-0.5B`, unverified locally).
>    - `d_context`: Projected semantic context dimension — **`128` provisional CPU-friendly engineering default** (`512` retained as an explicit experimental alternative; native `d_slm` passthrough preserved). *Not an approved claim of scientific optimality.*
>    - `d_model = 128`, `n_heads = 4`, `d_head = 32`, `d_num_context = 128`, `d_cond = 128` (all configurable independently).
> 4. **Spatial Conditioning Granularity**: Primary provisional contract is **station-level semantic conditioning `[B, 16, D_context]`** (`16` station prompts per synchronized group). Regional `[B, D_context]` and hierarchical station+regional conditioning are preserved as explicit experimental alternatives without silent broadcast mislabeling.

## Reconciled Logical Architecture & Implementation Status (`Phase 4B-R.6`)

```mermaid
flowchart TD
    subgraph VerifiedData["Implemented & Verified Data / Context Layer"]
        DS["HongKongSpatialTemporalDataset<br/>(hk-b default: 11ch, 418,992 active windows)"]
        MASK["Canonical Mask Boundary<br/>M_observed = M_natural AND NOT M_hide<br/>M_target = M_natural AND M_hide (5 pollutants)"]
        SPAT["HongKongSpatialContract<br/>16 Stations + [16, 16] Haversine km"]
        CTX["EnvironmentalContextBuilder v2.1<br/>Leak-free model-visible physical prompts"]
        MOCK["MockSLMContextEncoder (is_mock=True)<br/>Software verification only"]
    end

    subgraph UnverifiedSLM["Implemented, Pretrained Inference Unverified"]
        HF["HuggingFaceSLMContextEncoder<br/>Frozen backbone (torch.no_grad, local_files_only=True)<br/>No local weights in workspace"]
    end

    subgraph Planned4C["Planned for Phase 4C (Unimplemented)"]
        PROJ["Trainable Semantic Projection Adapter<br/>d_slm -> d_context (128 default / 512 alt)"]
        BASE["Phase 4C-0 Baselines & HK CTDI<br/>Mean, Interp, IDW/KNN, BRITS, HK-CTDI"]
        DIFF["Phase 4C-1 / 4C-2 Conditional Diffusion<br/>Spatial GCN + Temporal Transformer + AdaLN"]
        LOSS["Differentiable Physical Loss & Phase 4C-0 Metrics<br/>Masked MSE on M_target + ReLU(-x_phys)^2<br/>(L_photo disabled by default)"]
    end

    DS --> MASK
    DS --> SPAT
    MASK -->|"x_observed [B,16,24,C] + M_observed"| BASE
    MASK -->|"x_observed [B,16,24,C] + M_observed"| DIFF
    MASK -->|"x_physical_observed (masked)"| CTX
    CTX --> MOCK
    CTX --> HF
    HF -->|"Detached z_raw [B,16,d_slm]"| PROJ
    PROJ -->|"z_station [B,16,D_context]"| DIFF
    SPAT -->|"D [16,16]"| DIFF
    DIFF -->|"x_hat_0 [B,16,24,5]"| LOSS
    BASE -->|"x_hat [B,16,24,5]"| LOSS
```

## Reconciled Canonical Tensor-Flow Diagram (`hk-b` Default, `C = 11`)

```mermaid
flowchart LR
    XOBS["x_observed<br/>[B, 16, 24, C] float32<br/>(Z-score, NaN->0 via torch.where)"] --> NUM["Numerical Encoder<br/>(Planned Phase 4C-1)<br/>[B, 16, 24, d_num_context]"]
    MOBS["M_observed<br/>[B, 16, 24, C] uint8"] --> NUM
    XPHYS["x_physical_observed<br/>[B, 16, 24, C] physical"] --> SER["Context Serializer<br/>16 station prompts / item"]
    SER --> SLM["Frozen SLM Backbone<br/>z_raw: [B, 16, d_slm]"]
    SLM --> ADJ["Trainable Projection<br/>z_context: [B, 16, D_context]<br/>(D_context=128 default)"]
    NOISE["Noisy Pollutant State x_k<br/>[B, 16, 24, 5] float32"] --> DEN["Spatial-Temporal Denoiser<br/>H: [B, 16, 24, d_model=128]"]
    DIST["Distance Matrix D<br/>[16, 16] km"] --> DEN
    NUM --> DEN
    ADJ -->|"Broadcast time only<br/>[B, 16, 1, D_context]"| DEN
    DEN --> PRED["Pollutant Output<br/>eps_hat or x_hat_0: [B, 16, 24, 5]"]
    PRED --> INV["Inverse Z-Score (PyTorch)<br/>x_phys = x_norm * sigma + mu<br/>[B, 16, 24, 5] ug/m3"]
    MTGT["M_target + target_pollutants_physical<br/>[B, 16, 24, 5]"] --> EVAL["Supervised Loss / Metrics<br/>Strictly on M_target == 1"]
    INV --> EVAL
```

---

## Historical Pre-Reconciliation Draft (`2026-09` Reference — Superseded Above)

## 1. System Pipeline Overview

```
                         24-Hour Input Tensor
                    X_0 ∈ R^(16 stations × 24 hrs × 13 ch)
                                  │
         ┌────────────────────────┴────────────────────────┐
         │                                                 │
         ▼                                                 ▼
[Observed & Masked Tensors]                    [Environmental Context Builder]
x_0 = X_0 ⊙ M_eval                             Synthesizes English atmospheric prompt
         │                                                 │
         ▼                                                 ▼
[Diffusion Forward Process]                    [Small Language Model (SLM)]
Injects noise: x_k ~ q(x_k | x_0)              Produces context vector z_C ∈ R^d
         │                                                 │
         └────────────────────────┬────────────────────────┘
                                  │
                                  ▼
                    ┌───────────────────────────┐
                    │  Conditional Denoiser     │
                    │      ε_θ(x_k, k, z_C)     │
                    │  • Spatial Graph Prior    │
                    │  • Temporal Transformer   │
                    │  • AdaLN Conditioning     │
                    └─────────────┬─────────────┘
                                  │
                                  ▼
                    ┌───────────────────────────┐
                    │  Reverse Diffusion Loop   │
                    │  x_(k-1) ~ p_θ(x_(k-1)|x_k)│
                    └─────────────┬─────────────┘
                                  │
                                  ▼
                    ┌───────────────────────────┐
                    │  Probabilistic Ensemble   │
                    │  • Imputed missing values │
                    │  • Preserved observations │
                    │  • Mean, Median, 95% CI   │
                    └───────────────────────────┘
```

---

## 2. Dimensional Flow
- Input Window: $[B, 16, 24, 13]$
- Mask: $[B, 16, 24, 13]$
- Context Prompt: $B$ text strings
- SLM Embedding: $\mathbf{z}_C \in [B, d_{\text{context}}]$ (e.g., $d = 512$)
- Denoising Hidden Dimension: $d_{\text{model}} = 128$
- Output Imputation: $[B, 16, 24, 13]$
