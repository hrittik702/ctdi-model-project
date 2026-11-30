# Context-Aware Generative Imputation of Air Pollution Data
### SLM-Conditioned Diffusion for Spatio-Temporal Missing Data Imputation

An open research project developing a context-aware generative diffusion framework to reconstruct missing multi-modal air pollution observations. The methodology conditions spatio-temporal diffusion models on natural-language atmospheric and urban descriptors encoded by Small Language Models (SLMs).

---

## Overview

Air pollution monitoring networks frequently suffer from telemetry dropouts, sensor degradation, and maintenance outages, producing non-random missing observations that distort exposure modeling and environmental policy decisions. Existing imputation models rely either on deterministic regression—producing single-point estimates that lack uncertainty bounds—or unconditioned time-series generation that ignores macro-level atmospheric dynamics.

This project investigates **SLM-Conditioned Diffusion**: introducing a Small Language Model context encoder that translates co-located weather regimes, diurnal solar cycles, and traffic congestion patterns into continuous semantic embeddings. These embeddings condition a conditional Denoising Diffusion Probabilistic Model (DDPM) equipped with spatial graph priors and temporal self-attention, generating calibrated posterior distributions and physically plausible pollutant reconstructions under missingness rates ranging from 10% to 70%.

> [!IMPORTANT]
> **Canonical Hong Kong Dataset Contract (Phase 4B-R.4B, Decisions D01–D10):**
> - **Default Research Configuration (`D01`)**: **`hk-b`** (`11` channels: `5` criteria pollutants + `6` ERA5 meteorology channels, excluding the 6-link harbour traffic proxy by default so offline experiments have zero external traffic-archive dependency).
> - **Additional Configurations (`D02`–`D05`)**: `hk-a` (`5` pollutants baseline), `hk-c` (`13` channels applying runtime `/2.0` correction `hk-traffic-double-aggregation-fix-v1` across `36` doubled month-boundary timestamps / `576` unique station-hours), `hk-c-local-mask-v1` (experimental >10 km coverage-masked traffic variant), and `hk-v1.0-raw` (audit-only unmodified frozen view).
> - **Canonical Units & Alignment (`D06`/`D07`)**: Native `wind_speed` unit is **`m/s`** (not `km/h`); temporal joins strictly enforce **`0h`** alignment (`Asia/Hong_Kong`).
> - **Synchronized PyTorch Dataset (`D09`)**: `src.dataset.HongKongSpatialTemporalDataset` yields `[B, 16, 24, C]` tensors (`train=18,385`, `val=3,913`, `test=3,889` synchronized 16-station groups; `418,992` active windows / `420,496` total calendar windows including purge buffers) aligned to `configs/hong_kong_dataset_contract.json`.
> - **Usage Guide & Corrected Notebook**: See [HK_DATASET_USAGE_GUIDE.md](research/Dataset/HK_DATASET_USAGE_GUIDE.md) and [hong_kong_dataset_overview_corrected.ipynb](research/Dataset/Analysis/hong_kong_dataset_overview_corrected.ipynb).
> - **Semantic Context & SLM Infrastructure (`Phase 4B-R.5`)**: Leak-free, configuration-aware physical context extraction (`[B, 16, D]` station & `[B, D]` regional granularities, circular wind stats, `Asia/Hong_Kong` seasons, non-exclusive mixed missingness) is versioned in [hk_context_contract_v1.json](configs/hk_context_contract_v1.json). `MockSLMContextEncoder` is verified for deterministic pipeline testing; `HuggingFaceSLMContextEncoder` enforces offline loading (`local_files_only=True`) and remains **`NOT VERIFIED`** for real pretrained inference until local weights are provisioned. Semantic conditioning utility requires controlled Phase 4C ablation experiments.
> - **Architecture, Loss & Application Reconciliation (`Phase 4B-R.6`)**: Canonical tensor interfaces (`[B, 16, 24, C]` numerical input vs **`[B, 16, 24, 5]`** 5-pollutant target/diffusion state), provisional conditioning defaults (`d_context = 128` CPU-friendly default / `512` experimental; station-level `[B, 16, D_context]` primary / regional `[B, D_context]` alternative), Boolean mask logic (`M_observed`, `M_target`), differentiable physical-unit non-negativity (`mean(ReLU(-x_phys)^2)`), and the 10-family experimental matrix (`E1`–`E10`) are codified in [hk_architecture_contract_v1.json](configs/hk_architecture_contract_v1.json). FastAPI (`api.py`) and the React frontend provide verified Hong Kong dataset/station/window/context browsing while explicitly gating unimplemented Phase 4C model inference (`HTTP 501`).
> - **Final Recovery Verification & Phase 4C-0 Readiness Gate (`Phase 4B-R.7`)**: Recovery programme status is **`COMPLETE WITH APPROVED DEFERRALS`** (`152/152` automated tests, `15/15` frozen dataset checks, `46/46` SHA-256 checksums, `682/682` raw files, `0.00e+00` train-only normalization residual, `0h` chronological overlap, and offline `/tmp` clean-environment reconstruction verified); **`Phase 4C-0` is `READY` to begin** upon human Git checkpoint sign-off ([4b-r-7/README.md](research/recovery/phase-4b-r/4b-r-7/README.md)).

