# 01 — Baseline & Repository Inventory

This report documents **Stage 0 (Audit Baseline)** and **Stage 1 (Logical & Historical Repository Inventory)**.

---

## 1. Stage 0 — Audit Baseline

| Parameter | Observed Value | Evidence Source |
| :--- | :--- | :--- |
| **Project Root** | `/home/hrittik702/Desktop/ctdi-model-project` | Working directory |
| **Audit Timestamp** | `2026-11-29T14:00:29+05:30` (final verification `2026-11-29T14:12:12+05:30`) | `date -Iseconds` |
| **Operating System** | Linux `7.2.15-76070215-generic` (`x86_64`, Ubuntu 26.04 base) | `uname -a`, `/usr/bin/python3` build |
| **GPU / CUDA** | None accessible (`nvidia-smi: command not found`) | Shell probe |
| **Active Git Branch** | `main` | `git branch -a` |
| **HEAD Commit** | `4125eaca2151117cd400a005a88f2d6917b12f38` (`Frontend Optimisation v2.1`, `2026-09-20`) | `git log` |
| **Remote Branches** | `origin/main` (`4125eac`), `origin/base/slm` (`5792172`), `origin/feature/preprocessing` (`69757e5`) | `git branch -a` |
| **Uncommitted Workspace Changes** | `M src/dataset/split.py`, ` D scratch/curate_ctdi_specs.py`, ` D scratch/curate_dataset_readme.py`, `?? .venv/`, `?? environment.yml` | `git status --short` |
| **Agent Instructions Discovered** | [ponytail/SKILL.md](file:///home/hrittik702/Desktop/ctdi-model-project/.agents/skills/ponytail/SKILL.md) + workspace rule `.agents/rules/ponytail.md` (`ponytail/` dir empty) | `.agents/` inspection |
| **Virtualenv Interpreter (`.venv`)** | **BROKEN**: `.venv/bin/python3 -> /usr/bin/python3` (`Python 3.14.4`), whereas `.venv/pyvenv.cfg` specifies `3.12.3` and `.venv/lib/` contains only `python3.12/` | `.venv/pyvenv.cfg`, `.venv/bin/` |
| **System Python** | `Python 3.14.4` (`/usr/bin/python3`), includes `numpy==2.3.5`, `pytest==9.0.2`, `PyYAML==6.0.3`, `tqdm==4.67.3`, `joblib==1.5.2`, `nltk==3.9.2`; lacks `torch`, `pandas`, `pyarrow`, `fastapi`, `scipy`, `sklearn` | `importlib.metadata` query |
| **Node.js / npm** | Node `v26.13.0`, npm `11.20.0`; `frontend/node_modules/.bin/*` flattened (non-symlink files) breaking `./node_modules/.bin/vite` (`ERR_MODULE_NOT_FOUND`) | Shell probe, `ls -la frontend/node_modules/.bin/` |

---

## 2. Stage 1 — Logical Repository Inventory (`HEAD = 4125eac`)

### 2.1 Top-Level Workspace Map

| Path | Size / Scale | Purpose & Current State | Audit Status |
| :--- | :--- | :--- | :---: |
| [api.py](file:///home/hrittik702/Desktop/ctdi-model-project/api.py) | 369 LOC | FastAPI service serving frozen dataset samples/metadata; 14 UI comparison/imputation endpoints unimplemented; crashes on `NaN` serialization & missing `pyarrow` | `BROKEN` |
| [configs/](file:///home/hrittik702/Desktop/ctdi-model-project/configs/) | 2 YAML files | `config.yaml` (22 lines, stale `data/processed`) & `experiment_masking.yaml` (`v1.1.0`, 111 lines, authoritative HK config) | `PARTIAL` |
| [src/preprocessing/](file:///home/hrittik702/Desktop/ctdi-model-project/src/preprocessing/) | 15 `.py` files | Phases 1–3 ingestion/cleaning/alignment/windowing; `pipeline.py` stub; `build_aligned_dataset.py` missing `import sys`; `alignment.py` legacy | `BROKEN` |
| [src/dataset/](file:///home/hrittik702/Desktop/ctdi-model-project/src/dataset/) | 8 `.py` files | Phase 4B normalization/masking/splitting/packaging; `split.py:121` SyntaxError; `windowing.py` stub; `validate_final_dataset.py` broken on `682` raw files | `BROKEN` |
| [src/context/](file:///home/hrittik702/Desktop/ctdi-model-project/src/context/) | 6 `.py` files | Phase 4A context extraction, leakage firewall, `MockSLMContextEncoder`, `HuggingFaceSLMContextEncoder` (blocked on `torch`/`transformers`) | `PARTIAL` |
| [src/models/](file:///home/hrittik702/Desktop/ctdi-model-project/src/models/) | 1 file (4 LOC) | Docstring-only `__init__.py`; zero baselines, CTDI, VAE, or diffusion code | `NOT STARTED` |
| [src/evaluation/](file:///home/hrittik702/Desktop/ctdi-model-project/src/evaluation/) | 2 files (11 LOC) | `metrics.py` raises `NotImplementedError`; zero metric functions | `NOT STARTED` |
| [tests/](file:///home/hrittik702/Desktop/ctdi-model-project/tests/) | 4 test files (29 tests) | API, context, experimental dataset, teammate consumption suites; 0/29 runnable in active Python env | `BROKEN` |
| [frontend/](file:///home/hrittik702/Desktop/ctdi-model-project/frontend/) | 306 MB (`node_modules/` + `dist/` + `src/`) | React 19 + Tailwind v4 + HeroUI + Recharts app; `dist/` from `Sep 26`; `.bin/` shims broken | `PARTIAL` |
| [data/raw/](file:///home/hrittik702/Desktop/ctdi-model-project/data/raw/) | 682 files (`~114 MB` documented) | Immutable HK EPD AQ, ERA5 met, HKO daily ref, Speedmap XML samples & XSD, 629 ATC archive files, notebooks | `VERIFIED` (primary hashes) |
| [data/interim/](file:///home/hrittik702/Desktop/ctdi-model-project/data/interim/) | 6 files remaining | Only `spatial_distance_matrix.npy`, stale `aligned_hourly_features.parquet`, 3 JSON reports, `.gitkeep`; `air_quality/`, `meteorology/`, `traffic/monthly/`, `aligned/`, `windows/`, `experiments/`, `metadata/` absent on disk | `PARTIAL` / `OBSOLETE` (stale parquet) |
| [data/final/CTDI_AirPollution_TrainingDataset_v1.0/](file:///home/hrittik702/Desktop/ctdi-model-project/data/final/CTDI_AirPollution_TrainingDataset_v1.0/) | 51 files (`~122 MB`) | 46 checksummed package files (`46/46 OK`), `SHA256SUMS`, plus 4 `overview.ipynb` notebooks | `VERIFIED` (NPZ/checksums) |
| [data/canonical/](file:///home/hrittik702/Desktop/ctdi-model-project/data/canonical/) | `.gitkeep` only | Empty placeholder | `NOT APPLICABLE` |
| [notebooks/](file:///home/hrittik702/Desktop/ctdi-model-project/notebooks/) | 6 `.ipynb` files | Pre-executed EDA and cleaning notebooks (`pandas` & `src.` imports; not re-runnable in current env) | `IMPLEMENTED` |
| [research/](file:///home/hrittik702/Desktop/ctdi-model-project/research/) | ~82+ files + PDF + PNGs | CTDI paper PDF, `MASTER_RESEARCH_DOCUMENT.md`, `research_status.md`, `research_timeline.md`, `Architecture/`, `Dataset/`, `Decisions/`, `Experiments/`, `Findings/`, `Literature/`, `Preprocessing/`, duplicate `checkpoints/`/`Checkpoints/` & `reports/`/`Reports/`, 4 `Figures/` + 4 `Dataset/` PNGs | `PARTIAL` |
| `.venv/` | 5.8 GB | Orphaned Python 3.12 site-packages (`torch 2.15.0`, `pandas 3.1.1`, `fastapi 0.162.4`, `scikit-learn 1.9.1`, `scipy 1.18.1`, etc.); unusable symlink to `python3.14` | `BROKEN` |
| [requirements.txt](file:///home/hrittik702/Desktop/ctdi-model-project/requirements.txt) & [environment.yml](file:///home/hrittik702/Desktop/ctdi-model-project/environment.yml) | 16–18 lines | Incomplete manifests (omit `pyarrow`, `pytest`, `httpx`, `transformers`, `keras`) | `PARTIAL` |

---

## 3. Referenced or Historically Deleted Directories Missing on Disk

Several paths referenced by code, docs, tests, or `.gitignore` **do not exist** in the current working tree:

1. **Deleted in Commit `3695ec0` (`2026-09-12`, "dataset download", 149 files changed, -292,774 lines)** (verified via `git diff --name-status d4a8d26 3695ec0`):
   - `models/` (Keras 3 model & adapter), `src/models/baselines.py`, `src/models/temporal_transformer.py`
   - `src/training/`, `src/inference/`, `src/comparison/`, `src/data/`, `src/utils/`
   - `src/evaluation/{evaluate.py, export_cache.py, export_html.py}`, full `src/evaluation/metrics.py`
   - `scripts/{run_experiments.py, generate_delhi_cache.py}`, `train_delhi.py`, `train_keras_delhi.py`, `app.py`, `run_prototype.py`, `configs/{default_config.yaml, delhi_config.yaml}`
   - `results/` (including `results/delhi/*.csv`, `eval_cache*.npz`, `comparison_history.json`) and `runs/` TensorBoard logs
   - Historical tests (`test_keras_*.py`, `test_model_comparison_*.py`, `test_model_pipeline.py`, `test_real_inference_pipeline.py`)
2. **Gitignored / Never Populated or Later Cleaned From Local Disk**:
   - `checkpoints/` (referenced in `api.py:362` at `checkpoints/ctdi/best_temporal_transformer.pt`), `data/processed/` (referenced in `configs/config.yaml:5`), `data/interim/{air_quality, meteorology, traffic/monthly, aligned, windows, experiments, metadata}` (excluded in `4e6a72d`/`213a961`–`13248a1` cleanup / absent from disk), `scripts/verify_raw_datasets.py` (referenced in `README.md:107`), `research/Figures/fig_07_08_09_missingness_pie_charts.png`, `research/Figures/fig_10_real_missingness_masks.png`.
3. **Deleted Uncommitted Files**:
   - `scratch/curate_ctdi_specs.py` and `scratch/curate_dataset_readme.py` (`D` in `git status --short`).

---

## 4. Dependency Manifest Comparison Matrix

| Package | `requirements.txt` | `.venv/lib/python3.12/` (Orphaned) | System Python 3.14 (`/usr/bin/python3`) | Actually Required By Repo |
| :--- | :---: | :---: | :---: | :--- |
| `numpy` | `>=1.24.0` | `2.5.4` | `2.3.5` | `api.py`, `src/*`, `tests/*`, notebooks |
| `pandas` | `>=2.0.0` | `3.1.1` | Missing | `api.py`, `src/*`, `tests/*` (all 4 suites) |
| `pyarrow` | **Missing** | **Missing** | Missing | `api.py`, `src/preprocessing/*`, `src/dataset/*`, `tests/*` (`read_parquet`/`to_parquet`) |
| `torch` | `>=2.0.0` | `2.15.0` | Missing | `src/context/slm_encoder.py`, `tests/test_context.py`, future Phase 4C |
| `fastapi` / `uvicorn` | Yes / Yes | `0.162.4` / `0.54.0` | Missing | `api.py` |
| `httpx` | **Missing** | **Missing** | Missing | `tests/test_api_endpoints.py` (`fastapi.testclient.TestClient`) |
| `pytest` | **Missing** | **Missing** | `9.0.2` | `tests/*` |
| `scikit-learn` / `scipy` | Yes / Yes | `1.9.1` / `1.18.1` | Missing | Future classical baselines |
| `pyyaml` / `tqdm` | Yes / Yes | `6.0.3` / `4.70.1` | `6.0.3` / `4.67.3` | Configs & CLI progress |
| `transformers` | **Missing** | **Missing** | Missing | `src/context/slm_encoder.py::HuggingFaceSLMContextEncoder` |
| `keras` / `tensorflow` | Missing | Missing | Missing | Only referenced in legacy docs/UI labels |
