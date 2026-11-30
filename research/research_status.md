# Research Status Dashboard

**Project**: Context-Aware Generative Imputation of Air Pollution Using SLM-Conditioned Diffusion  
**Benchmark Reference**: Yu et al., *"CTDI: CNN-Transformer-Based Spatial-Temporal Missing Air Pollution Data Imputation"*, IEEE Transactions on Big Data, 2025.  
**Last Updated**: 2026-11-30

> [!IMPORTANT]
> **Recovery & Stabilization Status (Phase 4B-R — CLOSED: `COMPLETE WITH APPROVED DEFERRALS`):**
> - **Phase 4B-R.1** (Environment & Dependencies): **`COMPLETE`** (`uv`-managed Python 3.12.16, CPU PyTorch `2.15.0+cpu`, `143` compatible packages)
> - **Phase 4B-R.2** (Codebase & Import Recovery): **`COMPLETE`**
> - **Phase 4B-R.3** (Dataset Integrity & Offline Reproducibility): **`PARTIAL`** (`46/46` frozen `SHA256SUMS` intact, `682/682` raw files tracked, 11 non-traffic channels & 12 test masks reproduced; upstream 36-month traffic archives absent locally — Decision **D11**)
> - **Phase 4B-R.4A** (Scientific Dataset Investigation): **`COMPLETE`** (audited `S02` doubling, `6`-link harbour proxy, `0h` join, `m/s` wind unit, `420,496` window accounting)
> - **Phase 4B-R.4B** (Approved Scientific Corrections & Canonical Dataset Contract): **`COMPLETE`** (upstream traffic/IDW fixes, `configs/hong_kong_dataset_contract.json`, `hk-b` 11-channel default, synchronized `[B, 16, 24, C]` loader, `configs/*.json` artifacts, corrected overview notebook & regression tests)
> - **Phase 4B-R.5** (Scientific Context Extraction & SLM Encoder Recovery): **`COMPLETE`** (circular wind `R`-guarded stats, `Asia/Hong_Kong` temporal/seasonal parsing, `m/s` physical guards & `log1p` inverse normalization, non-exclusive mixed missingness, `hk-a`/`hk-b`/`hk-c`/`hk-c-local-mask-v1` synchronized `[B, 16, D]` & `[B, D]` context API, counterfactual leakage verification, deterministic mock vs offline-only HF wrapper in `configs/hk_context_contract_v1.json`; *actual pretrained SLM inference NOT VERIFIED locally — zero local weights*)
> - **Phase 4B-R.6** (Architecture, Scientific Specification & Frontend–Backend Reconciliation): **`COMPLETE`** (`configs/hk_architecture_contract_v1.json` + `src/architecture/contract.py` validators; `[B, 16, 24, C]` input vs `[B, 16, 24, 5]` 5-pollutant target contract; provisional `d_context = 128` / station-level `[B, 16, D_context]` defaults; `M_observed`/`M_target` Boolean mask algebra; differentiable physical-unit `ReLU(-x_phys)^2` spec & disabled heuristic `L_photo`; neutral wind semantics & cache key `v2.1.0`; `SafeJSONResponse` NaN->null, `window_metadata.parquet` HKT lookup & purged-buffer `404` protection, thread-safe cold-start initialization, `/api/capabilities`, `HTTP 501` unimplemented-model gating, legacy Delhi/Keras UI cleanup, and `152/152` passing automated tests)
> - **Phase 4B-R.7** (Final Comprehensive Recovery Verification & Phase 4C Readiness Gate): **`COMPLETE`** (`152/152` tests in `74.39s`, `15/15` validator checks, `46/46` SHA-256s, `682/682` raw files, `0.00e+00` train-only norm residual, `0h` cross-split overlap, `23`-thread backend concurrency check, `/tmp` offline venv & Vite build verification, independent Chromium QA across all `10` views; see [`recovery/phase-4b-r/4b-r-7/README.md`](recovery/phase-4b-r/4b-r-7/README.md))
> - **Phase 4C-0 Readiness**: **`READY`** (`Phase 4C-0` Metrics + Validation Masking + Baselines + HK CTDI $\to$ `Phase 4C-1` Numerical Diffusion $\to$ `Phase 4C-2` SLM-Conditioned Diffusion — **NOT STARTED**, awaiting human Git checkpoint sign-off)

