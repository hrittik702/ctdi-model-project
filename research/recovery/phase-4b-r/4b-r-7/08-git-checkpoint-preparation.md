# Phase 4B-R.7 — Git Recovery Checkpoint Preparation (`Step Q`)

> [!IMPORTANT]
> **Working-Tree vs. Permanent Git Checkpoint Distinction**:
> Per strict Phase `4B-R.1`–`4B-R.7` operational guardrails, **zero `git add`, `git commit`, `git tag`, `git stash`, or `git push` commands have been executed**. The repository currently sits at a verified **working-tree checkpoint** on `main` @ `4125eaca2151117cd400a005a88f2d6917b12f38` (`0` staged changes). Human review and explicit commit execution are required to turn this working tree into a permanent Git checkpoint before starting `Phase 4C-0`.

---

## 1. Complete Working-Tree Inventory Across the 11 Step Q Categories

Inspection of `git status --porcelain=v1 -uall` (including the `13` new `4b-r-7/` report files and `4` living-status updates added in `4B-R.7`) accounts for **`210` working-tree entries (`69` Modified `M`, `2` Deleted `D`, `139` Untracked `??`)**, plus git-ignored local directories (`!!`), with **`0` credential/secret files**:

| # | Category | Paths & Counts | Disposition for Git Checkpoint |
| :---: | :--- | :--- | :---: |
| `1` | **Environment & Dependency Management** | `.gitignore` (`M`), `requirements.txt` (`M`), `.python-version` (`??`), `pyproject.toml` (`??`), `uv.lock` (`??`); *plus obsolete untracked `environment.yml` (`??`)* | **Commit `5` canonical files**; **DO NOT stage `environment.yml`** (obsolete `python=3.10` Conda file; delete or ignore). *(Optional: append `.venv/` & `.pytest_cache/` to `.gitignore` first).* |
| `2` | **Structural Source-Code Corrections** | `src/dataset/{split.py (clean after R.2 fix vs HEAD? Check: split.py had uncommitted typo pre-audit so fixed back to HEAD!), build_final_package.py, windowing.py}` (`M`), `src/preprocessing/{alignment,build_aligned_dataset,build_provenance,build_windows,pipeline,temporal_alignment}.py` (`M`) | **Commit all** (`SyntaxError`, `SyntaxWarning`, missing `import sys`, import-time `mkdir`, and offline pipeline/manifest validators). |
| `3` | **Dataset Infrastructure** | `src/dataset/{__init__.py,normalization.py,validate_final_dataset.py}` (`M`), `src/dataset/{configurations.py,contract.py,hk_dataset.py,spatial.py}` (`??`), `configs/{hong_kong_dataset_contract.json,hk_spatial_contract_v1.json,hk_normalization_stats_v1.json}` (`??`) | **Commit all** (required by every teammate to load `hk-a`/`hk-b`/`hk-c` synchronized tensors). |
| `4` | **Scientific Transformations** | `src/preprocessing/{traffic_hourly_aggregation.py,traffic_spatial_mapping.py}` (`M`), `src/dataset/transformations.py` (`??`), `configs/hk_traffic_anomaly_timestamps_v1.json` (`??`) | **Commit all** (idempotent `S02` `/2.0` month-boundary fix & `>10 km` `hk-c-local-mask-v1` guard). |
| `5` | **Context & SLM Infrastructure** | `src/context/{__init__,context_builder,context_features,context_serializer,slm_encoder}.py` (`M`), `src/context/contract.py` (`??`), `configs/hk_context_contract_v1.json` (`??`) | **Commit all** (`Schema 2.1.0`, circular wind, neutral sector wording, `torch.no_grad()` autograd fix, visible-value cache keys). |
| `6` | **Architecture Contracts & Validators** | `src/architecture/{__init__,contract}.py` (`??`), `configs/hk_architecture_contract_v1.json` (`??`) | **Commit all** (`[B,16,24,C] -> [B,16,24,5]`, `EmbeddingDimensionSpec`, `M_target`, `ReLU(-x_phys)^2`, `E1`–`E10`). |
| `7` | **Backend & Frontend Application** | `api.py` (`M`), `14` modified files under `frontend/src/**` (`M`) (`frontend/dist/` untouched at `HEAD`) | **Commit all `15` files** (`SafeJSONResponse`, HKT lookup, `404` buffer guard, `RLock` cold-start concurrency fix, `/api/capabilities`, `501` gates, HK-only UI). |
| `8` | **Automated Tests** | `tests/{test_api_endpoints,test_context,test_experimental_dataset}.py` (`M`), `tests/{test_phase4b_r2_stabilization,test_phase4b_r3_reproducibility,test_phase4b_r4b_dataset_contract,test_phase4b_r5_context_recovery,test_phase4b_r6_architecture_and_app}.py` (`??`) | **Commit all `8` files** (`152/152` passing tests). |
| `9` | **Living Research Documentation** | `32` modified `.md` files (`README.md`, `research/MASTER_RESEARCH_DOCUMENT.md`, `research/research_status.md`, `Architecture/*.md`, `Dataset/*.md`, `Decisions/*.md`, `Experiments/*.md`, `Findings/*.md`, `Checkpoints/*.md`) + `2` untracked guides (`research/ENVIRONMENT_SETUP.md`, `research/Dataset/HK_DATASET_USAGE_GUIDE.md`) | **Commit all `34` files**. |
| `10` | **Generated Analytical & Audit/Recovery Reports** | `research/Dataset/Analysis/hong_kong_dataset_overview_corrected.ipynb` (`??`), `research/audits/2026-11-29/` (`12` files `??`), `research/recovery/phase-4b-r/{4b-r-1..4b-r-7}/` (`102` files `??`, including `4b-r-4a/analysis/` & `4b-r-5/analysis/`) | **Commit all `115` files** (preserves full audit trail + `s02_doubled_timestamps.csv` cross-checked by `transformations.py`). |
| `11` | **Pre-Existing Unrelated User Modifications & Ignored Caches** | • Pre-existing unstaged deletions (`2 D`): `scratch/curate_ctdi_specs.py`, `scratch/curate_dataset_readme.py`<br>• Pre-existing untracked (`1 ??`): `environment.yml`<br>• Git-ignored (`!!`): `.venv/`, `frontend/node_modules/`, `data/interim/` (`22` recovered files), `data/recovery/` (`31` files incl. `frontend_dist_check`), `__pycache__/`, `.pytest_cache/`, empty `ponytail/`<br>• **Secrets scan**: **`0` `.env`/key/credential files** | • **Review `scratch/curate_*.py` (`2 D`)**: Recommend staging deletion (`git rm`) since both contain obsolete `/home/mocha/...` scripts targeting old docs (or `git checkout -- scratch/` if human wants to keep them).<br>• **Exclude `environment.yml`**.<br>• **Keep all `!!` caches & `data/recovery/` git-ignored**. |

