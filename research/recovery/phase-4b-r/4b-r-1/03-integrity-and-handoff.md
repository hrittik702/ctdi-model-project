# 03 — Project Integrity & Phase 4B-R.2 Handoff

---

## 1. Before vs. After Repository Integrity Verification

| Integrity Dimension | Pre-Recovery State | Post-Recovery State (`2026-11-29`) | Verified Status |
| :--- | :--- | :--- | :---: |
| **Git Branch & HEAD Commit** | `main` (`4125eaca2151117cd400a005a88f2d6917b12f38`) | `main` (`4125eaca2151117cd400a005a88f2d6917b12f38`) | **Unchanged** |
| **Pre-Existing Uncommitted Changes** | `M src/dataset/split.py`, ` D scratch/curate_ctdi_specs.py`, ` D scratch/curate_dataset_readme.py`, `?? environment.yml`, `?? .venv/`, `?? research/audits/` | Identical (`split.py` and `scratch/*` preserved verbatim; `?? environment.yml`, `?? research/audits/` untouched; new `.venv` contains auto `.venv/.gitignore`) | **Preserved** |
| **Frozen Dataset v1.0 Checksums** | `46/46 OK` | Re-verified **`46/46 OK`** (`sha256sum -c checksums/SHA256SUMS`) | **100% Intact** |
| **Frontend `dist/` Pre-built Assets** | `index.html` (`c80c47...`), CSS (`4938c1...`), JS (`351bf3...`) | Identical SHA-256 digests (`0` bytes changed) | **100% Intact** |
| **System Python (`/usr/bin/python3`)** | Python `3.14.4` (`pip`, `pipx`) | Python `3.14.4` completely untouched (`0` global installs, `0` `sudo`) | **Unchanged** |
| **Pretrained Weights / Training / Datasets** | None downloaded or trained | `0` LLM weights downloaded, `0` models trained, `0` datasets modified | **Compliant** |

---

## 2. Exact File Change Manifest (Phase 4B-R.1)

### Created Files
- [.python-version](file:///home/hrittik702/Desktop/ctdi-model-project/.python-version) — Project Python version pin (`3.12`)
- [pyproject.toml](file:///home/hrittik702/Desktop/ctdi-model-project/pyproject.toml) — Multi-group dependency manifest (Core CPU PyTorch + Dev + Research + SLM)
- [uv.lock](file:///home/hrittik702/Desktop/ctdi-model-project/uv.lock) — Exact locked resolution for `149` cross-platform package entries (`143` installed on Linux)
- [research/ENVIRONMENT_SETUP.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/ENVIRONMENT_SETUP.md) — Portable teammate reproducibility & troubleshooting guide
- [research/recovery/phase-4b-r/4b-r-1/README.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-1/README.md) — Phase 4B-R.1 recovery documentation index
- [research/recovery/phase-4b-r/4b-r-1/00-summary.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-1/00-summary.md)
- [research/recovery/phase-4b-r/4b-r-1/01-environment-implementation.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-1/01-environment-implementation.md)
- [research/recovery/phase-4b-r/4b-r-1/02-verification-results.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-1/02-verification-results.md)
- [research/recovery/phase-4b-r/4b-r-1/03-integrity-and-handoff.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-1/03-integrity-and-handoff.md)

### Modified Tracked Files (Environment Manifests & Setup Docs Only)
- [requirements.txt](file:///home/hrittik702/Desktop/ctdi-model-project/requirements.txt) — Added `pyarrow>=15.0.0`, `pydantic>=2.0.0`, `pytest>=8.0.0`, `httpx>=0.27.0` and CPU PyTorch / `uv.lock` usage header
- [README.md](file:///home/hrittik702/Desktop/ctdi-model-project/README.md#L108-L125) — Updated Quick Start `### 1. Environment Setup` to use `uv sync`, `npm ci`, and link `research/ENVIRONMENT_SETUP.md`

### Rebuilt Untracked Local Environment Directories
- `.venv/` — Rebuilt from scratch (`1.6 GiB` standalone Python `3.12.16` + CPU wheels); historical broken `.venv` (`5.8 GiB`) removed **only after** replacement verification passed
- `frontend/node_modules/` — Rebuilt cleanly via `npm ci` from `frontend/package-lock.json`
- User-space tool installed outside repo: `$HOME/.local/bin/uv` (`uv 0.13.10` via `pipx`) and standalone CPython under `$HOME/.local/share/uv/python/`

---

## 3. Remaining Technical Risks & Recommended Scope for Phase 4B-R.2

All environment blockers are cleared; **Phase 4B-R.2 can safely begin**. Remaining source-code, scientific, API, and test defects (intentionally preserved untouched in Phase 4B-R.1) should be prioritized next:

1. **Syntax & Import Repairs (`P0`)**:
   - Fix uncommitted typo in [src/dataset/split.py:121-122](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/split.py#L121-L122).
   - Restore `import sys` in [src/preprocessing/build_aligned_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/build_aligned_dataset.py#L27).
   - Fix `SyntaxWarning` raw escape string in [src/dataset/build_final_package.py:373](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/build_final_package.py#L373).
2. **Backend API & Phase 4A Context Bug Fixes (`P0`/`P1`)**:
   - Fix `NaN` JSON serialization crash at [api.py:290](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L290) and `lookup_wid` timestamp offset bug at [api.py:258-280](file:///home/hrittik702/Desktop/ctdi-model-project/api.py#L258-L280); add NaN regression coverage to `tests/test_api_endpoints.py`.
   - Fix circular wind direction mean (`atan2`), `start_timestamp` `month=0` season fallback, mixed-block detection, and Z-score safety guards in [src/context/context_features.py](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/context_features.py).
3. **Offline Test Suite & Doc Hygiene (`P1`)**:
   - Decouple [tests/test_experimental_dataset.py](file:///home/hrittik702/Desktop/ctdi-model-project/tests/test_experimental_dataset.py) and `tests/test_context.py::test_context_builder_with_real_window` from purged `data/interim/` artifacts (anchoring core tests against `data/final/`), reconcile the `682` vs `683` raw file assertion, and correct `419,496` / `North (NT)` / UI contract inconsistencies before beginning Phase 4C.
