# 03 — Architecture & Code Audit

---

## 1. Repository Architecture Diagram (Current `main` at `4125eac` vs Historical `d4a8d26`)

```
                       [ CURRENT REPOSITORY WORKFLOW (4125eac) ]

  data/raw/ (682 files on disk)
     ├── epd_air_quality_2019_2021_hourly.csv (420,864 x 10)
     ├── hourly_meteorology_16stations_2019_2021.csv (420,864 x 9, ERA5 + rainfall)
     ├── traffic-speed-info.csv (ONLY 6 harbour-crossing links w/ coords)
     └── traffic/samples/*.xml & atc_2019_2021/
            │
            ▼   (Phase 1-3 scripts: offline/broken on disk; data/interim/ mostly absent)
  src/preprocessing/
     ├── clean_{air_quality,meteorology,traffic}.py, extract_complete_traffic.py
     ├── temporal_alignment.py, traffic_hourly_aggregation.py, traffic_spatial_mapping.py
     ├── build_aligned_dataset.py [BROKEN: NameError 'sys']
     └── build_windows.py, validate_windows.py, pipeline.py [NotImplementedError]
            │
            ▼   (Phase 4B scripts: split.py:121 SyntaxError breaks import src.dataset)
  src/dataset/
     ├── normalization.py, missingness.py, split.py [SYNTAX ERROR], windowing.py [stub]
     └── build_experimental_datasets.py, build_final_package.py, validate_final_dataset.py
            │
            ▼   (Self-contained frozen payload: 46/46 SHA-256 OK)
  data/final/CTDI_AirPollution_TrainingDataset_v1.0/
     ├── train/ validation/ test/ masks/ metadata/
     └── Consumed by:
            ├──► api.py [BROKEN: missing pyarrow, NaN crash L290, 14 UI routes 404]
            │       └──► frontend/src/ (React 19; node_modules/.bin broken; pre-built dist/)
            └──► src/context/ [PARTIAL: wind/season/Z-score bugs, MockSLM; transformers absent]

  EMPTY / STUBBED RESEARCH LAYERS:
     ├── src/models/__init__.py          (4-line docstring ONLY; Delhi/Keras deleted in 3695ec0)
     └── src/evaluation/metrics.py       (NotImplementedError stub)
```

---

## 2. Entry Points & Module Ownership

