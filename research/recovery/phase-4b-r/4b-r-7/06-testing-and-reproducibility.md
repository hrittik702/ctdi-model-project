# Phase 4B-R.7 — Automated Testing, Environment & Teammate Reproducibility (`Steps C, M & N`)

---

## 1. Complete Automated Test Suite Review & Execution (`Step M`)

- **Command**: `.venv/bin/python -B -m pytest -p no:cacheprovider -v -ra tests/`
- **Measured Results (`2026-11-30`)**:
  - **Collected**: **`152`** items across `9` test modules (`initial audit baseline`: `0/29` runnable due to broken `.venv` & syntax errors; `Phase 4B-R.2`: `66/75` $\to$ `85/85` in `R.3` $\to$ `114/114` in `R.4B` $\to$ `128/128` in `R.5` $\to$ **`152/152`** in `R.6`/`R.7`).
  - **Passed**: **`152 / 152` (`100%`)**
  - **Failed**: `0` | **Skipped**: `0` | **Collection Errors**: `0` | **Pytest Warnings**: `0`
  - **Duration**: **`74.39s` (`0:01:14`)**

### 1.1 Pre-Existing Test Modification Integrity Audit (`git diff tests/`)
Inspection of all `3` modified pre-existing test files (`test_api_endpoints.py`, `test_context.py`, `test_experimental_dataset.py`) confirmed **zero scientific assertions were weakened**:
- `test_api_endpoints.py`: Tightened `windows_indexed > 0` $\to$ exact `== 418992`, verified `CB` window `0` `NaN -> null`, and replaced the buggy `HTTP 200` expectation on purged buffer window `18390` with strict `HTTP 404` (`PURGED_BUFFER_WINDOW`).
- `test_context.py`: Replaced positional `iloc[0]` with verified `window_id == 0` lookup and added `test_circular_wind_and_january_season_regression`.
- `test_experimental_dataset.py`: Reconciled `683 -> 682` tracked raw files while **upgrading** from hashing one CSV to verifying all `682` raw files + `source_manifest.json` via `verify_raw_manifest()`.

### 1.2 Coverage Taxonomy & Untested Assumptions
- **Covered Categories**: Unit (`test_phase4b_r2_stabilization.py`, `test_context.py`), Synthetic-Fixture (`contract`, `mask`, `loss`, `autograd`, `pipeline` fixtures), Production-Data & Scientific-Invariant (`418,992` windows, `12` test masks, counterfactual leakage), Reproducibility (`46/46` SHA-256, `11`-ch offline parity), and Application Integration (`23`-thread cold-start concurrency, `SafeJSONResponse`, `501` gates).
- **Important Untested Assumptions (Explicitly Handed Off to Phase 4C-0)**:
  1. **Validation-Split Masking Protocol**: `HongKongSpatialTemporalDataset(split="val")` defaults `self._m_eval` to zeros (`benchmark_scenario` is restricted to `split="test"`). A deterministic `val` mask suite is a mandatory Task 1 deliverable in `Phase 4C-0`.
  2. **`custom_evaluation_mask` / `set_custom_evaluation_mask()` Row Ordering**: Untested in `tests/`; callers must supply raw NPZ row order `(N_raw_windows, 24, C)` aligned to `ds._row_window_ids`, **not** group order `(N_groups, 16, 24, C)`.
  3. **Executable Metrics & Overlapping Window Runner**: `src/evaluation/metrics.py` remains a `NotImplementedError` placeholder until `Phase 4C-0`.
  4. **Real Local Pretrained SLM Tokenizer/Weights**: Tested via synthetic `_DummyBackbone` fixture; actual HF weight loading remains unverified offline (`0` local weights).

---

## 2. Independent Environment Verification (`Step C`)

We explicitly distinguish three distinct reproducibility tiers:

| Tier | Scope | Empirical Result (`2026-11-30`) |
| :--- | :--- | :--- |
| **1. Existing Workspace `.venv`** | `.venv/bin/python` (`3.12.16` via `~/.local/share/uv/python/cpython-3.12.16-...`) while OS `/usr/bin/python3` is `3.14.4`; Node `v26.13.0` / npm `11.20.0` | **VERIFIED** (`uv pip check`: `143` compatible packages in `2ms`; `torch 2.15.0+cpu`, `pandas 3.1.1`, `pyarrow 26.0.1`, `fastapi 0.165.0`, `transformers 5.24.1`, `pytest 9.2.0`; `npm ls --depth=0` clean). |
| **2. Lockfile Consistency** | `.python-version` (`3.12`), `pyproject.toml`, `uv.lock`, `frontend/package-lock.json` | **VERIFIED** (`uv lock --check` resolved `149` platform entries in `8ms` with `0` drift). |
| **3. Clean Isolated Environment Reconstruction** | Fresh `/tmp/ctdi_clean_venv_ff3xZx/venv` created via `uv venv --python 3.12.16 --offline && uv sync --active --frozen --all-extras --offline` (removed via `trap`) | **VERIFIED OFFLINE FROM LOCAL CACHE** (`143` packages installed in `4.58s`, `uv pip check` passed, core imports verified). *Limitation*: A teammate on a fresh machine without a warm `uv`/`npm` cache requires internet access once during initial `uv python install 3.12 && uv sync --all-extras --frozen` and `npm ci`. |

---

## 3. Teammate 12-Step Reproducibility Audit (`Step N`)

- **Hardcoded Machine Paths**: **`0` machine-specific absolute paths** exist in `src/**`, `api.py`, `configs/**`, `tests/**`, or `frontend/src/**` (relative links in `ENVIRONMENT_SETUP.md` and `HK_DATASET_USAGE_GUIDE.md` were also normalized in `4B-R.7`; historical `file:///home/hrittik702/...` links remain only in archived `audits/` & `4b-r-1..6/` reports and one notebook stdout string).
- **Git-Tracked vs. Git-Ignored Artifact Audit (`git ls-files`)**:
  - **Tracked in Git (`740` files under `data/`)**: All `51` files in `data/final/CTDI_AirPollution_TrainingDataset_v1.0/` (`~121 MB`) and all `682` files in `data/raw/` **are already Git-tracked**!
  - **Git-Ignored (`data/interim/`)**: The `22` Phase `4B-R.3` recovered files in `data/interim/{windows,experiments,metadata,aligned}` are git-ignored (`!!`) and absent on a brand-new `git clone`.

| Step | Teammate Action (Assuming `4B-R` Checkpoint Is Committed) | Fresh-Clone Status | Evidence / Notes |
| :---: | :--- | :---: | :--- |
| `1–3` | Clone repo, `uv python install 3.12`, `uv sync --all-extras --frozen`, `cd frontend && npm ci` | **WORKS** | Requires one-time internet access to fetch locked Python/CPU-PyTorch & npm packages. |
| `4–6` | Obtain `Dataset v1.0`, verify `46/46` `SHA256SUMS`, locate `hk_spatial_contract_v1.json` | **WORKS** | Tracked directly in Git (`data/final/...` + `configs/hk_spatial_contract_v1.json`). |
| `7–9` | Load `hk-b` (`HongKongSpatialTemporalDataset`), retrieve synchronized `train` & masked `test` batches | **WORKS (`0` `data/interim/` needed)** | Consumes only `data/final/` & `configs/*.json` (`hk-c-local-mask-v1` also reads tracked `data/raw/` station/link CSVs). |
| `10–11` | Build leak-free prompts (`EnvironmentalContextBuilder`) & run `MockSLMContextEncoder` (`[B, 16, 128]`) | **WORKS (`0` `data/interim/` needed)** | Consumes only dataset batches + `configs/hk_context_contract_v1.json`. |
| `12` | Run automated verification (`pytest` & `validate_final_dataset.py`) | **`142/152` WORK ON CLEAN CLONE; `10` TESTS NEED `data/interim/`** | `test_teammate_consumption.py`, `test_api_endpoints.py`, `test_phase4b_r2`, `r4b`, `r5`, `r6` (`124` tests) have **zero** `data/interim/` coupling; `10` legacy/interim tests (`test_context.py:98`, `7` in `test_experimental_dataset.py`, `2` in `test_phase4b_r3_reproducibility.py`, plus `validate_final_dataset.py` Check 14 `raw_data_sha256_manifest.json`) read git-ignored `data/interim/` paths (`Category C` clean-clone hygiene item). |