---

### Historical Pre-Audit Pipeline Milestones (2026-09-19 Reference)
**Raw Data Acquisition Status**: **`COMPLETE`**  
**Phase 1 Status (Source-Specific Cleaning & Full Extraction)**: **`COMPLETE`**  
- `TRAFFIC SOURCE ACQUISITION`: **`COMPLETE`**  
- `TRAFFIC SOURCE VALIDATION`: **`COMPLETE`**  
- `TRAFFIC FULL EXTRACTION`: **`COMPLETE`** ($774,686$ snapshots, $466,829,497$ records across $36$ months; *note: 36 external monthly ZIP archives deferred offline per Phase 4B-R.4A D11, with upstream month-boundary overlap and unnormalized IDW fixed in Phase 4B-R.4B*)
**Phase 2 Status (Temporal & Spatial Alignment)**: **`COMPLETE`** *(Note: frozen interim speed stats `[34.76, 154.54]` km/h contained 36 doubled month-boundary timestamps fixed cleanly in runtime config `hk-c` via `hk-traffic-double-aggregation-fix-v1`, while `hk-b` is default)*
- `TEMPORAL & SPATIAL ALIGNMENT`: **`COMPLETE`** ($420,864$ station-hours, $16$ stations $\times$ $26,304$ hours, $13$ canonical stored channels; `418,992` active / `420,496` calendar windows; `wind_speed` in native `m/s`)
- `NATURAL AQ MISSINGNESS CONSERVATION`: **`COMPLETE`** ($55,876$ NaNs preserved bit-for-bit)  
- `METEOROLOGY COMPLETENESS`: **`COMPLETE`** ($0$ NaNs, physical bounds verified)  
- `TRAFFIC SPATIAL RESOLUTION`: **`COMPLETE`** (IDW $p=2$ on verified links, $0$ synthetic coordinates fabricated, $0$ artificial 0 km/h fills)  
- `3D TENSOR RESHAPEABILITY`: **`VERIFIED`** ($(420864, 13) \to (16, 26304, 13)$)  
**Phase 3 Status (24-Hour Window Construction & Natural Missingness Representation)**: **`COMPLETE`**  
- `24-HOUR SLIDING WINDOWS`: **`COMPLETE`** ($420,496$ windows across $16$ stations, $26,281$ windows/station, shape $(24, 13)$)  
- `NATURAL MISSINGNESS MASKS`: **`COMPLETE`** ($M \in \{0, 1\}^{24 \times 13}$, $100\%$ bit-for-bit agreement with NaNs, $0$ imputation)  
- `LEAKAGE-SAFE CHRONOLOGICAL SPLITS`: **`COMPLETE`** (Train: 294,160; Val: 62,608; Test: 62,224; 24h Purge Buffers: 1,504)  
- `INTERIM WINDOW ARTIFACTS`: **`COMPLETE`** (`24h_windows.parquet`, `missingness_masks.parquet`, `window_metadata.parquet`)  
**Phase 4A Status (Context Representation & SLM Architecture Specification)**: **`COMPLETE`**  
- `SLM CONTEXT ARCHITECTURE`: **`COMPLETE`** (15 required sections in `research/Architecture/SLM Context Architecture.md`)  
- `CONTEXT BUILDER SCAFFOLDING`: **`COMPLETE`** (`src/context/` modules for features, serializer, builder, SLM encoder)  
- `ZERO-TARGET LEAKAGE FIREWALL`: **`VERIFIED`** (Exogenous features only; 0 hidden target leakage)  
- `UNIT TEST COVERAGE`: **`VERIFIED`** (5/5 unit tests passed in `tests/test_context.py`)  
**Phase 4B Status (Experimental Dataset Construction & Masking Protocol)**: **`COMPLETE & AUDIT-VERIFIED`**  
- `TRAIN-ONLY NORMALIZATION`: **`COMPLETE`** (Fitted strictly on 294,528 train station-hours; primary canonical contract `z_score`, ablation contracts `min_max`, `robust`, `log1p` [true reversible with non-negative guarantee], and `wind_circular_14ch`; `normalization_stats.json`)  
- `LEAKAGE-SAFE CHRONOLOGICAL SPLIT`: **`COMPLETE`** (Reconciled purge buffers: 24h calendar day, 25.0h physical gap, 752 excluded sliding windows per buffer; `split_indices.parquet`, `split_manifest.json`)  
- `BENCHMARK EVALUATION MASKS`: **`COMPLETE`** (Pre-computed for 62,224 test windows: Point MCAR [10%, 30%, 50%, 70%], trimmed Temporal Block MAR [10%, 30%, 50%, 70% with dev < 0.07%], and deterministic rotating Station Outages S1, S2, S4, S_full; `test_benchmark_masks.parquet`)  
- `TARGET PARTITION INVARIANTS`: **`VERIFIED`** ($M_{\text{nat}} == M_{\text{obs}} + M_{\text{tgt}}$; 0 natural NaNs converted to targets across all 7,261,392 eligible cells)  
- `QUALITY CONTROL AUDIT`: **`VERIFIED`** (17/17 automated tests passed across the project in 8.70s; 15/15 in `test_experimental_dataset.py`)  
**Phase 4 Data Finalization Status (Frozen Training Package v1.0)**: **`COMPLETE & VERIFIED`**  
- `FROZEN PACKAGE`: **`COMPLETE`** (`data/final/CTDI_AirPollution_TrainingDataset_v1.0/`, 46 files, ~121 MB total footprint)  
- `DUAL REFORMATTING`: **`COMPLETE`** (Dual Parquet & dense NumPy NPZ tensors across train, validation, and test partitions)  
- `BENCHMARK MASKS`: **`COMPLETE`** (All 12 evaluation scenarios pre-computed in NPZ and Parquet under `masks/`)  
- `METADATA STANDARDIZATION`: **`COMPLETE`** (`channel_schema.csv`, `station_metadata.csv`, `split_manifest.csv`, `window_metadata.parquet`, `normalization_stats.json`, `masking_statistics.json`)  
- `PACKAGE VALIDATION`: **`VERIFIED`** (15/15 automated validation checks passed with 100% success; `validate_final_dataset.py`)  
- `DETERMINISTIC REPRODUCIBILITY`: **`VERIFIED`** (0 bitwise hash mismatches across regeneration runs)  
- `CRYPTOGRAPHIC CHECKSUMS`: **`VERIFIED`** (All 46 files verified `OK` against `checksums/SHA256SUMS`)  
- `TEAMMATE CONSUMPTION`: **`VERIFIED`** (PyTorch DataLoader and Pandas pipelines verified; 23/23 tests passed in 12.51s)  
- `RAW DATA IMMUTABILITY`: **`VERIFIED`** (683/683 files identical bit-for-bit against manifest)  
**Current Operational Status**: **`DATASET_V1_FROZEN_AND_PACKAGED`**  
**Next Phase**: **`PHASE 4C — MODEL ARCHITECTURE SCAFFOLDING & DENOISING BACKBONE IMPLEMENTATION`** (NOT STARTED; awaiting user authorization)

