# 05 — Models, Context Encoder, Experiments & Evaluation Audit

---

## 1. Active Model, Training & Evaluation Status (`HEAD = 4125eac`)

| Subcomponent | Repository Path | Current Implementation | Audit Status | Evidence |
| :--- | :--- | :--- | :---: | :--- |
| **CTDI Backbone (HK)** | `src/models/__init__.py` | 4-line module docstring ONLY | `NOT STARTED` | Direct read (`src/models/__init__.py:1-4`) |
| **Classical & DL Baselines** | *(none)* | Absent on `main` (Mean, Linear, Spline, KNN, MLP, BRITS, VAE, CSDI) | `NOT STARTED` | Deleted in `3695ec0`; only listed in `Baseline Imputation Models.md` |
| **DDPM / Conditional Diffusion** | *(none)* | Absent (no scheduler, forward/reverse loop, AdaLN denoiser) | `NOT STARTED` | Spec-only in `research/Architecture/` |
| **Training Pipeline & Losses** | *(none)* | Absent (`L_diff`, `L_nonneg`, `L_photo`, checkpoints, trainers) | `NOT STARTED` | `checkpoints/` & `src/training/` absent |
| **Evaluation Metrics Suite** | `src/evaluation/metrics.py` | Raises `NotImplementedError` | `NOT STARTED` | Direct read (`metrics.py:10`); contradicts `README.md` & `research_status.md` |
| **SLM Context Builder & Encoder** | `src/context/` | Deterministic feature extractor + prompt serializer + leakage check + `MockSLM` + `HuggingFaceSLM` spec | `PARTIAL` / `BROKEN` | Direct read + Python 3.14 execution of `context_features.py` |

---

## 2. Historical Models & Experiments (Deleted in `3695ec0`, Inspected at `d4a8d26`)

Inspection of git commit `d4a8d26` (`2026-09-11`) resolves ambiguity around prior benchmark numbers referenced in old frontend/research files:

1. **Historical Implementations Existed Strictly for Single-Station Delhi/Beijing Prototyping (`OBSOLETE`)**:
   - `src/models/temporal_transformer.py`: `CTDITemporalTransformer` + `SimpleMLPImputer` operating on `(B, 24, F)` single-station windows (`MultiScaleTemporalBlock` kernels `1,3,5,7` + `torch_compute_gap_features` + `GatedResidualHead` + sinusoidal `PositionalEncoding` + PyTorch Pre-LN `TransformerEncoder` across `T=24`). **Zero spatial attention or graph layers across stations existed.**
   - `models/keras_temporal_model.py` + `models/model_adapter.py`: `KerasTemporalModelAdapter` wrapping a 24h single-station Keras 3 model.
   - `src/models/baselines.py`: `MeanImputer`, `LinearInterpolationImputer`, `KNNPollutionImputer` (`sklearn.impute.KNNImputer`).
   - `src/evaluation/metrics.py`: Implemented `compute_masked_mae`, `compute_masked_rmse`, `compute_masked_mape`, `compute_masked_bias`, `compute_masked_correlation`, `compute_peak_metrics`, `compute_gap_metrics` (`d4a8d26`, deleted in `3695ec0`).
   - `src/comparison/`: Complete Model Comparison Lab engine (`registry.py`, `evaluation_engine.py`, `experiment_controller.py`, `canonical_data.py`, `export_pdf.py`).
2. **Historical Reported Delhi Metrics at `d4a8d26` (Deleted CSVs, Not Verified in Active Tree)**:
   - `results/delhi/delhi_benchmark_summary.csv`: `CTDI_Temporal_Transformer` MAE `5.496`, RMSE `15.157`, MAPE `7.13%` (`+17.9%` vs `Linear_Interpolation` `6.693`, `Mean_Imputer` `51.843`).
   - `results/delhi/experiment_log.csv` (`Model_A..F`): 6 ablation runs (`500K–1.41M` params); `Model_C` (`503,557` params) achieved best `test_MAE = 5.496`.
   - `results/delhi/delhi_keras_benchmark_summary.csv`: `Keras3_Temporal_Transformer` MAE `5.698` vs `Linear_Interpolation` `5.73` (`+0.6%`).
   - **Research Takeaway**: None of those models ever ran on the Hong Kong 16-station CTDI dataset (`CTDI_AirPollution_TrainingDataset_v1.0` was frozen 8 days later on `2026-09-19`). However, `d4a8d26`'s deleted `src/evaluation/metrics.py`, `baselines.py`, and `CTDITemporalTransformer` are recoverable from git history as structural starting references for Hong Kong baseline reconstruction.

---

## 3. Audit of Phase 4A SLM & Context Architecture (`src/context/` vs `research/Architecture/`)

### 3.1 Verified Strengths (`Implemented`, `Medium–High` Evidence)
- `src/context/context_serializer.py` cleanly generates deterministic `narrative`, `key_value`, and `json` prompts over exogenous covariates (`temperature`, `humidity`, `pressure`, `rainfall`, `wind`, `traffic`) and observed mask counts.
- `EnvironmentalContextBuilder.audit_leakage()` checks that exact rounded float representations (`2f`/`1f` with `abs(val) > 1.0`) of hidden evaluation target cells do not appear verbatim inside generated prompts.
- `MockSLMContextEncoder` passes forward/backward projection shape checks in code review (`mean`, `last_token`, `attention_pool`), freezing the mock backbone and propagating gradients through `self.projection`.

