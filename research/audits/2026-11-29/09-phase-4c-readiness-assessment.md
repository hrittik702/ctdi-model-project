# 09 — Phase 4C Readiness Assessment

**Overall Go / No-Go Verdict**: **NO-GO (`BLOCKED`)**

Phase 4C aims to implement, train, and evaluate a **spatial-temporal denoising diffusion backbone conditioned via AdaLN on frozen/LoRA Small Language Model (SLM) context vectors (`z_C`)**, benchmarked against statistical, deterministic neural (`CTDI`, `BRITS`), and generative (`VAE`, `CSDI`) baselines across 12 frozen test missingness scenarios. Based on direct verification on `2026-11-29`, **none of the core engineering, environment, or baseline prerequisites for Phase 4C are met**.

---

## 1. Readiness Gate Matrix

| Gate | Requirement for Phase 4C | Current State Observed (`2026-11-29`) | Gate Status |
| :--- | :--- | :--- | :---: |
| **Gate 1: Reproducible Python Runtime** | Working virtualenv matching host Python with `torch`, `numpy`, `pandas`, `pyarrow`, `scipy`, `scikit-learn`, `transformers`, `pytest` | `.venv` broken (`3.12` -> `3.14`); system Python lacks `torch`, `pandas`, `pyarrow`, `fastapi`; `.venv` itself omitted `pyarrow`, `pytest`, `httpx`, `transformers` | **FAIL (P0)** |
| **Gate 2: Clean Codebase Syntax & Imports** | All modules importable and syntactically valid | `src/dataset/split.py:121` throws `IndentationError`; `build_aligned_dataset.py:27` throws `NameError: sys` | **FAIL (P0)** |
| **Gate 3: Verified Dataset & Spatial Loader Contract** | Agreed tensor contract (`[B, 16, 24, 13]` synchronized network vs `(B, 24, 13)` windows), verified `spatial_distance_matrix.npy` alignment (`[66..83]`), explicit Z-score wrapper | Package holds `(N, 24, 13)` unnormalized NPZ without `spatial_distance_matrix.npy`; docs & `overview.ipynb` disagree on units; no PyTorch `Dataset` / `DataLoader` implementation in repo | **FAIL (P0)** |
| **Gate 4: Baseline & Evaluation Metrics Harness** | Working `src/evaluation/metrics.py` (`MAE`, `RMSE`, `MAPE`, `CRPS`, `PICP`, `MPIW` strictly over `M_target`) + working non-diffusion baselines (`Mean`, `Linear`, `KNN`, `CTDI HK`) | `src/evaluation/metrics.py` raises `NotImplementedError`; zero baseline models on `main` (deleted in `3695ec0`) | **FAIL (P0)** |
| **Gate 5: Reliable Phase 4A Context Extraction** | Physically faithful, leak-free prompt generation from raw meteorology/traffic + valid `SLMContextEncoder` integration | `context_features.py` has 180° circular wind bug, `month=0 -> 'autumn'` bug, mixed block bug, and misclassifies Z-scores; `HuggingFaceSLMContextEncoder` untested & blocked (`transformers` absent) | **FAIL (P0)** |
| **Gate 6: Reconciled Mathematical Objectives** | Unambiguous diffusion loss in physical vs Z-score units (`L_nonneg`, `L_photo`), unified `M_target` vs `M_eval` convention, consistent `d_diff` | Docs conflict on Z-score vs non-negative `ReLU(-x_hat_0)^2`, `d_diff` (`128` vs `512`), mask polarity (`1 - M_eval` vs `M_target`), and split seeds (`[42,123,2026]` vs `[42,123,999]`) | **FAIL (P0)** |
| **Gate 7: Passing Offline Automated Tests** | CI/pytest passes cleanly using frozen `data/final/` without requiring purged `data/interim/` | `0/29` run today (`4` collection errors); 14 tests require missing `data/interim/` or `683` raw files | **FAIL (P1)** |
| **Gate 8: Compute & Traffic Proxy Decisions** | Realistic compute budget (GPU availability or precomputed `z_raw` + subset protocol) and explicit decision on 6-link Harbour Tunnel proxy vs ablation | `nvidia-smi: command not found` (CPU-only machine); traffic proxy & `>111 km/h` anomaly undocumented as a modeling risk | **FAIL (P1)** |