---

## 1. Phase Status Summary

### COMPLETED:
- **PHASE 1 — SOURCE-SPECIFIC CLEANING & FULL EXTRACTION**: **`COMPLETE`**
  - Clean Air Quality (`data/interim/air_quality/clean_air_quality.parquet`): 420,864 rows, 16 stations, 26,304 hours, 55,876 natural missing values preserved without imputation, 0 duplicates.
  - Clean Meteorology (`data/interim/meteorology/clean_meteorology.parquet`): 420,864 rows, 16 stations, 26,304 hours, 0 missing, 0 duplicates, physical ranges verified, `rainfall` strictly preserved as rainfall (NEVER visibility).
  - Complete Traffic Extraction (`data/interim/traffic/clean_traffic_speedmap_complete.parquet`): Complete 3-year historical archive extraction: **774,686 snapshots** processed across all 36 months, **466,829,497 records** extracted, 0 missing dates ($1,096/1,096$ calendar days present), 632 unique links in union, speeds in $[0, 111]\text{ km/h}$ (mean $57.66\text{ km/h}$), raw saturation categories preserved, documented ordinal mapping specification established (GOOD=0.0, AVERAGE=0.5, BAD=1.0). Zero spatial IDW or station aggregation applied.
- **PHASE 2 — TEMPORAL & SPATIAL ALIGNMENT**: **`COMPLETE`**
  - Aligned 13-Channel Dataset (`data/interim/aligned/aligned_hourly_station_data.parquet`): 420,864 rows $\times$ 19 columns ($6.42\text{ MB}$), exact primary grid preservation.
  - Intermediate AQ + Met (`data/interim/aligned/aligned_air_met_hourly.parquet`): 420,864 rows, 14 columns ($5.2\text{ MB}$).
  - Link-Level Traffic Aggregation (`data/interim/aligned/traffic_hourly_link_data.parquet`): 15,725,618 records across 632 links and 26,154 unique hours ($76.78\text{ MB}$).
  - Station Traffic Projection (`data/interim/aligned/traffic_station_hourly.parquet`): 418,448 rows ($2.1\text{ MB}$), 99.43% coverage, 2,416 natural archive missing hours preserved as NaN (zero 0 km/h filling).
  - Spatial Distance Matrix (`data/interim/aligned/spatial_distance_matrix.npy`): $16 \times 16$ symmetric Haversine matrix, zero diagonal.
  - Automated Validation Suite: 9/9 checks passed with 0 errors (`data/interim/aligned/alignment_validation.json`).
  - Cryptographic Raw Immutability: 100% verified across 683 files in `data/raw/` (0 modified, 0 added, 0 deleted).