---

## 2. Recommended Commit Strategy & Trade-Offs

### Option A (Recommended): **Five Thematic Atomic Commits + Annotated Tag `v0.4b-r7-checkpoint`**
- **Pros**: Clean `git bisect` granularity separating environment, dataset/scientific contracts, context/architecture specs, full-stack app fixes, and audit/recovery documentation; easy PR review by subsystem.
- **Cons**: Intermediate commits `1`–`3` precede `tests/test_phase4b_r6_architecture_and_app.py` (though each commit remains syntactically valid and self-contained).

1. **Commit 1 — Environment & Core Stabilization (`4B-R.1` & `4B-R.2`)**:
   - Paths: `.gitignore`, `.python-version`, `pyproject.toml`, `uv.lock`, `requirements.txt`, `src/dataset/{build_final_package,windowing}.py`, `src/preprocessing/{alignment,build_aligned_dataset,build_provenance,build_windows,pipeline,temporal_alignment}.py`, `tests/test_phase4b_r2_stabilization.py`, `tests/test_phase4b_r3_reproducibility.py`
   - Suggested message: `build(env): lock uv Python 3.12 CPU environment and stabilize preprocessing imports`
2. **Commit 2 — Hong Kong Dataset Contracts & Traffic Corrections (`4B-R.4B`)**:
   - Paths: `src/preprocessing/{traffic_hourly_aggregation,traffic_spatial_mapping}.py`, `src/dataset/{__init__,configurations,contract,hk_dataset,normalization,spatial,transformations,validate_final_dataset}.py`, `configs/{hong_kong_dataset_contract,hk_spatial_contract_v1,hk_normalization_stats_v1,hk_traffic_anomaly_timestamps_v1}.json`, `tests/{test_experimental_dataset,test_phase4b_r4b_dataset_contract}.py`, `research/Dataset/Analysis/hong_kong_dataset_overview_corrected.ipynb`
   - Suggested message: `feat(dataset): add versioned HK dataset/spatial contracts, hk-b default, and traffic fixes`
3. **Commit 3 — Leak-Free Semantic Context & Architecture Contracts (`4B-R.5` & `4B-R.6`)**:
   - Paths: `src/context/**`, `src/architecture/**`, `configs/{hk_context_contract_v1,hk_architecture_contract_v1}.json`, `tests/{test_context,test_phase4b_r5_context_recovery}.py`
   - Suggested message: `feat(architecture): reconcile HK tensor/mask/loss contracts and leak-free context v2.1`
4. **Commit 4 — FastAPI Backend & React Frontend Reconciliation (`4B-R.6`)**:
   - Paths: `api.py`, `frontend/src/**`, `tests/{test_api_endpoints,test_phase4b_r6_architecture_and_app}.py`
   - Suggested message: `fix(app): repair NaN JSON serialization, HKT buffer lookup, cold-start locking, and HK UI gates`
5. **Commit 5 — Reconciled Research Docs & Phase 4B-R Audit/Recovery Archive (`4B-R.1`–`4B-R.7`)**:
   - Paths: `README.md`, `research/**` *(plus `git rm scratch/curate_ctdi_specs.py scratch/curate_dataset_readme.py` if approved)*
   - Suggested message: `docs(recovery): record 2026-11-29 audit, Phase 4B-R.1-R.7 verification, and Phase 4C-0 handoff`

### Option B (Simpler Alternative): **Single Coherent Milestone Commit**
- Stage all `209` approved paths (excluding `environment.yml`) into one commit:
  `chore(recovery): complete Phase 4B-R.1-R.7 stabilization and Phase 4C-0 readiness gate`
- **Trade-Off**: Atomic snapshot of the exact `152/152` verified tree in one SHA, at the cost of coarser `git blame` history.
