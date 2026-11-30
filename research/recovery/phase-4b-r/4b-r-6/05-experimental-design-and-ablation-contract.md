# Phase 4B-R.6 — Experimental Design & Fair Ablation Contract (`Step H`)

**Reconciled Contract:** [`configs/hk_architecture_contract_v1.json`](../../../../configs/hk_architecture_contract_v1.json) (`experimental_matrix`)
**Living Reference:** [`research/Experiments/Ablation Study Plan.md`](../../../Experiments/Ablation%20Study%20Plan.md)

---

## 1. Fair 10-Family Experimental & Ablation Matrix (`E1`–`E10`)

To answer whether SLM semantic conditioning adds measurable value beyond statistical, ML/CTDI, and numerical meteorological conditioning, all Phase 4C evaluations are organized along the authoritative roadmap stages (`Phase 4C-0` $\to$ `Phase 4C-1` $\to$ `Phase 4C-2`):

| Family ID | Stage | Experimental Comparison / Models | Scientific Hypothesis Tested |
| :---: | :---: | :--- | :--- |
| **`E1`** | Phase `4C-0` | Traditional statistical baselines (`MeanImputer`, `LinearInterpolation1D`, `SpatialIDW`) | Non-learned temporal continuity and geographic proximity floor across all 12 benchmark masks. |
| **`E2`** | Phase `4C-0` | Conventional ML / sequence baselines (`SpatialKNNImputer`, `MLPImputer`, `BRITS`) | Bidirectional recurrent and spatial neighborhood baselines under identical masked inputs. |
| **`E3`** | Phase `4C-0` | Hong Kong CTDI reproduction (`HK_CTDI_SpatialTemporalTransformer`) | Deterministic spatial-temporal CNN-Transformer baseline for direct HK EPD comparison. |
| **`E4`** | Phase `4C-1` | Conditional diffusion without exogenous/semantic context (`Diffusion_Unconditioned_PollutantsOnly`, `hk-a`) | Generative pollutant-only posterior accuracy and calibration without weather or SLM priors. |
| **`E5`** | Phase `4C-1` | Conditional diffusion with conventional numerical context (`Diffusion_NumericalCovariates_ConfigB`, `hk-b`) | Does raw numerical meteorology + observation masks provide all atmospheric signal available in prompts? |
| **`E6`** | Phase `4C-2` | Conditional diffusion with structured context encoded without a pretrained LM (`Diffusion_SummaryVector_SmallMLP`) | Isolates whether structured summary descriptors alone (without LM pretraining) help vs `E5`. |
| **`E7`** | Phase `4C-2` | Conditional diffusion with **actual pretrained SLM** conditioning (`Diffusion_PretrainedSLM_AdaLN`) | Does frozen web-scale language pretraining add genuine signal above `E5` and `E6` (especially under `50%–70%` dropout or spatial outages)? |
| **`E8`** | Phase `4C-2` | Spatial conditioning granularity (`Station_16xD` vs `Regional_1xD` vs `Hierarchical_StationPlusRegional`) | Does per-station narrative granularity justify $16\times$ encoding budget over city-wide regional conditioning? |
| **`E9`** | Phase `4C-2` | Semantic projection dimension (`d_context = 128` vs `512` vs native `d_slm`) | Capacity vs overfitting trade-off on CPU/GPU training budgets. |
| **`E10`** | Phase `4C-1` / `4C-2` | Feature configuration ablation (`hk-a` 5ch vs `hk-b` 11ch default vs `hk-c` 13ch corrected proxy vs `hk-c-local-mask-v1`) | Quantifies meteorology (`hk-a` $\to$ `hk-b`) and Cross-Harbour traffic proxy (`hk-b` $\to$ `hk-c`) marginal impact. |

---

## 2. Mandatory Scientific Controls & Experimental Fairness Invariants

1. **Mandatory Falsification Controls**:
   - **Random Frozen Embeddings**: Pass fixed random noise vectors of matched shape/norm instead of prompt-dependent SLM outputs to detect generic regularization/capacity gain.
   - **Shuffled Semantic Context Control**: Permute valid prompt embeddings across unrelated calendar dates/stations while keeping numerical tensors intact, verifying gains depend on aligned atmospheric semantics rather than distribution matching.
   - **Parameter-Matched Non-LM MLP (`E6`)**: Train a parameter-count-comparable feedforward/Transformer encoder directly on the same structured meteorological/missingness statistics extracted by `ContextFeatures` to isolate pretrained LM value.
2. **Strict Mock Prohibition**:
   - `MockSLMContextEncoder` (`is_mock=True`) is an unpretrained SHA-256 deterministic hash stub and MUST NEVER appear in any scientific table, figure, or ablation claim.
3. **Experimental Comparison Invariants**:
   - Identical train/val/test partitions (`294,160 / 62,608 / 62,224` windows separated by `24h` / `1,504` buffer windows).
   - Identical visible observations (`M_observed`) and frozen `5`-pollutant evaluation masks (`M_target`) across all 12 benchmark scenarios (`mcar_{10,30,50,70}`, `block_{10,30,50,70}`, `outage_{s1,s2,s4,all}`).
   - Identical random seeds (`[42, 123, 2026]`), comparable compute/epoch validation model selection, and physical concentration evaluation (`ug/m3` for `MAE`, `RMSE`, `CRPS`, `PICP_95`, `MPIW_95`, plus positive-threshold-guarded `MAPE`).

**Execution Status**: **`NOT STARTED`** — zero models trained or evaluated in Phase 4B-R.6.
