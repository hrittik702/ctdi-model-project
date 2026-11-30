# 01 — Environment Implementation & Dependency Reconciliation

---

## 1. Selected Python Interpreter & Environment Manager

### Architecture Selected
- **Environment Manager**: `uv` `0.13.10` (`~/.local/bin/uv`, installed in user space via `pipx install uv` without root privileges or modifying `/usr/bin/python3`).
- **Python Interpreter**: Standalone **`CPython 3.12.16`** (`cpython-3.12.16-linux-x86_64-gnu`), installed by `uv python install 3.12` under `$HOME/.local/share/uv/python/` and pinned in [.python-version](file:///home/hrittik702/Desktop/ctdi-model-project/.python-version).
- **Virtual Environment**: `.venv` (`include-system-site-packages = false`, `.venv/bin/python -> ~/.local/share/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3.12`).

### Strategy Rationale & Rejected Alternatives
1. **Why `uv` + standalone Python 3.12**:
   - **OS-Upgrade Immunity**: `.venv/bin/python` resolves directly to `uv`'s standalone `cpython-3.12.16` binary, never `/usr/bin/python3` (`3.14.4`). Future Ubuntu/Pop!_OS Python upgrades will not invalidate `.venv`.
   - **Full Package Compatibility**: Python `3.12` has native prebuilt binary wheels across `torch==2.15.0+cpu`, `pyarrow==26.0.1`, `pandas==3.1.1`, `numpy==2.5.5`, `scipy==1.18.1`, `scikit-learn==1.9.1`, `fastapi==0.165.0`, and `transformers==5.24.1`.
   - **Explicit CPU PyTorch Index**: Configured via `[[tool.uv.index]]` (`pytorch-cpu`, `explicit = true`) in [pyproject.toml](file:///home/hrittik702/Desktop/ctdi-model-project/pyproject.toml), eliminating ~4.2 GB of unused NVIDIA CUDA wheels.
   - **Deterministic Locking**: [uv.lock](file:///home/hrittik702/Desktop/ctdi-model-project/uv.lock) pins cryptographic hashes across all `143` installed packages (`149` cross-platform lock entries).
2. **Rejected Alternatives**:
   - **System Python 3.14 + `venv`**: Ties `.venv` back to `/usr/bin/python3` (the exact root cause of the breakage) and risks missing/unstable wheels across `3.14`.
   - **Repairing `.venv` symlinks**: Unsafe and incomplete — `.venv.broken-backup` contained `5.8 GB` of CUDA wheels, omitted `pyarrow`/`pytest`/`httpx`/`transformers`, and targeted `3.12.3` host binaries no longer installed.
   - **Conda (`environment.yml`)**: Neither `conda` nor `mamba` exists on the machine, installing Miniconda adds heavy shell-hook overhead, and the untracked `environment.yml` (`python=3.10`) omits `pyarrow`/`pytest`/`httpx` while targeting a superseded Python series. Preserved untouched on disk as a deprecated untracked file rather than running two competing managers.

---

## 2. Dependency Reconciliation Across Active Codebase

Direct AST scanning of `api.py`, `src/`, `tests/`, and `notebooks/` produced the following reconciled dependency structure in [pyproject.toml](file:///home/hrittik702/Desktop/ctdi-model-project/pyproject.toml):

| Group | Package | Installed Version | Justification / Source Evidence | Status |
| :--- | :--- | :---: | :--- | :--- |
| **Core** | `torch` | `2.15.0+cpu` | `src/context/slm_encoder.py`, `tests/test_context.py`, Phase 4C ML (`pytorch-cpu` index) | Retained / CPU-pinned |
| **Core** | `numpy` | `2.5.5` | `api.py`, `src/*`, `tests/*` | Retained |
| **Core** | `pandas` | `3.1.1` | `api.py`, `src/*`, `tests/*` | Retained |
| **Core** | `pyarrow` | `26.0.1` | Imported in `src/preprocessing/{build_windows,traffic_hourly_aggregation,validate_windows}.py`; Parquet engine in `api.py`, `src/dataset/*`, `tests/*` | **Added (Missing)** |
| **Core** | `scipy` | `1.18.1` | `requirements.txt`; scientific/statistical baselines | Retained |
| **Core** | `scikit-learn` | `1.9.1` | `requirements.txt`; KNN/scaling baselines | Retained |
| **Core** | `matplotlib` | `3.11.2` | `requirements.txt`; visualization & notebooks | Retained |
| **Core** | `pyyaml` / `tqdm` | `6.0.4` / `4.70.1` | `configs/*.yaml` parsing & CLI progress bars | Retained |
| **Core** | `fastapi` / `uvicorn` | `0.165.0` / `0.55.0` | `api.py` REST backend & ASGI server | Retained |
| **Core** | `pydantic` / `python-multipart` | `2.14.4` / `0.0.34` | `api.py` schemas (`BaseModel`) & file upload forms | Explicit / Retained |
| **Dev (`dev`)** | `pytest` / `httpx` | `9.2.0` / `0.29.0` | `tests/*.py` test runner & `fastapi.testclient.TestClient` | **Added (Missing)** |
| **Research** | `seaborn` | `0.13.2` | `notebooks/*.ipynb`, `overview.ipynb` (`import seaborn as sns`) | **Added (Extra)** |
| **Research** | `jupyterlab`, `ipykernel`, `nbformat` | `4.6.6`, `7.4.0`, `5.11.1` | Notebook execution (`nbclient==0.11.0` installed transitively) | **Added (Extra)** |
| **SLM (`slm`)** | `transformers` | `5.24.1` | `src/context/slm_encoder.py:259` (`AutoTokenizer`, `AutoModel`) | **Added (Extra)** |
| **Excluded** | `keras` / `tensorflow` | — | Used solely by historical Delhi prototype deleted in commit `3695ec0`; 0 imports in active Hong Kong code | **Excluded (Obsolete)** |
| **Excluded** | `nvidia-*` / `triton` / CUDA | — | CPU-only development host; previously bloated `.venv` to `5.8 GB` | **Excluded (CPU-only)** |

### Manifest Conflict Resolution
- **Authoritative Manifest**: [pyproject.toml](file:///home/hrittik702/Desktop/ctdi-model-project/pyproject.toml) + [uv.lock](file:///home/hrittik702/Desktop/ctdi-model-project/uv.lock) + [.python-version](file:///home/hrittik702/Desktop/ctdi-model-project/.python-version).
- **Synchronized Fallback**: Updated [requirements.txt](file:///home/hrittik702/Desktop/ctdi-model-project/requirements.txt) preserving all 11 prior entries while adding `pyarrow>=15.0.0`, `pydantic>=2.0.0`, `pytest>=8.0.0`, and `httpx>=0.27.0` for `pip` users.
- **Untouched Deprecated File**: `environment.yml` (`python=3.10`) retained unmodified on disk so existing untracked workspace artifacts are preserved, but marked superseded in [research/ENVIRONMENT_SETUP.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/ENVIRONMENT_SETUP.md).

---

## 3. Exact Recovery Execution Steps Applied

1. Installed `uv 0.13.10` in user space: `pipx install uv`.
2. Installed isolated Python: `~/.local/bin/uv python install 3.12` (`cpython-3.12.16`).
3. Created `.python-version` and `pyproject.toml`, then generated lockfile: `uv lock` (`149` resolved cross-platform entries in `5.85s`).
4. Preserved old broken venv: `mv .venv .venv.broken-backup`.
5. Installed locked replacement `.venv`: `uv sync --all-extras --frozen` (`143` packages, `1.6 GiB` total).
6. Restored frontend dependencies cleanly without upgrading packages:
   ```bash
   cd frontend && npm ci
   ```
   - Replaced flattened copies under `frontend/node_modules/.bin/` with valid POSIX symlinks (`vite -> ../vite/bin/vite.js`, `esbuild -> ../esbuild/bin/esbuild`, `rollup -> ../rollup/dist/bin/rollup`).
   - Added `166` packages matching [frontend/package-lock.json](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/package-lock.json) while keeping `frontend/dist/` untouched.
7. Verified `uv pip check`, Step F smoke tests, and Step G project checks on `.venv`, then removed `.venv.broken-backup` (`5.8 GiB` reclaimed).
8. Updated [README.md](file:///home/hrittik702/Desktop/ctdi-model-project/README.md#L108-L125) and authored [research/ENVIRONMENT_SETUP.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/ENVIRONMENT_SETUP.md).
