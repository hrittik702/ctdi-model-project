# Phase 4B-R.3 — Hong Kong Preprocessing Pipeline & Orchestration Architecture

## 1. Authoritative Dependency Graph

```text
data/raw/ (682 tracked files)
  ├── epd_air_quality_2019_2021_hourly.csv ──▶ [clean_air_quality.py] ──────▶ clean_air_quality.parquet (420,864 x 8)
  ├── hourly_meteorology_16stations_2019_2021.csv ─▶ [clean_meteorology.py] ─▶ clean_meteorology.parquet (420,864 x 9)
  ├── traffic/samples/*.xml ──────────────────▶ [clean_traffic.py] ─────────▶ clean_traffic_speedmap_snapshots.parquet (2,413)
  ├── all raw files + source_manifest.json ───▶ [build_provenance.py] ──────▶ raw_data_sha256_manifest.json & provenance_metadata.json
  └── station_metadata + traffic-speed-info ──▶ [compute_station_distance_matrix + compute_spatial_weights]
                                                  ├── spatial_distance_matrix.npy (16, 16)
                                                  └── station_traffic_mapping.parquet (96 pairs)
        │
        ▼  (Phase 2.1: temporal_alignment.py)
  aligned_air_met_hourly.parquet (420,864 x 14)

[EXTERNAL HTTP DEPENDENCY: DATA.GOV.HK 36 monthly Speedmap ZIPs / 774,686 XMLs]
  └── [extract_complete_traffic.py] ─▶ monthly/traffic_speedmap_YYYYMM.parquet (466.8M rows)
        └── [validate_complete_traffic.py]
              └── [traffic_hourly_aggregation.py] ─▶ traffic_hourly_link_data.parquet (15.7M x 7)
                    └── [traffic_spatial_mapping.py] ─▶ traffic_station_hourly.parquet (418,448)
                          │
                          ▼ (Phase 2.4/2.5: build_aligned_dataset.py + validate_alignment.py)
                    aligned_hourly_station_data.parquet (420,864 x 19)
                          │
                          ▼ (Phase 3: build_windows.py / src.dataset.windowing + validate_windows.py)
                    windows/{24h_windows, missingness_masks, window_metadata}.parquet (420,496)
                          │
                          ▼ (Phase 4B: build_experimental_datasets.py + split/normalization/missingness)
                    experiments/{normalization_stats.json, split_indices.parquet, test_benchmark_masks.parquet}
                          │
                          ▼ (Phase 4 Final: build_final_package.py + validate_final_dataset.py)
                    data/final/CTDI_AirPollution_TrainingDataset_v1.0/ (46 SHA256SUMS files)
```

## 2. Script Classification (Active vs. Obsolete)

- **Authoritative Offline Stages (Runnable Locally Today)**: `clean_air_quality.py`, `clean_meteorology.py`, `clean_traffic.py`, `build_provenance.py`, `temporal_alignment.py`, `compute_station_distance_matrix` (`build_aligned_dataset.py`), `compute_spatial_weights` (`traffic_spatial_mapping.py`).
- **Authoritative Traffic & Downstream Stages (Require 36-Month Traffic Archive / Aligned Grid)**: `extract_complete_traffic.py` (network download), `validate_complete_traffic.py`, `traffic_hourly_aggregation.py`, `run_traffic_spatial_mapping()` (`traffic_spatial_mapping.py`), `build_aligned_dataset()`, `validate_alignment.py`, `build_windows.py`, `validate_windows.py`, `build_experimental_datasets.py`, `build_final_package.py`, `validate_final_dataset.py`.
- **Obsolete Prototype (Excluded from Execution Graph)**: [`src/preprocessing/alignment.py`](../../../../src/preprocessing/alignment.py) — historical September 13 script built around `traffic_volume` (refuted in `Decision D02`) and its stale output `data/interim/aligned_hourly_features.parquet`.

## 3. Orchestration Changes Implemented (Step G)

1. **[`src/preprocessing/pipeline.py`](../../../../src/preprocessing/pipeline.py)**:
   - Replaced `NotImplementedError` stub with declarative `PIPELINE_STAGES` catalog (`11` stages), non-mutating `plan_preprocessing_pipeline()`, and `run_preprocessing_pipeline()`.
   - Defaults to `DEFAULT_OFFLINE_STAGES` (`phase1_cleaning`, `phase1_provenance`, `phase2_1_temporal_alignment`, `phase2_spatial_foundation`).
   - Enforces explicit `FileNotFoundError` prerequisite validation before execution, explicit `RuntimeError` guard on `phase1_1_extract_complete_traffic` unless `include_remote_traffic=True`, and zero import-time side effects.
2. **[`src/dataset/windowing.py`](../../../../src/dataset/windowing.py)**:
   - Replaced `create_sliding_windows` placeholder with clean delegation to `src.preprocessing.build_windows` (`validate_input_dataset`, `audit_natural_missingness`, `construct_windows_and_masks`), supporting isolated `output_dir` and `dry_run=True` schema/path validation without duplicating sliding-window code.
3. **Minimal Parameterization Without Behavior Change**:
   - [`src/preprocessing/temporal_alignment.py`](../../../../src/preprocessing/temporal_alignment.py#L39-L56): Added optional `aq_path`, `met_path`, and `output_path` keyword parameters (`None` defaults preserving zero-arg CLI behavior) plus `FileNotFoundError` guards.
   - [`src/preprocessing/traffic_spatial_mapping.py`](../../../../src/preprocessing/traffic_spatial_mapping.py#L62-L79): Added optional `station_metadata_path` and `traffic_speed_info_path` keyword parameters + `FileNotFoundError` guards.
   - [`src/preprocessing/build_windows.py`](../../../../src/preprocessing/build_windows.py#L167-L360): Added optional `input_path` and `output_dir` parameters (`None` defaults preserving module globals and CLI entry points) and `.is_relative_to(PROJECT_ROOT)` safe path reporting.

## 4. Direct Invocation Examples

```bash
# Dry-run planning check (reads filesystem only, creates zero directories/files)
.venv/bin/python -B -c "import json; from src.preprocessing.pipeline import plan_preprocessing_pipeline; print(json.dumps(plan_preprocessing_pipeline(), indent=2))"

# Run offline reproducible foundation into an isolated staging directory
.venv/bin/python -B -c "from src.preprocessing.pipeline import run_preprocessing_pipeline; run_preprocessing_pipeline(interim_dir='data/recovery/phase-4b-r-3/interim')"

# Validate Frozen Dataset v1.0 + tracked 682 raw manifest (15/15 checks)
.venv/bin/python -B src/dataset/validate_final_dataset.py
```