---

## 2. Specific Technical & Scientific Reasons Starting Phase 4C Today Would Fail

1. **You cannot run PyTorch or read `window_metadata.parquet`**: Both `.venv` and `/usr/bin/python3` lack a working `torch + pandas + pyarrow` stack.
2. **You have no baseline benchmark on Hong Kong data**: Previous `5.496` MAE numbers were measured on **Delhi** (`14` channels, single-station temporal-only Transformer) before `3695ec0` deleted all model code. Without Hong Kong baselines and `src/evaluation/metrics.py` implemented first, diffusion and SLM conditioning cannot be evaluated scientifically.
3. **Training an SLM-diffusion model with current `context_features.py` injects reversed monsoon physics**: Around `0°/360°` northerly continental wind transitions (`359° + 1°`), current code feeds the SLM `"southerly maritime inflow"`, actively misleading conditioning during winter pollution episodes.
4. **Implementing `Loss Functions & Objectives.md` literally will corrupt normalized outputs**: Minimizing `ReLU(-z_hat_0)^2` pushes all Z-scored concentrations above the training mean (`+18.40 ug/m3` for `PM2.5`) toward zero error while penalizing valid clean-air values (`0..18 ug/m3`).
5. **Evaluating Spatial Graph Priors is Undefined on Flattened `(N, 24, 13)` Batches**: Frozen `X_train.npz` is `(294160, 24, 13)` stacked station-by-station, and `data/final/` excludes `spatial_distance_matrix.npy`. A spatial-temporal collator `(18385, 16, 24, 13)` indexed on synchronized window offsets must be built and unit-tested first.
6. **Hardware Constraint (`50` reverse diffusion steps x `50` ensemble trajectories)**: Across `62,224` test windows without CUDA (`nvidia-smi` absent), full test inference of a spatio-temporal Transformer diffusion model plus a 0.5B–3B frozen SLM on CPU is computationally infeasible unless `z_raw` prompt embeddings are pre-cached once on GPU or cloud hardware and smoke benchmarks run on controlled subsets locally.

---

## 3. Minimum Entry Criteria to Clear Phase 4C Gate

Phase 4C should ONLY begin once **all 7 prerequisites** below pass verification:
1. Clean virtualenv running supported Python (`3.11`/`3.12`/`3.13`) with `torch`, `pandas`, `pyarrow`, `scikit-learn`, `scipy`, `transformers`, `fastapi`, `httpx`, `pytest`, and updated `requirements.txt`.
2. Zero syntax errors or broken imports (`split.py`, `build_aligned_dataset.py` fixed); offline `pytest` suite (`data/final/` + unit tests) passing **100%**.
3. `src/context/context_features.py` circular wind mean, `start_timestamp` month parsing, mixed-block detection, and Z-score safety guards implemented and unit-tested.
4. Frozen Dataset v1.0 paired cleanly with verified `spatial_distance_matrix.npy` (`[66..83]` ordering confirmed) and a single `Canonical Spec Addendum` fixing `d_diff`, `M_target` notation, denormalized physical loss math, and split seeds `[42, 123, 2026]`.
5. `src/evaluation/metrics.py` implemented (`MAE`, `RMSE`, `MAPE` + `CRPS`, `PICP`, `MPIW`) and unit-tested on exact `M_target` masks in both Z-score and denormalized $\mu\text{g/m}^3$ space.
6. Classical baselines (`Mean`, `Linear`, `KNN`) + single-station/spatio-temporal `CTDI` baseline implemented, trained/evaluated on **Hong Kong Dataset v1.0** (`10–70%` MCAR/Block + Station Outages) to establish true non-diffusion baselines (plus traffic-channel ablation vs raw 11-channel meteorological+pollutant subset).
7. Verified GPU execution plan (or cached SLM embeddings + tractable local DDPM sampling smoke test).