---

## Research Status

| Research Component | Current Status | Notes & Evidence |
| :--- | :---: | :--- |
| **Literature & CTDI Analysis** | **`Verified`** | Table I, Section III-A (IDW), and Section V-C of Yu et al. (IEEE TBD 2025) audited in [`research/Literature/CTDI Paper Exhaustive Analysis.md`](research/Literature/CTDI%20Paper%20Exhaustive%20Analysis.md). |
| **Air-Quality Dataset** | **`Verified`** | 3-year continuous EPD records (420,864 rows, 16 stations, 0 negative values) validated in [`data/raw/air_quality/`](data/raw/air_quality/). |
| **Meteorology Dataset** | **`Verified`** | Continuous ERA5 surface reanalysis (420,864 rows, 16 stations, 0 missing; `wind_speed` in native `m/s`, ERA5 `precipitation` as Channel 9). |
| **Traffic Dataset** | **`Partial (Offline)`** | Historical 6-link Cross-Harbour tunnel IDW proxy audited (`hk-c` applies runtime `/2.0` month-boundary fix; upstream 36 monthly ZIP archives absent locally; default `hk-b` excludes traffic). |
| **Dataset & Spatial Contracts** | **`Verified`** | Synchronized `[B, 16, 24, C]` loader (`418,992` active / `420,496` calendar windows) and `[16, 16]` Haversine matrix verified in [`configs/hong_kong_dataset_contract.json`](configs/hong_kong_dataset_contract.json). |
| **Context Builder** | **`Verified`** | Leak-free configuration-aware context & prompt pipeline implemented in [`src/context/context_builder.py`](src/context/context_builder.py) (`Schema v2.1.0`). |
| **SLM Context Encoder** | **`Mock Verified / Pretrained Unverified`** | `MockSLMContextEncoder` verified for software testing; `HuggingFaceSLMContextEncoder` (`src/context/slm_encoder.py`) structurally verified offline (`local_files_only=True`), **no local pretrained weights in workspace**. |
| **Architecture Contract** | **`Specification Verified`** | Tensor, mask, conditioning, differentiable physical loss, and `E1`–`E10` experimental contracts validated in [`configs/hk_architecture_contract_v1.json`](configs/hk_architecture_contract_v1.json) and [`src/architecture/contract.py`](src/architecture/contract.py). |
| **Models & Training (`Phase 4C`)** | **`Not Started`** | Baseline, HK CTDI, and conditional diffusion models (`src/models/`) are **not yet implemented** (scheduled for `Phase 4C-0` / `4C-1` / `4C-2`). |
| **Evaluation Suite** | **`Specification Only`** | Metric contracts (`MAE`, `RMSE`, `MAPE`, `CRPS`, `PICP`) specified on `M_target` in `ug/m3`; executable implementation in [`src/evaluation/metrics.py`](src/evaluation/metrics.py) reserved for `Phase 4C-0`. |

*Full operational dashboard and component blockers are maintained in [`research/research_status.md`](research/research_status.md).*

---

## Method

```mermaid
flowchart LR
    A[Observed Data + Mask] --> B[Context Builder]
    C[Environmental Context] --> B
    B --> D[SLM Context Encoder]
    D --> E[Context Embedding]
    E --> F[Conditional Diffusion]
    A --> F
    F --> G[Temporal + Spatial Modeling]
    G --> H[Missing Value Generation]
    H --> I[Multiple Samples + Uncertainty]
```