### 3.2 Critical Scientific & Integration Bugs Found in `src/context/`
1. **Circular Compass Averaging Defect (`P0`)**: [context_features.py:393](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L393) computes `np.nanmean(wd)`. Directly executed test proved a 50/50 split of `359°` and `1°` averages to `180.0°` (`"southerly"` `"maritime inflow"`) instead of northerly continental outflow (`0°/360°`).
2. **Season & Date Metadata Bug (`P1`)**: [context_features.py:332-348](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L332-L348) defaults `month=0` -> `"autumn"` even when `metadata["start_timestamp"] = "2019-01-01 00:00:00"` (winter), because it never parses `start_timestamp` when integer `year/month/day` keys are absent (note `window_metadata.parquet` has `year`/`month`/`day`, while `api.py`/NPZ tensors do not carry them directly).
3. **Unnormalized Physical Unit Assumption Hazard (`P1`)**: `describe_temperature`, `describe_humidity`, `describe_rainfall`, `describe_wind`, and `describe_traffic` compare raw numbers against fixed physical thresholds (e.g., `< 8.0 °C`). Directly verified: feeding Z-scored `0.0` (mean summer/mild `22.77°C`, `81.3% RH`) misclassifies the atmosphere as `"intensely cold"`, `"very dry"`, `"stagnant air mass"`. No runtime flag or unit assertion guards against normalized inputs.
4. **Mixed Outage Pattern Classification Defect (`P1`)**: `describe_missingness` checks `np.all(np.diff(miss_idx) == 1)`. Directly verified: a 6-hour contiguous blackout + 1 isolated missing hour on `pm25` is classified as `"intermittent sporadic dropouts"`.
5. **Uninstalled Runtime Dependencies & Incomplete Leakage Audit (`P1`)**: `HuggingFaceSLMContextEncoder` requires `transformers` + `torch` (neither installed in `.venv` nor listed in `requirements.txt`), uses `AutoModel` + `AutoTokenizer` completely unverified, and `audit_leakage()` only catches literal decimal matches (`<= 1.0` ignored; inferred or summary leakage unchecked). Also note [slm_encoder.py:217](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/slm_encoder.py) loads `torch` eagerly on package import.

---

## 4. Phase 4C Architecture vs Data Contract Contradictions

Before coding Phase 4C models, the engineering team must reconcile **5 blocking specification conflicts** across `research/Architecture/` and `data/final/`:

| Specification Axis | Conflicting Source A | Conflicting Source B | Impact on Phase 4C |
| :--- | :--- | :--- | :--- |
| **Input Batch Tensor Shape** | `System Architecture.md` & `Experimental Training Protocol.md`: **`[B, 16, 24, 13]`** (synchronized 16-station network graph tensors) + `Spatial Model Prior.md` (`(16, 16)` adjacency) | Frozen Dataset v1.0 & `Phase 4C Training Data Manifest.md`: flattened per-station **`(N, 24, 13)`** tensors without `spatial_distance_matrix.npy` inside `data/final/` | Requires a synchronized 16-station batch assembler joining on timestamp (while handling `66..83` ordering) OR redesigning for single-station modeling; note `EnvironmentalContextBuilder` builds **1 station at a time (`(24, 13)`)**, not 16-station prompts! |
| **SLM Context Projection Dim `d_diff`** | `System Architecture.md:53`: `z_C` (`e.g., d = 512`), `d_model = 128` | `SLM Context Architecture.md` / `slm_encoder.py` / `test_context.py:144`: `d_diff = 128` | Projection weights & AdaLN layer shapes clash unless standardized |
| **Diffusion Loss & Target Scaling Space** | `Loss Functions & Objectives.md:21,25`: `ReLU(-x_hat_0)^2` (non-negativity) & `Corr(NO2, O3)` on concentrations | Frozen contract: Z-scored inputs (`z in [-inf, +inf]`, valid negative values!) | Applying `ReLU(-z_hat_0)^2` in Z-score space actively corrupts below-mean pollutant predictions (`PM2.5 < 18.4` is negative in Z-space!) unless $\hat{x}_0$ is explicitly denormalized back to physical $\mu\text{g/m}^3$ inside the loss! |
| **Mask Polarity Notation** | `missingness.py` & Frozen Dataset v1.0: `M_natural` (`1=obs, 0=NaN`), `M_target` (`1=masked eval target, 0=not target`) | `SLM Context Architecture.md:78` & `Loss Functions & Objectives.md:11`: `M_eval` (`1=obs, 0=hidden`), loss weights `1 - M_eval` | Opposite boolean convention (`1 - M_eval` vs `M_target`); high risk of silently masking or scoring the wrong cells |
| **Train/Val/Test Split & Seed Protocol** | `Experimental Training Protocol.md:8-23`: zero purge buffer, `[42, 123, 999]` | `experiment_masking.yaml` & `split_manifest.csv`: 24h purge buffers (`25h` gap), `[42, 123, 2026]` | Reproducibility & benchmark comparability break if mixed |
