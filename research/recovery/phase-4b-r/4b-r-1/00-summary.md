# 00 — Phase 4B-R.1 Recovery Summary

**Phase Status**: **`COMPLETE`**<br>
**Phase Boundary Compliance**: Strict (environment & dependencies recovered only; zero application/model/data bug fixes performed)

---

## 1. Initial Environment Condition (Verified Pre-Recovery)

- **Host OS & Compute**: Pop!_OS `26.04 LTS` (`Linux 7.2.15`, `x86_64`), Intel Core i5-13500H (`12` cores / `16` threads), `15 GiB` RAM (`5.2 GiB` available), `81 GiB` free disk on `/dev/nvme0n1p5`, **no GPU** (`nvidia-smi: command not found`).
- **System Python**: `/usr/bin/python3` (`3.14.4`).
- **Historical `.venv` (`5.8 GiB`)**: Broken symlink `.venv/bin/python3 -> /usr/bin/python3` (`3.14.4`), while `pyvenv.cfg` specified `3.12.3` and packages lived orphaned under `.venv/lib/python3.12/site-packages/`. Importing NumPy failed (`ModuleNotFoundError`).
- **Manifest Gaps**: `requirements.txt` & historical `.venv` omitted **`pyarrow`**, **`pytest`**, **`httpx`**, **`transformers`**, and **`seaborn`/`jupyter`**, while pulling ~4+ GB of unused NVIDIA/CUDA wheels (`torch==2.15.0` CUDA build).
- **Frontend Tooling**: Node `v26.13.0`, npm `11.20.0`, `frontend/dist/` intact (`3` files from `Sep 26`), but all executables inside `frontend/node_modules/.bin/` were flattened regular files rather than symlinks, crashing `vite` (`ERR_MODULE_NOT_FOUND`).

---

## 2. Root Causes

1. **OS Python Upgrade Coupling**: The historical `.venv` depended dynamically on `/usr/bin/python3`. When Pop!_OS upgraded system Python from `3.12.3` to `3.14.4`, `.venv` lost access to its `python3.12` standard runtime and site-packages.
2. **Incomplete Package Declarations**: `requirements.txt` lacked required Parquet (`pyarrow`), HTTP test client (`httpx`), test runner (`pytest`), and Phase 4A SLM encoder (`transformers`) dependencies.
3. **Unconstrained PyTorch Index**: Installing `torch` from PyPI without `--index-url .../whl/cpu` downloaded CUDA/cuDNN/NCCL/Triton wheels onto a CPU-only machine (`5.8 GiB`).
4. **Flattened Frontend `.bin` Links**: A previous workspace copy/restore converted `frontend/node_modules/.bin/*` symlinks into plain file copies, breaking relative module resolution inside `vite`.

---

## 3. Recovery Decisions

1. **Environment Manager (`uv 0.13.10`)**: Installed in user space via `pipx install uv` (`zero sudo`, `zero system Python mutation`).
2. **Standalone Interpreter (`CPython 3.12.16`)**: Installed via `uv python install 3.12` and pinned via [.python-version](file:///home/hrittik702/Desktop/ctdi-model-project/.python-version), isolating `.venv` from future OS Python upgrades.
3. **Locked Multi-Group Manifests**: Created [pyproject.toml](file:///home/hrittik702/Desktop/ctdi-model-project/pyproject.toml) + [uv.lock](file:///home/hrittik702/Desktop/ctdi-model-project/uv.lock) (`143` packages, `pytorch-cpu` explicit index, zero `nvidia-*` wheels, `[dependency-groups] dev`, optional `research` & `slm` groups) and updated [requirements.txt](file:///home/hrittik702/Desktop/ctdi-model-project/requirements.txt).
4. **Safe `.venv` Replacement**: Moved broken `.venv` to `.venv.broken-backup`, built and verified the new `.venv` (`1.6 GiB`, saving `4.2 GiB`), and removed `.venv.broken-backup` only after all smoke tests and project checks completed.
5. **Frontend Lockfile Restore**: Ran `cd frontend && npm ci` from existing [frontend/package-lock.json](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/package-lock.json) without upgrading packages or modifying `frontend/dist/`.

---

## 4. Final Environment Condition & Completion Verdict

- `.venv/bin/python` -> `CPython 3.12.16` standalone (`sys.prefix == .venv`, `include-system-site-packages = false`).
- `uv pip check`: **143 packages checked, 0 conflicts**.
- **All Step F smoke tests passed**: NumPy, Pandas+PyArrow Parquet roundtrip, PyTorch CPU forward/backward (`2.15.0+cpu`), FastAPI+HTTPX TestClient, Transformers local `PretrainedConfig` (`5.24.1`, zero weights downloaded), isolated Pytest (`1 passed`).
- **Frontend build verified**: `./node_modules/.bin/vite` (`5.4.21`) + `esbuild` (`0.21.5`) built `4,422` modules cleanly to `/tmp` in `3.36s`; `frontend/dist/` hashes identical.
- **Step G project checks confirm remaining errors are strictly pre-existing code/data defects** (`split.py:121`, `build_aligned_dataset.py:27`, missing `data/interim/windows/24h_windows.parquet`), not environment failures (`16/17` collectable pytest tests pass, including `6/6` API tests and `6/6` teammate dataset consumption tests).

All Phase 4B-R.1 completion criteria (Section 16) are satisfied: **`COMPLETE`**.
