# 10 — Recommended Stabilization & Phase 4C Roadmap

This roadmap outlines the strictly ordered steps required to recover reproducibility, eliminate scientific/documentation defects, establish a new verified checkpoint (**Phase 4B-R**), and execute **Phase 4C** cleanly without re-introducing over-engineering or legacy bloat.

---

## Checkpoint Overview

```
Current State (4125eac)
   │
   ▼  [Stage A: Environment & Syntax Recovery]
Milestone 1 — Runnable Dev/Test Environment
   │
   ▼  [Stage B: Scientific, Context & API Bug Fixes + Spec Reconciliation]
CHECKPOINT: Phase 4B-R (Stabilized Foundation & Passing Offline Suite)
   │
   ▼  [Stage C: Evaluation Harness + Hong Kong Baselines (CTDI, Linear, KNN, Mean)]
CHECKPOINT: Phase 4C-0 (Verified Hong Kong Baselines & Metrics)
   │
   ▼  [Stage D: Spatio-Temporal Diffusion Backbone (A0/A1/A2/VAE/CSDI)]
CHECKPOINT: Phase 4C-1 (Unconditioned & Tabular Diffusion Verified)
   │
   ▼  [Stage E: SLM Context Caching & AdaLN Conditioning + Ablations (A3/A4/A5)]
CHECKPOINT: Phase 4C-2 (SLM-Conditioned Diffusion & Full Benchmark)
```

---

## 1. Stage A — Environment, Tooling & Syntax Recovery (`Priority: P0`)

