# Development Environment Setup & Reproducibility Guide

**Scope**: Active Hong Kong CTDI Air Pollution Missing-Data Imputation Research Workspace<br>
**Authoritative Spec**: [pyproject.toml](../pyproject.toml) · [uv.lock](../uv.lock) · [.python-version](../.python-version) · [frontend/package-lock.json](../frontend/package-lock.json)

---

## 1. Supported Environment & Prerequisites

- **Operating System**: Linux `x86_64` (verified on Pop!_OS / Ubuntu 26.04 LTS); standard macOS/Linux supported via `uv` and `npm`.
- **Selected Python Version**: **Python `3.12`** (isolated standalone CPython `3.12.16` managed by `uv`, independent of OS `/usr/bin/python3` upgrades).
- **Python Environment Manager**: **`uv`** (v0.13.x+, user-local installation without modifying system Python or requiring `sudo`).
- **PyTorch Hardware Configuration**: **CPU-only index** (`https://download.pytorch.org/whl/cpu`) configured in `pyproject.toml` (`[tool.uv.sources]`), reducing `.venv` footprint from ~5.8 GB to ~1.6 GB.
- **Frontend Runtime**: Node.js `v20+` / `v26.13.0` and npm `v11.20.0+`.

---

## 2. Python Environment Setup (`uv`)

### 2.1 Install `uv` (User Space, No `sudo`)
If `uv` is not yet installed on your machine:
```bash
# Option A (recommended via pipx, if available):
pipx install uv

# Option B (official standalone installer):
curl -LsSf https://astral.sh/uv/install.sh | sh
```
Ensure `$HOME/.local/bin` is on your `PATH`.

### 2.2 Install Standalone Python 3.12 & Create `.venv`
From the repository root:
```bash
# Install isolated CPython 3.12 (decoupled from OS Python)
uv python install 3.12

# Reproduce exact locked environment (core + dev testing deps):
uv sync --frozen

# Or include optional research notebooks (seaborn, jupyterlab) and SLM context encoder (transformers):
uv sync --all-extras --frozen
```

### 2.3 Dependency Group Breakdown
- **Core (`uv sync --frozen`)**: `torch` (CPU), `numpy`, `pandas`, `pyarrow`, `scipy`, `scikit-learn`, `matplotlib`, `pyyaml`, `tqdm`, `fastapi`, `uvicorn`, `pydantic`, `python-multipart`.
- **Development / Testing (`dev` group, included in `uv sync`)**: `pytest`, `httpx`.
- **Optional Research / Notebooks (`--extra research`)**: `seaborn`, `ipykernel`, `nbformat`, `jupyterlab`.
- **Optional Context SLM (`--extra slm`)**: `transformers` (with HuggingFace tokenizer/hub deps; weights are not downloaded automatically).
- **Legacy / Superseded Manifests**:
  - `requirements.txt` mirrors Core + Testing declarations for `pip` fallback workflows (`pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt`), though `pyproject.toml` + `uv.lock` is the authoritative locked spec.
  - `environment.yml` (untracked `python=3.10` Conda spec) is **superseded** and should not be used alongside `uv`.
  - Historical Delhi/Beijing `keras` / `tensorflow` dependencies are **excluded** from the Hong Kong environment.

### 2.4 Activation & Execution Commands
```bash
# Activate manually:
source .venv/bin/activate

# Or run commands directly without modifying global shell state:
uv run python --version
.venv/bin/python -B -c "import torch, pandas, pyarrow, fastapi; print('OK')"
```

---

## 3. Frontend Setup (`React + Vite`)

From `frontend/`:
```bash
cd frontend
npm ci
```
> Use `npm ci` (not `npm install`) to preserve exact versions in `package-lock.json` and maintain proper POSIX symlinks inside `frontend/node_modules/.bin/`.

---

## 4. Development, Build & Test Commands

```bash
# 1. Verify Python environment & isolation
.venv/bin/python -c "import sys; print(sys.executable, sys.version)"
uv pip check

# 2. Run API & dataset consumption tests (no source mutations / no cache pollution)
.venv/bin/python -B -m pytest -p no:cacheprovider -v tests/test_api_endpoints.py tests/test_teammate_consumption.py

# 3. Start FastAPI backend locally (reconciled in Phase 4B-R.6; models gated HTTP 501 until Phase 4C-0)
.venv/bin/uvicorn api:app --host 127.0.0.1 --port 8000 --reload

# 4. Frontend dev server or isolated verification build
cd frontend
./node_modules/.bin/vite --version
./node_modules/.bin/vite build --outDir /tmp/ctdi-vite-verify --emptyOutDir
./node_modules/.bin/vite dev
```

---

## 5. Updating Dependencies Safely in the Future

1. Edit [pyproject.toml](../pyproject.toml) (place packages in Core `dependencies`, `dev`, `research`, or `slm` as appropriate).
2. Regenerate the lockfile and sync:
   ```bash
   uv lock
   uv sync --all-extras --frozen
   uv pip check
   ```
3. If core or testing dependencies changed, synchronize [requirements.txt](../requirements.txt) accordingly.
4. Keep `torch` pinned to the `[tool.uv.sources]` CPU index on CPU-only development machines; on CUDA workstations, configure CUDA wheels in a machine-local override rather than committing CUDA binaries into `uv.lock`.

---

## 6. Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `.venv/bin/python` points to wrong OS Python or raises `ModuleNotFoundError` after OS upgrade | Venv created against `/usr/bin/python3` instead of standalone Python | Run `rm -rf .venv && uv python install 3.12 && uv sync --all-extras --frozen` |
| `ERR_MODULE_NOT_FOUND: .../node_modules/dist/node/cli.js` | Symlinks in `frontend/node_modules/.bin/` were flattened during a file copy | Run `cd frontend && npm ci` |
| `ImportError: Unable to find a usable engine; tried using: 'pyarrow'` | `pyarrow` missing in legacy `pip` installs | Install via `uv sync --frozen` or `pip install 'pyarrow>=15.0.0'` |
| `FileNotFoundError` on `data/interim/` in legacy interim-audit tests on a brand-new `git clone` | `data/interim/` is git-ignored while `data/final/` & `data/raw/` are Git-tracked | Run standalone Dataset v1.0 & contract suites (`test_teammate_consumption.py`, `test_phase4b_r4b_dataset_contract.py`, `test_phase4b_r5_context_recovery.py`, `test_phase4b_r6_architecture_and_app.py`); see [06-testing-and-reproducibility.md](recovery/phase-4b-r/4b-r-7/06-testing-and-reproducibility.md) |
