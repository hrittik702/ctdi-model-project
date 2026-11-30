# 02 — Research Documentation & Phase-Wise Audit

---

## 1. Roadmap Version & Authority Analysis

Across the repository, **five primary tracking documents** make overlapping or conflicting claims about phase boundaries, dataset contracts, and readiness:

1. [research/research_status.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/research_status.md) (updated `2026-09-19`) — **Most recent phase tracker**, yet internally contradictory:
   - Header/Section 1 (`lines 1–113`) declare Phases `1`, `1.1`, `2`, `3`, `4A`, `4B`, and `4 Data Finalization` all `COMPLETE` and `PHASE 4C` `NOT STARTED`.
   - Section 2 (`lines 117–140`) lags behind by days/phases: claims `CTDI Reconstruction` says *"Proceed to Phase 3"*, `Context Construction` `IN_PROGRESS` referencing `src/context/builder.py`, and **`Evaluation Suite` `READY`** (`line 136`, directly falsified by `src/evaluation/metrics.py` raising `NotImplementedError`).
2. [research/MASTER_RESEARCH_DOCUMENT.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/MASTER_RESEARCH_DOCUMENT.md) — Architectural & scientific synthesis (`Phase 1–4B` background), mostly authoritative on CTDI paper reconciliation (`Decision D07`, `Finding 6: +1h shift`).
3. [research/research_timeline.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/research_timeline.md) — Chronological engineering log up through `2026-09-19/20`.
4. [configs/experiment_masking.yaml](file:///home/hrittik702/Desktop/ctdi-model-project/configs/experiment_masking.yaml) (`v1.1.0`) — Authoritative runtime config matching frozen package splits & normalization, **except** `block_length_range: [3, 12]` (matches `missingness.py:101`) while seeds `[42, 123, 2026]` conflict with `Experimental Training Protocol.md` (`[42, 123, 999]`).
5. **Conflicting Secondary Specifications**:
   - [Experimental Training Protocol.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Experiments/Experimental%20Training%20Protocol.md) (`lines 8–10`): Uses unbuffered wrong dates (`Train end 2021-02-05 03:00`, `Val 2021-02-05 04:00 to 2021-07-18 13:00`, `Test 2021-07-18 14:00 to 2021-12-31 23:00`, zero purge buffer), `[32, 16, 24, 13]` 4D batching, seeds `[42, 123, 999]`.
   - [Missingness Scenarios & Benchmark Masks.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Experiments/Missingness%20Scenarios%20&%20Benchmark%20Masks.md#L1-L23): Omits `station_outage_full` implemented in [masking_statistics.json](file:///home/hrittik702/Desktop/ctdi-model-project/data/final/CTDI_AirPollution_TrainingDataset_v1.0/metadata/masking_statistics.json#L98-L105).
   - [Baseline Imputation Models.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/Experiments/Baseline%20Imputation%20Models.md#L1-L22): Specifies `Historical Mean/Median`, `Linear/Cubic Spline`, `Spatial KNN K=3`, `BRITS`, `CTDI`, `Spatial-Temporal VAE`, `CSDI`; meanwhile `api.py`/`frontend/` reference `Global Mean`, `Linear`, `KNN (k=5)`, `Simple MLP`, and `CTDI CNN-Transformer`.
   - **Structural Duplication in `research/`**: Linux case-sensitivity produced parallel directories `research/checkpoints/` + `research/Checkpoints/` and `research/reports/` + `research/Reports/`. Three checkpoint files (`2026-09-17_phase_4a.md`, `2026-09-17_phase_4b.md`, `2026-09-19_dataset_v1_finalization.md`) are byte-for-byte duplicated across both directories.

---

## 2. Phase-by-Phase Evidence Audit

### Pre-HK Proof of Concept (Delhi / Beijing Prototypes — `2026-09-11` / `d4a8d26`)
- **Objective & Historical Deliverables**: Implement initial 1x1 CNN + Temporal Transformer (`CTDITemporalTransformer`) in PyTorch and Keras 3 on Delhi CPCB / Beijing Aotizhongxin data, plus baselines (`MeanImputer`, `LinearInterpolationImputer`, `KNNPollutionImputer`, `SimpleMLPImputer`), comparison lab, and benchmark caches.
- **Previously Reported Status**: Historical working prototype prior to HK pivot.
- **Actual Evidence & Audit Status**: **Deleted from `main` in `3695ec0` (`2026-09-12`)**. Preserved in git commit `d4a8d26` (`test_MAE=5.496` PyTorch vs `6.693` linear; `5.698` Keras 3 vs `5.73` linear — note **no spatial cross-station Transformer existed** in `d4a8d26`).
- **Status / Confidence**: `OBSOLETE` | Evidence: `High` (direct git object inspection).

### Phase 0 — Literature & Hong Kong Source Audit (`2026-09-13` to `2026-09-14`)
- **Objective**: Reconstruct CTDI Table I (Yu et al., *IEEE TBD* 2025) and verify HKEPD, meteorology, and HKTD Speedmap data sources without fabrication.
- **Evidence on Disk**: PDF present (`research/CTDI_*.pdf`); raw files verified on disk ([epd_air_quality_2019_2021_hourly.csv](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/air_quality/epd_air_quality_2019_2021_hourly.csv), [hourly_meteorology_16stations_2019_2021.csv](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/meteorology/hourly_meteorology_16stations_2019_2021.csv), [air_quality_stations.csv](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/station_metadata/air_quality_stations.csv), [traffic-speed-info.csv](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/traffic/traffic-speed-info.csv), 629 ATC archive files, 4 XML Speedmap samples); missingness figures `fig_06`–`fig_09` present in `research/Figures/` (while composite `fig_07_08_09` & `fig_10` cited in `2026-09-14.md` are absent).
- **Gaps / Issues**: Primary hashes match manifest, but `data/raw/` file count is **682** vs **683** hardcoded in downstream validators (after `4e6a72d` removed `Untitled.ipynb` & `Untitled-checkpoint.ipynb`). Meteorology uses ERA5 (`rainfall` in `mm`, `wind_speed` in `m/s`) instead of 47-station HKO `visibility` (`km`) and `wind_speed` (`km/h`).
- **Status / Confidence**: `VERIFIED` (primary AQ/met raw files & literature docs) / `PARTIAL` (missing 2 figures; 682 vs 683 count mismatch) | Evidence: `High`.

### Phase 1 & Phase 1.1 — Source-Specific Cleaning & 36-Month Traffic Extraction
- **Planned Deliverables**: Cleaned `clean_air_quality.parquet`, `clean_meteorology.parquet`, and 36 monthly Speedmap Parquet partitions (`774,686` snapshots, `466.8M` rows).
- **Previously Claimed**: `COMPLETE`.
- **Actual Code & Disk Evidence**: Cleaning/extraction/validation scripts exist (`clean_air_quality.py`, `clean_meteorology.py`, `clean_traffic.py`, `extract_complete_traffic.py`, `validate_complete_traffic.py`, `build_provenance.py`). **However**, ALL `data/interim/air_quality/`, `data/interim/meteorology/`, `data/interim/traffic/monthly/`, and `data/interim/metadata/` files are **absent from disk** (removed in `213a961`–`13248a1` cleanup), and `extract_complete_traffic.py` requires network download from DATA.GOV.HK. `src/preprocessing/pipeline.py` raises `NotImplementedError`.
- **Status / Confidence**: `PARTIAL` (scripts exist, interim artifacts absent, blocked on runtime environment & `pyarrow`) | Evidence: `Medium`.

### Phase 2 — Spatio-Temporal Alignment & 13-Channel Grid Construction
- **Planned Deliverables**: `420,864 x 13` aligned grid preserving `55,876` AQ NaNs, `16x16` Haversine matrix, IDW ($p=2$) traffic projection with `+1h` interval shift & CTDI unit fidelity.
- **Previously Claimed**: `COMPLETE` (`9/9` checks).
- **Actual Code & Disk Evidence**:
  - `data/interim/spatial_distance_matrix.npy` (`(16, 16) float32`) exists and passed symmetry/zero-diagonal checks (`High` evidence).
  - `data/interim/aligned/` directory is **absent**; only a stale prototype `data/interim/aligned_hourly_features.parquet` containing `traffic_volume` remains.
  - [build_aligned_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/build_aligned_dataset.py#L27) crashes immediately with `NameError: name 'sys' is not defined`.
  - **Scientific Defects**: (a) [traffic_spatial_mapping.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/traffic_spatial_mapping.py#L108-L187) drops 626/632 links and computes IDW globally across 6 harbour tunnel links even for Tap Mun (`24.74 km` away), computing `idw_weight_local` then discarding it; (b) `temporal_alignment.py` & `traffic_hourly_aggregation.py` never apply the documented `+1h` shift; (c) `wind_speed` stays in `m/s` rather than CTDI `km/h`; (d) `traffic_speed` in output exceeds `111 km/h` (up to `154.54 km/h`).
- **Status / Confidence**: `BROKEN` (script `NameError`, missing interim files, stale `traffic_volume` parquet, major proxy/unit flaws) | Evidence: `High`.

### Phase 3 — 24-Hour Sliding Window Construction & Purged Splits
- **Planned Deliverables**: `420,496` windows `(24, 13)`, `M_natural` masks, `window_metadata.parquet`, leakage-safe chronological splits.
- **Previously Claimed**: `COMPLETE` (`8/8` checks).
- **Actual Code & Disk Evidence**: `build_windows.py` and `validate_windows.py` exist (syntactically valid); `src/dataset/windowing.py` raises `NotImplementedError`. `data/interim/windows/` is **absent on disk**, though its outputs survived downstream in Frozen Dataset v1.0 (`294,160 + 62,608 + 62,224 = 418,992` split windows + `1,504` excluded buffer windows = `420,496`, matching `window_id` span `0..420495`).
- **Status / Confidence**: `PARTIAL` (source scripts syntactically valid & outputs preserved in `data/final/`, but `data/interim/windows/` missing and pipeline non-runnable) | Evidence: `High`.

### Phase 4A — Context Representation & SLM Architecture Specification
- **Planned Deliverables**: Leakage-free prompt synthesis, qualitative meteorological/traffic/missingness descriptors, frozen SLM encoder + projection `z_C`, unit tests.
- **Previously Claimed**: `COMPLETE` (`5/5` tests passing).
- **Actual Code & Verification Evidence**:
  - `src/context/` (`context_features.py`, `context_serializer.py`, `context_builder.py`, `slm_encoder.py`) implements deterministic features, `narrative`/`key_value`/`json` prompts, substring leakage assertion, and `MockSLMContextEncoder`.
  - **Runtime & Logic Failures**: Circular wind mean bug (`[359°, 1°] -> 180° southerly`); `start_timestamp` ignored when `month` omitted (`month=0 -> 'autumn'`); mixed block+isolated outage mislabeled `'intermittent sporadic dropouts'`; physical thresholds break silently on Z-scored tensors; `HuggingFaceSLMContextEncoder` untested & blocked (`torch`/`transformers` uninstalled); `d_diff` conflict (`128` vs `512`); `test_context_builder_with_real_window` points to missing `data/interim/windows/*.parquet`.
- **Status / Confidence**: `PARTIAL` / `BROKEN` | Evidence: `High` (direct Python execution of `context_features.py` + `pytest` failure).

### Phase 4B & Phase 4 Data Finalization — Experimental Dataset & Frozen Package v1.0
- **Planned Deliverables**: Train-only normalization stats, leakage-safe split manager, deterministic MCAR/Block/Outage test masks with target firewall, self-contained checksummed package `v1.0`, QC & teammate consumption tests.
- **Previously Claimed**: `COMPLETE & AUDIT-VERIFIED` (`17/17` / `23/23` tests, `15/15` package validation, `46/46 SHA256 OK`).
- **Actual Evidence on `2026-11-29`**:
  - **Artifacts (`data/final/`)**: `46/46 SHA256SUMS OK`; NPZ tensor geometry, raw physical ranges, NaN parity, and 12 test mask firewalls **directly verified** (`High`).
  - **Code, Tests & Package Docs**: `src/dataset/split.py:121` has an uncommitted `IndentationError`; `test_experimental_dataset.py` (`12` functions) & `validate_final_dataset.py` fail due to missing `data/interim/` and `682` vs `683` raw count; `overview.ipynb` double-denormalizes tensors; `Phase 4C Training Data Manifest.md` lists `North (NT)` instead of `Tap Mun`, writes `419,496` instead of `420,496`, and cites missing test filenames; `Final Training Dataset v1.0.md` lists wrong channels, wrong NPZ keys, and wrong stats.
- **Status / Confidence**: `VERIFIED` (frozen binary/checksum artifacts) / `BROKEN` (dataset module code, verification scripts, and test suite) | Evidence: `High`.

### Phase 4C — Model Architecture, Training & Conditioning (Current Target Phase)
- **Planned Deliverables**: Spatial graph layers on `16x16` matrix, temporal Transformer denoising backbone, AdaLN conditioning on `e_k` and `z_C`, composite loss (`L_diff + L_nonneg + L_photo`), classical/DL/generative baselines, training loops, evaluation suite (`CRPS`, `PICP`, `MPIW`, `MAE`, `RMSE`, `MAPE`), ablation matrix A0–A6, checkpointing.
- **Previously Claimed**: `NOT STARTED` (except `research_status.md` Table 2 falsely marking `Evaluation Suite: READY` and `Baselines / Diffusion: IN_PROGRESS`).
- **Actual Evidence**: Zero model classes (`src/models/__init__.py` empty), zero training scripts, zero evaluation functions (`src/evaluation/metrics.py` raises `NotImplementedError`), zero checkpoints, and unresolved tensor-shape/normalization blockers against Frozen Dataset v1.0.
- **Status / Confidence**: `NOT STARTED` | Evidence: `High`.

### Phase 5+ — External Generalization & Studio Integration
- **Planned Deliverables**: Beijing dataset cross-evaluation, experiment history persistence, full FastAPI comparison/imputation backend (`14` routes), live dashboard curves.
- **Actual Evidence**: UI components (`ModelComparisonLabView`, `LiveImputationView`) scaffolded on stale assumptions; backend stubs return empty lists / `None` / 404.
- **Status / Confidence**: `PLANNED` (research eval) / `PARTIAL` (UI shell) | Evidence: `High`.