- **PHASE 3 — 24-HOUR TEMPORAL WINDOWS & NATURAL MISSINGNESS MASKS**: **`COMPLETE`**
  - 24-Hour Windows (`data/interim/windows/24h_windows.parquet`): $420,496\text{ rows}$, shape $(24, 13)$, $62.73\text{ MB}$.
  - Missingness Masks (`data/interim/windows/missingness_masks.parquet`): $420,496\text{ rows}$, shape $(24, 13)$, $3.23\text{ MB}$.
  - Window Metadata (`data/interim/windows/window_metadata.parquet`): $420,496\text{ rows} \times 14\text{ columns}$, $3.88\text{ MB}$.
  - Automated Validation Suite: 8/8 checks passed with 0 errors (`data/interim/windows/window_validation.json`).
  - Leakage Safeguards: 24-hour temporal purge buffers verified; zero frame overlap across train/val/test splits.
  - Cryptographic Raw Immutability: 100% verified across 683 files in `data/raw/` (0 modified, 0 added, 0 deleted, 0 missing).
- **PHASE 4A — CONTEXT REPRESENTATION & SLM ARCHITECTURE SPECIFICATION**: **`COMPLETE`**
  - Primary Architecture Document: `research/Architecture/SLM Context Architecture.md` (15 mandatory sections covering motivation, context modalities, SLM interfaces, AdaLN conditioning, information leakage firewalls, candidate matrix, ablation matrix, and open decisions).
  - Code Scaffolding: `src/context/` (`context_features.py`, `context_serializer.py`, `context_builder.py`, `slm_encoder.py`).
  - Descriptor Standards: Official HKO warnings (Cold $\le 12^\circ\text{C}$, Hot $\ge 33^\circ\text{C}$, Amber/Red/Black rainstorms, Beaufort scales, monsoon regimes).
  - Verification: 5/5 unit tests passed (`tests/test_context.py`).
  - Zero-Target Leakage: Programmatically verified firewall preventing $\mathbf{X}_{\text{hidden}}$ leakage into prompt synthesis.
  - Zero Model Training: Pure architecture specification and design scaffolding; zero diffusion or SLM training executed.
- **CTDI Reference Specification**: Fully audited from IEEE paper PDF ([`CTDIDataset Specifications.md`](Dataset/CTDIDataset%20Specifications.md)).
- **Air-Quality Dataset**: Acquired, validated, 100% complete ($16 \times 26,304 = 420,864$ rows, 55,876 missing values matching CTDI).
- **Meteorological Source**: Acquired (ECMWF ERA5 continuous surface reanalysis at the 16 air station coordinates).
- **Visibility Recovery Investigation**: Completed and closed ([`Visibility Data Recovery & Provenance Report.md`](Reports/Visibility%20Data%20Recovery%20&%20Provenance%20Report.md)).
- **Rainfall Substitution Decision**: Formally adopted (`[DECISION]`) for Channel 9 of `ctdi_aligned_reconstructed`.
- **Traffic Source Investigation**: Completed (Parent 1st Gen Speedmap system verified with 607 baseline links).
- **Traffic Temporal Coverage Audit**: Completed and passed (774,686 snapshots across 36/36 months, 100% coverage of 2019–2021).