- **Context Builder**: Synthesizes structured natural-language prompts capturing barometric regimes, boundary-layer dispersion conditions, diurnal cycles, and corridor traffic states.
- **SLM Context Encoder**: Extracts dense semantic embeddings ($\mathbf{z}_C$) from atmospheric prompts using a lightweight Small Language Model.
- **Conditional Diffusion**: Guides a continuous reverse denoising diffusion process conditioned jointly on observed sensor floats and the semantic context vector.
- **Temporal & Spatial Modeling**: Decouples 24-hour sequence dynamics (via temporal self-attention) from inter-station correlations (via spatial distance graph convolutions).
- **Uncertainty-Aware Generation**: Draws ensemble posterior trajectories to evaluate point estimates (median MAE/RMSE) alongside calibrated prediction intervals (95% PICP) and continuous ranked probability scores (CRPS).

---

## Dataset

### Target Benchmark Structure (CTDI Specification)
Benchmarked directly against the Hong Kong experimental setting published in Yu et al. (*IEEE Transactions on Big Data*, 2025):
- **Domain**: Hong Kong Special Administrative Region
- **Temporal Coverage**: 2019-01-01 00:00:00 to 2021-12-31 23:00:00 (1,096 days = **26,304 hours**)
- **Spatial Anchors**: **16 air-quality monitoring stations** (Southern #84 and North #85 excluded for historical continuity)
- **Target Tensor Geometry**: $16 \text{ stations} \times 26,304 \text{ hours} \times 13 \text{ channels} = \mathbf{5,471,232} \text{ values}$ (**420,864 station-hour rows**)

### The 13 Benchmark Channels
- **Criteria Pollutants (5)**: $\text{PM}_{2.5}$, $\text{PM}_{10}$, $\text{NO}_2$, $\text{SO}_2$, $\text{O}_3$ ($\mu\text{g/m}^3$, 1-hour update)
- **Surface Meteorology (6)**: Pressure ($\text{hPa}$), Relative Humidity ($\%$), Temperature ($^\circ\text{C}$), Precipitation / ERA5 Rainfall ($\text{mm}$, adopted for Channel 9), Wind Direction ($\text{deg}$), Wind Speed ($\text{m/s}$ native ERA5 in Dataset v1.0; $\text{km/h}$ in Yu et al. Table I)
- **Urban Traffic (2)**: Traffic Speed ($\text{km/h}$), Traffic Congestion / Road Saturation Level ($\text{N/A}$)

### Prepared State vs. Published Ground Truth
- **Air Quality**: Fully validated ($420,864$ rows, natural missingness $\approx 2.5\%\text{--}2.8\%$, zero negative values).
- **Meteorology**: Reanalysis table complete (420,864 rows, 0 NaNs). HKO AWS visibility irrecoverability audited; ERA5 rainfall formally adopted for Channel 9 with environmental physics rationale.
- **Traffic**: Historical 3-year archive audited (`6`-link Cross-Harbour tunnel IDW proxy; `hk-c` applies runtime `/2.0` month-boundary fix on `36` doubled timestamps, while external 36-month Speedmap ZIP archives remain deferred offline per Decision `D11`; default `hk-b` excludes traffic).

→ Detailed dataset documentation: [`research/Dataset/CTDIDataset Specifications.md`](research/Dataset/CTDIDataset%20Specifications.md)

---

## Repository Structure

```text
.
├── src/            # Core package implementation
│   ├── architecture/ # Canonical tensor, mask, conditioning, and physical-loss contracts
│   ├── context/    # Environmental context builder & SLM encoder wrappers
│   ├── dataset/    # Synchronized HK DataLoader, configurations, spatial & missingness contracts
│   ├── evaluation/ # Imputation metric specifications (Phase 4C-0 implementation boundary)
│   ├── models/     # Model architecture specifications (Phase 4C implementation boundary)
│   └── preprocessing/ # Source cleaning, temporal grid alignment, and spatial IDW
├── configs/        # Versioned JSON/YAML dataset, context, spatial, normalization & architecture contracts
├── frontend/       # React 19 + Vite research exploration & studio UI
├── tests/          # Automated unit, scientific-invariant, contract, and API regression suites
├── data/           # Frozen Dataset v1.0 (`data/final/`), raw files (`data/raw/`), and git-ignored interim caches
├── research/       # Modular research knowledge base, audits, and Phase 4B-R recovery records
├── api.py          # FastAPI backend service entry point
├── pyproject.toml  # Authoritative Python 3.12 + CPU PyTorch dependency specification (locked in uv.lock)
└── README.md       # Public repository entry point
```

*Detailed research documentation is maintained separately under [`research/`](research/).*

---

## Quick Start

### 1. Environment Setup
```bash
# Clone repository
git clone https://github.com/hrittik702/ctdi-model-project.git
cd ctdi-model-project

# Install standalone Python 3.12 & reproducible dependencies via uv (CPU PyTorch)
uv python install 3.12
uv sync --all-extras --frozen
source .venv/bin/activate

# Restore frontend dependencies cleanly from lockfile
cd frontend && npm ci && cd ..
```

→ Complete teammate setup, CPU PyTorch, optional groups, and troubleshooting guide: [`research/ENVIRONMENT_SETUP.md`](research/ENVIRONMENT_SETUP.md)

### 2. Verify Frozen Dataset v1.0, Contracts & Automated Tests
```bash
# Verify 46/46 SHA-256 checksums and 15/15 frozen Dataset v1.0 integrity assertions
(cd data/final/CTDI_AirPollution_TrainingDataset_v1.0 && sha256sum -c checksums/SHA256SUMS)
.venv/bin/python -B src/dataset/validate_final_dataset.py

# Run standalone teammate consumption & contract regression tests
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/test_teammate_consumption.py tests/test_phase4b_r4b_dataset_contract.py tests/test_phase4b_r5_context_recovery.py tests/test_phase4b_r6_architecture_and_app.py
```

→ Preprocessing and pipeline execution guide: [`research/Preprocessing/`](research/Preprocessing/)

---

## Research Documentation

This repository enforces an evidence-backed documentation philosophy. High-level knowledge, experimental logs, and architectural choices are maintained modularly:

```text
research/
├── MASTER_RESEARCH_DOCUMENT.md
├── research_status.md
├── research_timeline.md
├── Literature/
├── Dataset/
├── Preprocessing/
├── Architecture/
├── Experiments/
├── Findings/
├── Decisions/
├── Reports/
└── checkpoints/
```

| Section | Core Focus & File Path |
| :--- | :--- |
| **Master Research Document** | Consolidated research thesis and scientific knowledge base: [`research/MASTER_RESEARCH_DOCUMENT.md`](research/MASTER_RESEARCH_DOCUMENT.md) |
| **Status Dashboard** | Live operational readiness and component blocker tracking: [`research/research_status.md`](research/research_status.md) |
| **Research Timeline** | Chronological record of milestones and paradigm shifts: [`research/research_timeline.md`](research/research_timeline.md) |
| **Dataset Specifications** | Tensor formulation, 13 channels, source fidelity, and station inventory: [`research/Dataset/`](research/Dataset/) |
| **Preprocessing Pipeline** | Spatial IDW ($p=2$), cleaning rules, and zero-leakage normalization: [`research/Preprocessing/`](research/Preprocessing/) |
| **Model Architecture** | SLM context builder, diffusion denoiser, and loss formulations: [`research/Architecture/`](research/Architecture/) |
| **Experimental Protocols** | Missingness benchmark scenarios (MCAR/block/outage) and baseline designs: [`research/Experiments/`](research/Experiments/) |
| **Scientific Findings** | Empirically confirmed findings and documented negative results (dead ends): [`research/Findings/`](research/Findings/) |
| **Decision Records (ADRs)** | Formal methodological and architectural decision logs: [`research/Decisions/`](research/Decisions/) |
| **Reports Archive** | Verbatim table reproductions and historical audits: [`research/Reports/`](research/Reports/) |
| **Daily Checkpoints** | Dated daily research logs and session freezes: [`research/Checkpoints/`](research/Checkpoints/) |

---

## Citation

```bibtex
@article{yu2025ctdi,
  title={CTDI: CNN-Transformer-Based Spatial-Temporal Missing Air Pollution Data Imputation},
  author={Yu, Yangwen and Li, Victor O. K. and Lam, Jacqueline C. K. and Chan, Kelvin and Zhang, Qi},
  journal={IEEE Transactions on Big Data},
  volume={11},
  number={5},
  pages={2442--2455},
  year={2025},
  doi={10.1109/TBDATA.2025.3533882}
}
```

Published Paper DOI: [10.1109/TBDATA.2025.3533882](https://doi.org/10.1109/TBDATA.2025.3533882)