| Component | Intended Entry Points | Current Status | Findings |
| :--- | :--- | :---: | :--- |
| **Backend Web API** | [api.py](file:///home/hrittik702/Desktop/ctdi-model-project/api.py) | `BROKEN` | Reads frozen NPZ + `window_metadata.parquet` on import (`_init_dataset()`); fails without `pyarrow` and crashes on `NaN` floats in `/api/samples/{idx}` |
| **Preprocessing Pipeline** | Individual scripts in [src/preprocessing/](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/); `pipeline.py` | `BROKEN` | No working orchestrator (`pipeline.py` raises `NotImplementedError`); `build_aligned_dataset.py` crashes with `NameError` |
| **Dataset & Mask Builder** | [build_experimental_datasets.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/build_experimental_datasets.py), [build_final_package.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/build_final_package.py) | `BROKEN` | Expects purged `data/interim/windows/` and `data/interim/experiments/`; `split.py:121` SyntaxError prevents importing `src.dataset` |
| **Package Validator** | [validate_final_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/validate_final_dataset.py) | `BROKEN` | Imports `src.dataset.normalization` (blocked by `split.py`), expects missing `data/interim/metadata/raw_data_sha256_manifest.json` & `683` raw files |
| **Context / SLM Module** | [src/context/__init__.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/__init__.py), [builder.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/builder.py) | `PARTIAL` | `builder.py` is alias wrapper around `context_builder`; `__init__.py` eagerly imports `pandas` (`context_builder`) and `torch` (`slm_encoder`) |
| **Model & Eval Layer** | `src/models/__init__.py`, `src/evaluation/metrics.py` | `NOT STARTED` | No training/eval scripts exist in repo (`scripts/`, `train_delhi.py` deleted in `3695ec0`) |
| **Frontend UI** | [frontend/src/main.jsx](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/main.jsx), [App.jsx](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/App.jsx) | `PARTIAL` | Pre-built `dist/` exists; dev/build shims in `node_modules/.bin/` broken |

---

## 3. Historical vs Active Implementation Separation (`d4a8d26` vs `HEAD`)

The project underwent an abrupt architectural reset in commit `3695ec0` (`2026-09-12`):
- **Pre-`3695ec0` (`d4a8d26`, `2026-09-11`)**: Contained working Delhi CPCB (`14` channels: `4` calendar + `5` weather + `5` pollutants) and Beijing Aotizhongxin (`default_config.yaml`) single-station temporal imputation models (`CTDITemporalTransformer`, Keras 3 `build_keras_temporal_model`, `MeanImputer`, `LinearInterpolationImputer`, `KNNPollutionImputer`, `SimpleMLPImputer`), comparison engine (`src/comparison/`), and `results/delhi/`.
- **Post-`3695ec0` to `HEAD` (`4125eac`)**: Deleted all ML code and results to pivot to Hong Kong (`16` stations x `13` channels, diffusion + SLM context). **Architectural isolation between Delhi and Hong Kong is therefore mostly clean on Python source paths, EXCEPT**:
  - Stale Delhi/Beijing/Keras identifiers linger inside [ModelComparisonLabView.jsx](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/views/ModelComparisonLabView.jsx#L67-L128) (`delhi_ctdi_original`, `delhi_ctdi_keras`, `"Prediction Difference (PyTorch - Keras)"`).
  - [api.py](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L341-L368) hardcodes a legacy single-station `MODEL_ARCHITECTURE_SPEC` checkpoint path (`checkpoints/ctdi/best_temporal_transformer.pt`), which conflicts with `Phase 4C`'s `[B, 16, 24, 13]` spatial diffusion design.
  - [alignment.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/alignment.py) and `data/interim/aligned_hourly_features.parquet` (`traffic_volume` schema) are obsolete pre-Phase-2 prototypes still sitting on disk.

---

## 4. Concrete Code Defects, Broken Imports & Design Issues

| File & Line(s) | Defect / Anti-Pattern | Severity | Evidence & Observed Consequence |
| :--- | :--- | :---: | :--- |
| [src/dataset/split.py:121-122](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/split.py#L121-L122) | Uncommitted `IndentationError`: `if t_gap_2 < 24.0:cd ` | `P0` | Fails `ast.parse`; prevents importing `src.dataset` (`build_final_package`, `validate_final_dataset`, `test_experimental_dataset`) |
| [src/preprocessing/build_aligned_dataset.py:8-28](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/build_aligned_dataset.py#L8-L28) | Missing `import sys` before `sys.path.insert(0, ...)` | `P0` | Crashes with `NameError: name 'sys' is not defined` (regression introduced in commit `4e6a72d` ponytail refactor) |
| [src/dataset/build_final_package.py:373](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/build_final_package.py#L373) | Unescaped LaTeX `\m` inside generated docstring | `P3` | Emits Python 3.14 `SyntaxWarning: "\m" is an invalid escape sequence` |
| [api.py:290](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L290) | `round(float(val), 2)` without NaN sanitization | `P0` | Emits `float('nan')` to Starlette `JSONResponse` (`allow_nan=False` verified in `.venv/.../starlette/responses.py:203`), crashing `/api/samples/{idx}` on `CB` window `0` and ~49.91% of train windows |
| [api.py:258-280](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L258-L280) | Purged buffer fallback ignores `lookup_wid` offset when computing timestamps | `P1` | When `target_wid` lands in a purged buffer and `lookup_wid` shifts by up to 49h, line 280 uses unadjusted `window_idx`, mislabeling sample dates |
| [api.py:95](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L95) & dataset/preproc modules | Mandatory `pd.read_parquet` / `to_parquet` | `P0` | Fails at startup/import time because `pyarrow` is omitted from `requirements.txt`, `environment.yml`, and `.venv` |
| [src/context/context_features.py:393](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L393) | `mean_wd = float(np.nanmean(wd))` arithmetic mean on circular compass bearings | `P0` | Tested directly: `[359°, 1°]` averages to `180.0°`, flipping northerly continental outflow to `"southerly"` `"maritime inflow"` |
| [src/context/context_features.py:332-348](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L332-L348) | `month = int(metadata.get("month", 0))` ignores `start_timestamp` fallback | `P1` | Tested directly: `{"start_timestamp": "2019-01-01 00:00:00"}` yields `month=0` -> `"autumn"` instead of `"winter"` |
| [src/context/context_features.py:267-272](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L267-L272) | `np.all(np.diff(miss_idx) == 1)` for block missingness | `P1` | Tested directly: 6h contiguous outage + 1 isolated missing hour mislabeled `"intermittent sporadic dropouts"` |
| [src/context/context_features.py:53-195](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py#L53-L195) | Hardcoded physical unit thresholds (°C, %, mm/h, km/h) | `P1` | Tested directly: Z-scored `0.0` temperature/RH/wind silently produces `"intensely cold"`, `"very dry"`, `"stagnant air mass"` |
| [src/preprocessing/traffic_spatial_mapping.py:108-187](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/traffic_spatial_mapping.py#L108-L187) | Computes `idw_weight_local` (`LOCAL_RADIUS_KM = 10.0`), then ignores it and uses global 6-link IDW | `P1` | Dead logic + assigns Harbour Tunnel speeds to rural Tap Mun (`24.74 km` away) |
| [src/context/__init__.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/__init__.py) & [src/dataset/__init__.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/__init__.py) | Eager top-level cross-framework imports | `P2` | Importing `src.context.context_features` via package pulls `pandas` & `torch`; importing `src.dataset.normalization` fails on `split.py:121` |
| [configs/config.yaml](file:///home/hrittik702/Desktop/ctdi-model-project/configs/config.yaml) vs [configs/experiment_masking.yaml](file:///home/hrittik702/Desktop/ctdi-model-project/configs/experiment_masking.yaml) | Unreconciled configs (`data/processed` + 6h/naive ratio split vs `v1.1.0` purged split) | `P2` | Risk of downstream code reading wrong split config or paths |

---

## 5. Maintainability & Technical Debt Observations

1. **Duplicate Research & Code Artifacts**: Linux case-sensitive directories `research/checkpoints/` & `research/Checkpoints/`, and `research/reports/` & `research/Reports/` split project memory and duplicate 3 markdown checkpoints byte-for-byte.
2. **Tightly Coupled Monoliths**: [ModelComparisonLabView.jsx](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/src/views/ModelComparisonLabView.jsx) is `2,442` lines long and mixes chart state, A/B diffing, peak detection, and legacy Delhi keys.
3. **Unintended Side Effects on Module Import**: `api.py` calls `_init_dataset()` at module import time (`line 117`), eagerly loading `window_metadata.parquet` and all 3 `.npz` splits into RAM before app startup/FastAPI lifespan hooks.