- **PHASE 4B — EXPERIMENTAL DATASET CONSTRUCTION & MASKING PROTOCOL**: **`COMPLETE & AUDIT-VERIFIED`**
  - Primary Document: `research/Experiments/Experimental Dataset Construction & Masking Protocol.md` (16 formal sections covering normalization, splits, masking, targets, leakage, and reproducibility).
  - Train-Only Normalization: `normalization_stats.json` fitted strictly on 294,528 training station-hours (zero validation or test leakage). Primary canonical contract `z_score`, ablation contracts `min_max`, `robust`, `log1p` (true reversible with non-negative guarantee), and `wind_circular_14ch`.
  - Chronological Split Manifest: `split_manifest.json` and `split_indices.parquet` (reconciled purge buffers: 24h calendar day, 25.0h physical gap, 752 excluded sliding windows per buffer).
  - Benchmark Evaluation Masks: `test_benchmark_masks.parquet` ($7.39\text{ MB}$, pre-computed for all 62,224 test windows across MCAR [10%, 30%, 50%, 70%], trimmed Block [10%, 30%, 50%, 70% with dev < 0.07%], and deterministic rotating Station Outages S1, S2, S4, S_full).
  - Target Partition Invariant: $M_{\text{nat}} == M_{\text{obs}} + M_{\text{tgt}}$ verified across all cells (0 natural NaNs converted to targets).
  - Quality Control: 17/17 automated tests passed across the project in 8.70s (15/15 in `test_experimental_dataset.py`).
  - Zero Model Training: Dataset construction and masking specifications only; zero model parameters tuned.

- **PHASE 4 DATA FINALIZATION — FROZEN TRAINING PACKAGE v1.0**: **`COMPLETE & VERIFIED`**
  - Primary Document: [`Final Training Dataset v1.0.md`](Dataset/Final%20Training%20Dataset%20v1.0.md).
  - Frozen Package: `data/final/CTDI_AirPollution_TrainingDataset_v1.0/` (~121 MB total footprint across 46 files).
  - Dual Parquet & NPZ Tensors: Train ($294,160$ windows), Validation ($62,608$ windows), Test ($62,224$ windows).
  - Benchmark Evaluation Masks: Pre-computed for all 12 evaluation scenarios (MCAR, Block, Station Outage).
  - Standardized Metadata: Channel schema, station metadata, split manifest, window metadata, normalization stats, masking statistics.
  - Quality Control: 15/15 checks passed in `validate_final_dataset.py`, 0 bitwise hash mismatches across regeneration runs, 46/46 SHA-256 hashes OK, 23/23 tests passed in pytest suite (`test_teammate_consumption.py`).
  - Raw Data Immutability: 100% verified across 683 raw files (0 modified, 0 added, 0 deleted).
  - Zero Model Training: Phase 4C model architecture NOT started.

### PENDING:
- None for Phase 1, Phase 1.1, Phase 2, Phase 3, Phase 4A, Phase 4B, or Phase 4 Data Finalization.

### NEXT PHASE:
- **Phase 4C-0 (`READY` — Awaiting Human Checkpoint Sign-Off) $\to$ Phase 4C-1 $\to$ Phase 4C-2**:
  1. **`Phase 4C-0`**: Deterministic validation-split masking protocol, physical-unit (`ug/m3`) `src/evaluation/metrics.py` on `M_target == 1`, stateless window evaluation runner, statistical/ML baselines (`E1`, `E2`), and Hong Kong CTDI (`E3`).
  2. **`Phase 4C-1`**: Spatial Haversine GCN + 24h Temporal Transformer conditional diffusion (`E4` `hk-a`, `E5` `hk-b`, `E10`) + differentiable physical `L_nonneg` (`L_photo` disabled by default `lambda_photo = 0.0`).
  3. **`Phase 4C-2`**: Trusted local SLM weight provisioning, `z_raw` caching, trainable projection + AdaLN (`E7`, `E8`, `E9`), parameter-matched non-LM MLP (`E6`), and random/shuffled controls.
  *(Note: Zero models or metrics have been trained or executed yet).*