1. **Rebuild Clean Python Virtual Environment**:
   - Determine target Python (either install Python 3.12 or rebuild `.venv` natively on `3.13`/`3.12` compatible with PyTorch + PyArrow wheels). Do **not** patch symlinks inside the broken `.venv`.
   - Update [requirements.txt](file:///home/hrittik702/Desktop/ctdi-model-project/requirements.txt) to pin exact tested versions including **`pyarrow`**, **`pytest`**, **`httpx`**, **`transformers`**, **`pydantic`**, and remove/ignore the broken untracked `environment.yml` duplicate unless maintained cleanly.
2. **Rebuild Frontend Tooling**:
   - Inside `frontend/`, run a clean `npm ci` so `node_modules/.bin/*` symlinks are valid and verify `npm run build` compiles cleanly without warnings.
3. **Fix Immediate Python Syntax/Import Regressions**:
   - Fix uncommitted typo in [src/dataset/split.py:121](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/split.py#L121) (`if t_gap_2 < 24.0:`).
   - Add `import sys` to [src/preprocessing/build_aligned_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/build_aligned_dataset.py).
   - Fix `\m` raw string warning in [src/dataset/build_final_package.py:373](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/build_final_package.py#L373).

---

## 2. Stage B — Context Fixes, API/UI Hygiene & Contract Reconciliation (**Target: Checkpoint Phase 4B-R**)

1. **Fix `src/context/context_features.py` Scientific Defects**:
   - Replace `np.nanmean(wd)` with circular vector mean `atan2(mean(sin), mean(cos))`.
   - Parse `start_timestamp` into `year/month/day/start_hour` when integer keys are omitted (`month=0`).
   - Update `describe_missingness()` to detect contiguous runs $\ge 3\text{h}$ even when combined with isolated NaNs.
   - Add explicit raw-physical-units check / denormalization hook before prompt thresholding; decouple `src/context/__init__.py` from eager `torch` imports if lightweight context extraction is needed standalone.
2. **Fix `api.py` & Decouple Frontend Stubs**:
   - Sanitize `NaN` -> `None` in [api.py:290](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L290) and compute `timestamps` using `lookup_wid - base_wid` when purged buffer fallback triggers.
   - Fix `419,496` -> `420,496` in [datasetContract.js:27](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/constants/datasetContract.js#L27) and [SettingsView.jsx:451](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/views/SettingsView.jsx#L451); update `StationAnalysisView.jsx` empirical baselines (or pull real aggregates from `/api/metadata`); remove dead `delhi_*`/`keras` keys from `ModelComparisonLabView.jsx` and hardcoded `"PyTorch 2.6 (CPU)"` from `TopNavbar.jsx:242`.
   - Explicitly handle unimplemented backend endpoints (`14` routes) as planned/disabled capabilities in UI rather than silent 404 console errors.
3. **Reconcile Test Suite & Legacy Artifacts**:
   - Partition `tests/` cleanly: core offline suite consuming `data/final/` + unit tests (always run by `pytest`), vs `@pytest.mark.interim` tests for regenerated `data/interim/` pipelines; add an API regression test targeting `CB` window `0` (`NaN` handling) and buffer timestamps.
   - Update `validate_final_dataset.py` & tests for actual raw manifest file count (`682` vs `683` cleanly reconciled).
   - Remove or archive stale `data/interim/aligned_hourly_features.parquet` (`traffic_volume`), consolidate case-duplicate `research/{checkpoints,Checkpoints}` & `{reports,Reports}`, archive `configs/config.yaml` in favor of `configs/experiment_masking.yaml`, and add an erratum/fix list for [Phase 4C Training Data Manifest.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Phase%204C%20Training%20Data%20Manifest.md) (`Tap Mun`, `420,496`) and [Final Training Dataset v1.0.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Dataset/Final%20Training%20Dataset%20v1.0.md).
   - Freeze `CTDI_AirPollution_TrainingDataset_v1.0` unchanged **OR** issue a clean `v1.1` package only if fixing `overview.ipynb`, adding `spatial_distance_matrix.npy`, converting `wind_speed` to `km/h`, and regenerating with traffic-proxy disclosure / `+1h` verification.
4. **Publish Unified Architecture-to-Dataset Contract Addendum**:
   - Lock exact decisions:
     - Batch tensor shape (`[B, 16, 24, 13]` paired timestamps vs `(B, 24, 13)`).
     - `d_diff = 128` vs `512`.
     - Loss computation in Z-score space vs explicit denormalization (`ReLU(-denorm(x_hat_0))^2` + daytime photochemical `Corr(NO2, O3)`).
     - Consistent mask semantics (`M_target`: `1=evaluate`, `M_observed`: `1=given`, `M_natural`: `1=valid`).
     - Authoritative split boundaries (`split_manifest.csv`) and seeds (`[42, 123, 2026]`).
     - Traffic ablation decision: measure model sensitivity with 13 channels vs 11 channels (due to the 6-Harbour-Tunnel-link IDW proxy).

**Exit Criteria for Checkpoint `Phase 4B-R`**: `pytest` runs green offline (`100%` pass), `api.py` passes NaN & metadata tests, `frontend` builds cleanly, `ast` syntax `100%`, and `git status` clean.

---

## 3. Stage C — Evaluation Suite & Hong Kong Baselines (**Checkpoint: Phase 4C-0**)

1. **Implement `src/evaluation/metrics.py` (`HIGHEST MODELING PRIORITY`)**:
   - Port and adapt vectorized metrics from `d4a8d26:src/evaluation/metrics.py` (`compute_masked_mae`, `RMSE`, `MAPE`, `Bias`, `Correlation`, gap-length binned & peak metrics) strictly masked by `M_target_pollutants`.
   - Add probabilistic metrics (`CRPS`, `PICP_95`, `MPIW_95`) evaluated across posterior ensembles.
   - Verify scale consistency (Z-score normalized metrics vs denormalized $\mu\text{g/m}^3$ physical metrics).
2. **Build PyTorch `DataLoader` + Synchronized 16-Station Collator**:
   - Load `X_*.npz`, `M_natural_*.npz`, `normalization_stats.json`, `window_metadata.parquet` (using `start_timestamp` / offset to pair all 16 stations cleanly per timestep -> `(18385, 16, 24, 13)` train, `(3913, 16, 24, 13)` val, `(3889, 16, 24, 13)` test) and `spatial_distance_matrix.npy` (`16x16` verified `[66..83]` index mapping).
3. **Implement & Benchmark Non-Diffusion Baselines on Hong Kong Dataset v1.0**:
   - Classical: `MeanImputer`, `LinearInterpolationImputer`, `SpatialKNNImputer` (using verified `16x16` Haversine distances + fallback temporal).
   - Neural: `CTDI` Hong Kong model (genuine spatial-temporal CNN + Transformer across `16` stations x `24` hours) and `BRITS`.
   - Record all runs under `results/hk/` across all 12 benchmark masks (`mcar_{10..70}`, `block_{10..70}`, `station_outage_{1,2,4,full}`) and `3` seeds `[42, 123, 2026]`, including a dedicated **traffic-proxy ablation** (13 channels vs 11 non-traffic channels).

---

## 4. Stage D & E — Generative Diffusion & SLM Conditioning (**Checkpoints: Phase 4C-1 & 4C-2**)

1. **Stage D (`Phase 4C-1`) — Diffusion Backbone Without SLM**:
   - Implement `CSDI`-style baseline (`A0`), add Spatial Graph prior (`A1`), and raw multi-modal conditioning (`A2`) plus `Spatial-Temporal VAE` (`A6`).
   - Run fast CPU smoke tests on a deterministic subset (`100` windows, `10` diffusion steps) first; execute full 3-seed training/sampling on GPU compute.
2. **Stage E (`Phase 4C-2`) — SLM Context Integration & Full Ablations**:
   - Verify `HuggingFaceSLMContextEncoder` with real lightweight backbone (e.g. `Qwen2.5-0.5B` or `Llama-3.2-1B`) and pre-cache `z_raw` embeddings for all splits using **fixed raw-physical context prompts** (Zero Target Leakage firewall re-audited!).
   - Integrate AdaLN conditioning + denormalized physical regularizers (`L_nonneg`, `L_photo`) -> evaluate `A3` (Full SLM-Diffusion), `A4` (Frozen vs LoRA SLM), and `A5` (`lambda1=lambda2=0`).
   - Connect trained checkpoints & persisted evaluation caches (`results/hk/`) to `api.py` and re-enable `frontend/` Benchmark & Comparison Lab routes cleanly.
