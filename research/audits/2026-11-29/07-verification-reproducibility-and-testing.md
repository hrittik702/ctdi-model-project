# 07 — Verification, Reproducibility & Testing Audit

This report records every non-destructive verification check executed on `2026-11-29`, separating **current observed results** from **historical claims**.

---

## 1. Non-Destructive Checks Executed During This Audit (`2026-11-29`)

| Check ID | Command / Scope | Observed Result | Verdict |
| :--- | :--- | :--- | :---: |
| **V-01** | `sha256sum -c checksums/SHA256SUMS` inside `data/final/CTDI_AirPollution_TrainingDataset_v1.0/` | Exit `0`; all **46/46** hashed files verified `OK` | `VERIFIED` |
| **V-02** | `sha256sum` on core `data/raw/` files (`epd_air_quality...csv`, `hourly_meteorology...csv`, `air_quality_stations.csv`, `speedmap.xsd`) | Exact SHA-256 match against `source_manifest.json` & `Raw Data Integrity Manifest.md` | `VERIFIED` |
| **V-03** | Python `numpy` inspection of `X_{train,val,test}.npz`, `M_natural_{train,val,test}.npz`, and 12 `masks/*/*.npz` | Shapes `(294160,24,13)`, `(62608,24,13)`, `(62224,24,13)` exact; `NaN <=> M==0` exact `True`; `0` overlap between `M_target` and `M_natural==0`; `0` non-pollutant masks; `spatial_distance_matrix.npy` `(16,16)` symmetric, `diag_max=0.0` | `VERIFIED` |
| **V-04** | Python AST parse across all `40` `.py` files (`api.py`, `src/`, `tests/`) without `.pyc` writes | **`39/40` valid**; **`1` FAIL**: [src/dataset/split.py:121-122](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/split.py#L121-L122) (`IndentationError`); `1` `SyntaxWarning` in `build_final_package.py:373` | `BROKEN` |
| **V-05** | `.venv/bin/python3 -B -c "import numpy"` | Fails with `ModuleNotFoundError: No module named 'numpy'` (runs system Python `3.14.4` while packages live in orphaned `.venv/lib/python3.12/`) | `BROKEN` |
| **V-06** | `/usr/bin/python3 -B -m pytest -p no:cacheprovider -v tests/` | **`0/29` run — 4 collection errors (`0.13s`)**: `ModuleNotFoundError: No module named 'fastapi'` (`test_api_endpoints.py`), `'pandas'` (`test_context.py`, `test_experimental_dataset.py`, `test_teammate_consumption.py`) | `BROKEN` |
| **V-07** | Direct `importlib` execution of [src/context/context_features.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py) | Triggers circular wind `180.0°` error on `[359°, 1°]`, `month=0 -> 'autumn'` on `"2019-01-01 00:00:00"`, mixed block mislabeling, and Z-score `0.0 -> 'intensely cold'` | `BROKEN` |
| **V-08** | Simulation of [api.py:290](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L290) serialization on `X_train.npz` window `0` of `CB` (`station_id=71`) with `json.dumps(..., allow_nan=False)` matching `starlette/responses.py:203` | Raises `ValueError: Out of range float values are not JSON compliant: nan` (`7` NaNs in window `0`) | `BROKEN` |
| **V-09** | `cd frontend && ./node_modules/.bin/vite build --help` vs `node node_modules/vite/bin/vite.js --version` | `.bin/vite` fails (`ERR_MODULE_NOT_FOUND: .../node_modules/dist/node/cli.js`); direct `node node_modules/vite/bin/vite.js` prints `vite/5.4.21 linux-x64 node-v26.13.0` | `BROKEN` |
| **V-10** | Metadata inspection of 15 `.ipynb` notebooks + CSV/Parquet inspection | Pre-executed outputs exist in `12` notebooks; `overview.ipynb` contains double-denormalization bug; `data/interim/aligned_hourly_features.parquet` contains obsolete `traffic_volume` schema | `PARTIAL` |

---

## 2. Historical Test & Suite Reconciliation

Historical docs (`research_status.md`, `Codebase Refactoring Report.md`, `Frontend & Backend Engineering Audit.md`) report `17/17`, `23/23`, and `29/29 passed`. Even **if `.venv` were restored to Python 3.12**, static inspection proves those tests **would still fail today** without fixing code, missing packages, and missing data:

| Test File (`29` total functions) | Missing Dependency in `.venv` | Static / Data Dependency Failures Present on Disk |
| :--- | :--- | :--- |
| [tests/test_api_endpoints.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_api_endpoints.py) (`6` tests) | `pyarrow` (required by `api.py:95`), `httpx` (required by `TestClient`) | Doesn't test default `sample_idx=0` on `CB`/NaN windows, masking `api.py:290` crash |
| [tests/test_context.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_context.py) (`5` tests) | `pytest`, `pyarrow` (`pd.read_parquet`) | `test_context_builder_with_real_window` fails (`FileNotFoundError`: `data/interim/windows/*.parquet` missing) |
| [tests/test_experimental_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_experimental_dataset.py) (`12` tests) | `pytest`, `pyarrow` | Imports `src.dataset.split` (`SyntaxError` line `121`); 10+ tests depend on missing `data/interim/windows/` and `data/interim/experiments/`; `test_qc12_raw_data_immutability` fails (`682` actual vs `683` expected) |
| [tests/test_teammate_consumption.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_teammate_consumption.py) (`6` tests) | `pytest`, `pyarrow` (`window_metadata.parquet` L140) | `test_teammate_05` requires `pyarrow`; otherwise designed cleanly around `data/final/` |

---

## 3. Workflow-by-Workflow Reproducibility Verdict

1. **Running Automated Test Suite (`pytest tests/`)**: **`NOT REPRODUCIBLE`** (`0/29` execute due to broken `.venv`, missing `pandas`/`torch`/`fastapi`/`pyarrow`/`httpx`/`pytest`, `split.py:121` SyntaxError, purged `data/interim/`, and `682` raw files).
2. **Running Backend API + Frontend UI**: **`NOT REPRODUCIBLE`** cleanly (`api.py` lacks Python env + `pyarrow` + crashes on NaNs; `npm run dev/build` fails on flattened `.bin/` shims; 14 comparison/imputation endpoints 404). Only pre-built static files in `frontend/dist/` can be served passively.
3. **Regenerating `CTDI_AirPollution_TrainingDataset_v1.0` From `data/raw/`**: **`NOT REPRODUCIBLE` on local disk** (`data/interim/traffic/monthly/` ~725 MB purged, `extract_complete_traffic.py` needs external DATA.GOV.HK network download, `build_aligned_dataset.py` throws `NameError: sys`, `split.py` throws `IndentationError`, and `validate_final_dataset.py` fails on missing `raw_data_sha256_manifest.json` & `682` vs `683` raw files).
4. **Reproducing Historical Delhi/Keras Experiments**: **`NOT APPLICABLE / OBSOLETE on `main`** (all code/results deleted in `3695ec0`, recoverable only via `git checkout d4a8d26`).
5. **Running Phase 4C Model Training**: **`NOT STARTED / BLOCKED`** (zero model code, zero training code, zero eval code, broken Python environment, no GPU).
