# 02 — Environment & Project Verification Results

All Python checks below were executed using `.venv/bin/python -B` (`Python 3.12.16`) and `.venv/bin/pytest -p no:cacheprovider` without mutating source files or leaving `.pyc`/cache artifacts.

---

## 1. Environment & Dependency Smoke Tests (Step F — All Passed)

| Check | Command / Scope | Observed Result | Verdict |
| :--- | :--- | :--- | :---: |
| **Interpreter Isolation** | `readlink -f .venv/bin/python`, `sys.prefix`, `pyvenv.cfg` | Points to `$HOME/.local/share/uv/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12`; `include-system-site-packages = false` | **PASS** |
| **Dependency Consistency** | `uv pip check` | `Checked 143 packages`, `All installed packages are compatible` | **PASS** |
| **Package Imports** | `.venv/bin/python -B` import of `17` modules | `numpy 2.5.5`, `pandas 3.1.1`, `pyarrow 26.0.1`, `scipy 1.18.1`, `sklearn 1.9.1`, `torch 2.15.0+cpu`, `fastapi 0.165.0`, `uvicorn 0.55.0`, `pydantic 2.14.4`, `pytest 9.2.0`, `httpx 0.29.0`, `transformers 5.24.1`, `matplotlib 3.11.2`, `seaborn 0.13.2`, `yaml 6.0.4`, `tqdm 4.70.1`, `nbclient 0.11.0` | **PASS** |
| **NumPy Smoke Test** | Create/reshape/mean `float32` array | `shape == (3, 4)`, `mean == 5.5` | **PASS** |
| **Pandas + PyArrow Smoke Test** | Temp DataFrame Parquet write/read roundtrip | Exact `df.equals(df2)` in temporary dir | **PASS** |
| **PyTorch CPU Smoke Test** | `nn.Linear(6, 2)` forward + backward | Gradients populated; `cuda_available=False, device=cpu` | **PASS** |
| **FastAPI + HTTPX TestClient** | Temporary `/ping` endpoint | HTTP `200` `{"status": "ok"}` | **PASS** |
| **Transformers Smoke Test** | Instantiate local `PretrainedConfig(hidden_size=64)` | Valid local config without downloading weights | **PASS** |
| **Isolated Pytest Smoke Test** | `.venv/bin/pytest` on `/tmp` test file | `1 passed in 3.87s` | **PASS** |

---

## 2. Frontend Tooling & Isolated Build Verification (Step E & G)

- **Links Restored**: `frontend/node_modules/.bin/vite -> ../vite/bin/vite.js`, `esbuild -> ../esbuild/bin/esbuild`, `rollup -> ../rollup/dist/bin/rollup`.
- **CLI Versions**: `./node_modules/.bin/vite --version` -> `vite/5.4.21 linux-x64 node-v26.13.0`; `./node_modules/.bin/esbuild --version` -> `0.21.5`.
- **Isolated Production Build**:
  - Executed `./node_modules/.bin/vite build --outDir /tmp/ctdi-vite-build-test --emptyOutDir` (temporary dir cleaned afterward).
  - Result: **`✓ 4422 modules transformed. ✓ built in 3.36s`**, emitting `index.html` (`0.86 kB`), `index-DXVUv6fZ.css` (`507.19 kB`), and `index-EPeJoh-M.js` (`1,112.14 kB`).
  - Note: Existing non-fatal Rollup >500 kB chunk warning and 8 CSS minifier warnings on HeroUI `:is()`/`not(:is())` selectors surfaced cleanly without failing the build. Historical [frontend/dist/](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/dist/index.html) hashes remained unchanged.

---

## 3. Existing Project Verification & Failure Attribution (Step G)

Executing checks against the unmodified application/research source cleanly separated **recovered environment capabilities** from **pre-existing source-code & dataset-artifact defects** reserved for subsequent phases:

### 3.1 Python AST Syntax & Module Imports
- **AST Syntax Check (`40` files)**: `39/40` syntactically valid; **`src/dataset/split.py:122`** fails with **`IndentationError: unexpected indent`** (uncommitted typo `:cd ` at line 121). `src/dataset/build_final_package.py:373` emits non-fatal `SyntaxWarning: invalid escape sequence '\m'`.
- **Module Imports**:
  - **Passed (`OK`)**: `api`, `src`, `src.context`, `src.evaluation`, `src.evaluation.metrics`, `src.models`, `src.preprocessing`, `src.preprocessing.{clean_air_quality, clean_meteorology, clean_traffic, temporal_alignment, traffic_spatial_mapping, build_windows}`.
  - **Failed (Source Defects, NOT Environment)**:
    - `src.dataset` -> `IndentationError` at [src/dataset/split.py:121-122](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/split.py#L121-L122).
    - `src.preprocessing.build_aligned_dataset` -> `NameError: name 'sys' is not defined` at [src/preprocessing/build_aligned_dataset.py:27](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/build_aligned_dataset.py#L27).

### 3.2 Existing Test Suite Results (`.venv/bin/python -B -m pytest -p no:cacheprovider`)

| Test Suite | Tests | Result Under New `.venv` | Root Cause Attribution |
| :--- | :---: | :--- | :--- |
| Full `tests/` run | `29` | Collected `17` items, **`1` collection ERROR** (`2.64s`) | **Source-code defect**: `test_experimental_dataset.py:25` imports `src.dataset` -> `split.py:121-122` `IndentationError`. *(Previously `4` collection errors from missing `fastapi` & `pandas` — all environment errors eliminated).* |
| [tests/test_api_endpoints.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_api_endpoints.py) | `6` | **`6 / 6 PASSED`** | Environment & FastAPI `TestClient` + `pyarrow` Parquet loading verified working. *(Remaining runtime `NaN` serialization bug on `CB` window `0` is tracked for Phase 4B-R.2, untouched here).* |
| [tests/test_teammate_consumption.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_teammate_consumption.py) | `6` | **`6 / 6 PASSED`** | End-to-end frozen NPZ, normalization, schema, benchmark mask firewall, and Parquet metadata verified working! |
| [tests/test_context.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_context.py) | `5` | **`4 / 5 PASSED`**, `1 FAILED` | `test_descriptors`, `test_missingness_description`, `test_information_leakage_audit`, `test_mock_slm_encoder_forward` PASSED. **`test_context_builder_with_real_window` FAILED** (`FileNotFoundError: data/interim/windows/24h_windows.parquet` — **missing purged interim dataset artifact**, not an environment failure). |
| [tests/test_experimental_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_experimental_dataset.py) | `12` | Collection error | Blocked by `src/dataset/split.py:121-122` syntax error, purged `data/interim/`, and `682` vs `683` raw file count check (**source/data defects**, not environment). |