---

## 2. Project Component Status Dashboard

| Research Area | Status | Direct Empirical Evidence | Remaining Work |
| :--- | :---: | :--- | :--- |
| **Literature** | **`VERIFIED`** | Exhaustive textual/tabular audit of Yu et al. (IEEE TBD 2025). Authoritative specification documented in [`CTDIDataset Specifications.md`](Dataset/CTDIDataset%20Specifications.md). | Ongoing literature tracking of foundation time-series models. |
| **CTDI Reconstruction** | **`VERIFIED`** | Full consistency matrix ([`CTDI Dataset Consistency Matrix.md`](Dataset/CTDI%20Dataset%20Consistency%20Matrix.md)) and source fidelity report ([`ctdi source fidelity report.md`](Reports/ctdi%20source%20fidelity%20report.md)) published. 13-channel storage & `hk-b` (`11ch`) default reconciled. | Ready for `Phase 4C-0` HK CTDI (`E3`) implementation. |
| **Air-Quality Dataset** | **`VERIFIED`** | EPD 2019–2021 continuous hourly dataset: 420,864 rows, 16 stations, 0 duplicates, 0 negative values. Total missing values: 55,876 ($99.99995\%$ match to paper's 55,875). Classified as `EXACT SOURCE MATCH`. | None. Air quality raw data is fully validated and immutable. |
| **Meteorology Dataset** | **`VERIFIED_DIFFERENCE`** | ERA5 surface reanalysis (420,864 rows, 16 stations, `wind_speed` in `m/s`). Retrospective 10-min AWS visibility proved `[IRRECOVERABLE]` from public open data; ERA5 `rainfall` (`mm`) adopted for Channel 9 ([`Rainfall Feature Investigation.md`](Reports/Rainfall%20Feature%20Investigation.md)). | Included cleanly in default `hk-b` (`11` channels). |
| **Traffic Dataset** | **`PARTIALLY_VERIFIED`** | Historical 6-link Cross-Harbour tunnel IDW proxy audited in Phase 4B-R.4A/4B-R.4B (`hk-c` applies runtime `/2.0` month-boundary fix on `36` doubled timestamps; `hk-c-local-mask-v1` masks `5` stations `>10 km`; external 36-month Speedmap ZIP archives deferred offline per Decision `D11`). | Evaluate `hk-b` vs `hk-c` in `E10` ablation; default `hk-b` has zero traffic dependency. |
| **Raw Data Integrity** | **`VERIFIED`** | 100% cryptographic immutability verified across all `682` Git-tracked files in `data/raw/` (`verify_raw_manifest()` + `source_manifest.json`). | Maintain absolute raw immutability throughout all project phases. |
| **13-Channel Alignment & Loader** | **`VERIFIED`** | Frozen `CTDI_AirPollution_TrainingDataset_v1.0` (`46/46` SHA-256 OK) paired with `HongKongSpatialTemporalDataset` (`train=18,385`, `val=3,913`, `test=3,889` synchronized `[16, 24, C]` groups; `418,992` active / `420,496` calendar windows). | Ready for `Phase 4C-0` baselines. |
| **Spatial Alignment** | **`VERIFIED`** | Canonical 16-station ordering `[66, 69..83]` and symmetric zero-diagonal Haversine matrix `[16, 16]` (km) verified in `configs/hk_spatial_contract_v1.json`. | Ready for `Phase 4C-0`/`4C-1` spatial priors. |
| **Missingness & EDA** | **`VERIFIED`** | Corrected physical-unit overview notebook executed at [`hong_kong_dataset_overview_corrected.ipynb`](Dataset/Analysis/hong_kong_dataset_overview_corrected.ipynb); `12` test benchmark masks verified (`0` natural NaNs in `M_target`). | Define deterministic `val`-split masking protocol in `Phase 4C-0`. |
| **Normalization** | **`VERIFIED`** | Train-only z-score parameters fit strictly on 294,528 training station-hours. Validated in `normalization_stats.json` and [`Final Training Dataset v1.0.md`](Dataset/Final%20Training%20Dataset%20v1.0.md). | Complete and frozen for Dataset v1.0. |
| **Dataset Packaging** | **`VERIFIED`** | Frozen training package `CTDI_AirPollution_TrainingDataset_v1.0` (~121 MB, 46 files, dual Parquet/NPZ, 12 masks). Audited in [`Final Training Dataset v1.0.md`](Dataset/Final%20Training%20Dataset%20v1.0.md). | Ready for teammate model development. |
| **Context Construction** | **`VERIFIED`** | Leak-free configuration-aware `EnvironmentalContextBuilder` (`v2.1.0`) implemented in `src/context/` with neutral directional wind regimes and collision-resistant cache keys (`configs/hk_context_contract_v1.json`). | Ready for Phase 4C-2 controlled ablations. |
| **SLM Integration** | **`PARTIALLY_VERIFIED`** | `MockSLMContextEncoder` (`is_mock=True`) verified for pipeline testing; `HuggingFaceSLMContextEncoder` (`local_files_only=True`, `torch.no_grad()` detached output) structurally verified, **no local pretrained weights in workspace (`NOT VERIFIED` for real pretrained inference)**. | Provision trusted local SLM weights in Phase 4C-2. |
| **Diffusion Denoiser** | **`NOT_STARTED`** | Reconciled `[B, 16, 24, C] -> [B, 16, 24, 5]` specification, provisional `d_context=128` / `[B, 16, D_context]` defaults, and tensor validators in `configs/hk_architecture_contract_v1.json` and `src/architecture/contract.py`. | Implement PyTorch denoiser in Phase 4C-1 / 4C-2. |
| **Training Pipeline** | **`NOT_STARTED`** | Reconciled masked denoising on `M_target == 1` and differentiable physical-unit `ReLU(-x_phys)^2` (`L_photo` disabled by default) in [`Loss Functions & Objectives.md`](Architecture/Loss%20Functions%20&%20Objectives.md). | Implement training loop in Phase 4C-0 / 4C-1. |
| **Evaluation Suite** | **`NOT_STARTED`** | Physical-unit (`ug/m3`) metric contracts specified on `M_target` in [`Evaluation Metrics.md`](Experiments/Evaluation%20Metrics.md); `src/evaluation/metrics.py` intentionally raises `NotImplementedError` prior to Phase 4C-0. | Implement executable metric harness in Phase 4C-0. |
| **Baselines** | **`NOT_STARTED`** | Fair baseline suite (`E1`–`E3`: Mean, Interp, IDW, KNN, MLP, BRITS, HK CTDI) specified in `configs/hk_architecture_contract_v1.json`. | Implement & benchmark in Phase 4C-0. |
| **Ablation Studies** | **`NOT_STARTED`** | Reconciled 10-family experimental matrix (`E1`–`E10`) with random/shuffled/non-LM MLP controls in [`Ablation Study Plan.md`](Experiments/Ablation%20Study%20Plan.md). | Execute in Phase 4C-0 / 4C-1 / 4C-2. |
| **Documentation** | **`READY`** | Complete modular research architecture, master research document, decision records, daily checkpoints, consistency matrix, paper specification, source fidelity report, visibility report, and integrity manifest established in `research/`. | Maintain continuously under Automatic Documentation Protocol. |

---

## 3. Allowed Status Definitions

- **`NOT_STARTED`**: Architectural or experimental design exists conceptually, but no code or data has been implemented.
- **`IN_PROGRESS`**: Active design, coding, or preliminary testing is underway.
- **`VERIFIED`**: Directly inspected, tested, and validated with empirical evidence and mathematical proof.
- **`VERIFIED_DIFFERENCE`**: Rigorously audited and proven to differ from the published reference, with full scientific justification and proof of irrecoverability.
- **`PARTIALLY_VERIFIED`**: Certain aspects verified, but subcomponents require correction or source alignment.
- **`BLOCKED`**: Cannot proceed to execution due to missing external data, unresolved prerequisites, or safety assertions.
- **`FAILED`**: Attempted approach proven scientifically or operationally unviable and officially rejected.
- **`READY`**: Component code/specifications are fully validated and awaiting upstream dependencies before execution.
- **`SUPERSEDED`**: Prior assumption or intermediate result overturned and replaced by newer evidence.
- **`IRRECOVERABLE`**: Proven unavailable from any public open data repository, API, or legitimate open-access archive.
