# Systematic Ablation Study Plan

> [!IMPORTANT]
> **Phase 4B-R.6 Fair Experimental Matrix & Scientific Controls (`2026-11-29`):**
> The historical 7-row Phase 4A table below (`A0`–`A6`) is reconciled into the authoritative **10-family experimental & ablation contract (`E1`–`E10`)** in [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json), aligned with the project roadmap (`Phase 4C-0` $\to$ `Phase 4C-1` $\to$ `Phase 4C-2`):
> - **Phase 4C-0 (Baselines & HK CTDI)**:
>   - `E1`: Traditional statistical baselines (`Mean`, `1D Temporal Linear Interpolation`, `Spatial IDW`).
>   - `E2`: Conventional ML / sequence baselines (`Spatial-Temporal KNN`, `MLP`, `BRITS`).
>   - `E3`: Hong Kong CTDI spatial-temporal Transformer reproduction (or clearly labeled CTDI-inspired architecture).
> - **Phase 4C-1 (Unconditioned & Numerical Diffusion)**:
>   - `E4`: Conditional diffusion without exogenous/semantic context (`hk-a` pollutants only).
>   - `E5`: Conditional diffusion with conventional numerical meteorological/missingness covariates (`hk-b` default).
>   - `E10`: Feature configuration ablations (`hk-a` 5ch vs `hk-b` 11ch default vs `hk-c` 13ch corrected harbour proxy vs `hk-c-local-mask-v1`).
> - **Phase 4C-2 (Semantic Conditioning & Pretrained SLM Ablations — Requires Provisioned Local Weights)**:
>   - `E6`: Structured context features encoded by a **parameter-matched non-LM small MLP/tabular encoder** (isolates structured summary utility without pretrained LM priors).
>   - `E7`: Conditional diffusion with **actual pretrained SLM** semantic conditioning (`HuggingFaceSLMContextEncoder` frozen backbone + trainable projection adapter).
>   - `E8`: Spatial conditioning granularity comparison (`station_level [B, 16, D_context]` default vs `regional [B, D_context]` vs `hierarchical_station_plus_regional`).
>   - `E9`: Semantic projection dimension comparison (`d_context = 128` provisional default vs `512` vs native `d_slm`).
> - **Mandatory Scientific Controls & Fairness Rules**:
>   1. **Controls**: Random frozen embeddings, shuffled/permuted semantic context across windows, and parameter-count-matched non-LM MLP context encoding (`E6`).
>   2. **Mock Prohibition**: `MockSLMContextEncoder` (`is_mock=True`) MUST NEVER be reported as evidence of pretrained semantic reasoning.
>   3. **Strict Invariance**: All compared models must share identical chronological splits (`294,160 / 62,608 / 62,224`), identical 12 frozen test benchmark masks (`M_target`), identical model-visible observations (`M_observed`), identical seeds (`[42, 123, 2026]`), identical validation model-selection criteria, and physical-unit (`ug/m3`) metrics on the 5 criteria pollutants. *No models have been trained or evaluated in Phase 4B-R.6.*

To isolate the specific scientific contributions of each module, the historical 7-part ablation table is preserved below for reference:

---

## 1. Ablation Configurations Matrix

| ID | Architecture Variant | Components Active | Primary Hypothesis Tested |
| :---: | :--- | :--- | :--- |
| **A0** | Standard Tabular CSDI | Diffusion + Flattened Attention | Unconditioned tabular diffusion baseline. |
| **A1** | Spatial Diffusion | Diffusion + Spatial Graph GCN + Temporal Transformer | Gain from geographic distance prior $\mathbf{A}$. |
| **A2** | Multi-Modal Tabular | Diffusion + Spatial Graph + Raw Tabular Met & Traffic | Gain from raw float numerical concatenation. |
| **A3** | **Full SLM-Diffusion** | Diffusion + Spatial Graph + SLM Context $\mathbf{z}_C$ + Physical Loss | Proposed complete framework. |
| **A4** | Frozen vs Tuned SLM | SLM-Diffusion with Frozen SLM vs LoRA Fine-Tuned SLM | Does domain-specific atmospheric text tuning improve conditioning? |
| **A5** | No Physical Loss | Full Architecture with $\lambda_1 = 0, \lambda_2 = 0$ | Evaluates impact of photochemical & non-negative loss on plausibility. |
| **A6** | Generative VAE Baseline | Spatial Graph + SLM Context + 1-Step VAE Latent | Tests whether iterative diffusion beats single-step VAEs. |
