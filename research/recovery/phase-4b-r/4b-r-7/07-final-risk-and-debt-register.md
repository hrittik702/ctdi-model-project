# Phase 4B-R.7 — Final Technical Debt & Risk Register (`Step P`)

All remaining technical, scientific, and operational items are partitioned into the four formal Step P categories so optional polish or later-phase dependencies never masquerade as Phase `4C-0` blockers.

---

## Category A — Blocks `Phase 4C-0`

**Count: `0` Blocking Issues.**

Every scientific, numerical, spatial, normalization, chronological-split, target-mask, environment, and test prerequisite required to build the `Phase 4C-0` evaluation harness and Hong Kong baseline/CTDI models (`E1`–`E3`) on `hk-b` is verified and operational. *(Note: Creating the working-tree Git commit checkpoint in `08-git-checkpoint-preparation.md` and generating a deterministic `val`-split mask suite as Task 1 of `Phase 4C-0` are procedural entry steps, not broken defects.)*

---

## Category B — Blocks Later Research Phases (`Phase 4C-1` / `Phase 4C-2` / `Phase 5+`)

| ID | Sev | Finding & Current Evidence | Impact | Recommended Action | Target Phase | Blocks 4C-0 |
| :---: | :---: | :--- | :--- | :--- | :---: | :---: |
| **RB-01** | `P1` | **No Local Pretrained SLM Weights (`~/.cache/huggingface` absent)**: `HuggingFaceSLMContextEncoder` fails fast (`FileNotFoundError`) under `local_files_only=True`; `pretrained_inference_verified = False`. | Cannot execute real pretrained SLM conditioning (`E7`–`E9`) until weights (e.g. `Qwen/Qwen2.5-0.5B`) are provisioned locally. | Provision checksum-verified local HF model directory on target compute before `Phase 4C-2` and pre-cache detached `z_raw` tensors. | `Phase 4C-2` | **No** |
| **RB-02** | `P1` | **CPU-Only Local Host (`0` CUDA GPUs; `torch 2.15.0+cpu`)**: `15 GiB` RAM, CPU-only workstation. | Sufficient for `4C-0` baselines, `10`-step diffusion smoke tests, and `CTDI` prototyping, but 50-step $\times$ 50-sample reverse diffusion across `62,224` test windows $\times$ `3` seeds requires GPU compute. | Develop & unit-test `4C-1` denoiser on CPU (`10` steps, subset), then execute full `3`-seed diffusion training/sampling on CUDA compute. | `Phase 4C-1` / `4C-2` | **No** |
| **RB-03** | `P2` | **Unresolved Diffusion Hyperparameters & Conditioning Choices**: $\boldsymbol{\epsilon}$- vs $\hat{\mathbf{x}}_0$- vs $v$-prediction, $\lambda_1$ physical loss weight, `d_context` (`128` vs `512` vs `d_slm`), and `station_level` vs `regional` AdaLN. | Provisional engineering defaults (`128`, `station_level`) are unvalidated scientifically until controlled runs complete. | Resolve empirically via `Phase 4C-1` validation sweeps and `Phase 4C-2` ablations (`E8`, `E9`) + non-LM/random/shuffled controls (`E6`). | `Phase 4C-1` / `4C-2` | **No** |
| **RB-04** | `P2` | **Overlapping Stride-`1h` Test Window Mask Independence (`99.86%–100%` adjacent visibility)**: Hidden cells in test window `g` are visible in overlapping windows `g±1` (`03-numerical-semantic-and-leakage-verification.md`). | Stateful cross-window inference or overlapping hourly prediction averaging would leak ground truth on `11/12` test scenarios; naive i.i.d. `t`-tests understate variance. | Enforce **strictly stateless per-window evaluation** in `Phase 4C-0` runner, prohibit cross-window prediction averaging on partial masks, and use moving-block bootstrap ($\ge 24\text{--}48\text{h}$) for CIs. | `Phase 4C-0` Runner Rule | **No** *(Enforced in `4C-0` spec)* |
| **RB-05** | `P2` | **Unspecified Validation-Split Masking & Untested `custom_evaluation_mask` Row Order**: `split="val"` defaults `M_target` to zeros; `custom_evaluation_mask` expects flat NPZ row order `(N_raw_windows, 24, C)` (`_row_window_ids`), not `(N_groups, 16, 24, C)`. | Tuning hyperparameters without a fixed `val` mask risks ad-hoc validation or accidental `test` peeking; passing group-ordered masks misaligns or errors. | Generate deterministic `val` masks (`val_mcar_30`, `val_block_30`, `val_outage_s1`) + add unit test for `set_custom_evaluation_mask()` as **Task 1 of `Phase 4C-0`**. | `Phase 4C-0` Entry Task | **No** |

---

## Category C — Optional Maintainability, Hygiene & UI Polish

| ID | Sev | Finding & Current Evidence | Impact | Recommended Action | Target Phase | Blocks 4C-0 |
| :---: | :---: | :--- | :--- | :--- | :---: | :---: |
| **RC-01** | `P2` | **`10/152` Legacy/Interim Tests & `validate_final_dataset.py` Check 14 Read Git-Ignored `data/interim/`**: `test_context.py:98`, `7` tests in `test_experimental_dataset.py`, and `2` in `test_phase4b_r3_reproducibility.py` read local `data/interim/{windows,experiments,metadata,aligned}` files; `hk-c-local-mask-v1` reads tracked `data/raw/` CSVs instead of `hong_kong_dataset_contract.json`. | All `152` tests pass in this workspace and `142/152` + all dataset/context/API loaders work on a clean clone, but `10` tests fail on a fresh `git clone` without staging `data/interim/`. | Track `raw_data_sha256_manifest.json` under `configs/` and add `data/final/` fallbacks (or `pytest.skip` when `data/interim/` absent) during `Phase 4C-0` housekeeping. | Optional (`4C-0` Hygiene) | **No** |
| **RC-02** | `P2` | **Case-Duplicate `research/{checkpoints,Checkpoints}` & `{reports,Reports}` + Legacy `configs/config.yaml` & Untracked `environment.yml`**: Preserved under non-deletion rules; `.gitignore` also lacks explicit `.venv/` and `.pytest_cache/`. | Case-duplicate directories can collide on macOS/Windows case-insensitive filesystems; `environment.yml` (`python=3.10`) and `configs/config.yaml` are obsolete. | Add `.venv/` & `.pytest_cache/` to `.gitignore`, omit `environment.yml` from Git commit, and optionally consolidate case-duplicate `research/` folders in a dedicated cleanup commit. | Git Checkpoint / Optional | **No** |
| **RC-03** | `P3` | **Legacy Archived Body Lines in `Final Training Dataset v1.0.md` & `Phase 4C Training Data Manifest.md`**: Top supersession banners warn readers, but archived body sections still display historical `CO`, `npz["data"]`, and `North (NT)` text. | Could confuse a reader who skips the top `[!IMPORTANT]` supersession banner instead of reading `HK_DATASET_USAGE_GUIDE.md`. | Optionally edit or archive legacy body sections in a future documentation pass. | Optional | **No** |
| **RC-04** | `P3` | **Frontend Build Warnings, Minor Layout Crowding & Accessibility Polish**: `8` `@heroui/styles` `:is()` CSS warnings, `1.13 MB` JS bundle (`293 kB` gzip),stale tracked `frontend/dist/`, `windowCache.js` buffer neighbor `404` prefetch, and unlabeled `<select>`/range inputs on `#comparison`. | Zero scientific or functional errors (`0` console errors across all `10` views). | Optional code-splitting, buffer-aware prefetch skip, and `aria-label` additions in `Phase 5+` UI polish. | `Phase 5+` Optional | **No** |

---

## Category D — Approved Deferred Scientific Limitations

| ID | Sev | Approved Limitation | Governance Basis & Mitigation | Blocks 4C-0 |
| :---: | :---: | :--- | :--- | :---: |
| **RD-01** | `Info` | **36-Month Upstream Speedmap XML Archive Absent Locally**: Raw-to-frozen re-extraction of traffic channels cannot run offline without external monthly TD ZIP archives. | Approved **Decision `D11`**; primary configuration **`hk-b` (`11`ch)** is `100%` offline-reproducible and traffic-free. | **No** |
| **RD-02** | `Info` | **Non-Local `6`-Link Harbour-Tunnel Traffic Proxy & ERA5 Rainfall Substitution**: `626/632` links lacked public coordinates; retrospective HKO AWS visibility is publicly irrecoverable. | Approved **Decisions `D03`–`D05`, `D07`** & Phase 1 Visibility Report; `hk-c` & `hk-c-local-mask-v1` explicitly labeled harbour proxies; Channel 9 is ERA5 `rainfall` (`mm`). | **No** |
| **RD-03** | `Info` | **Universal Daytime `NO2–O3` Correlation Penalty Disabled (`lambda_photo = 0.0`)**: Invalidated across roadside canyons & autumn PRD plumes (`35.8% > -0.3`). | Classified `heuristic_experimental_disabled_by_default` in `hk_architecture_contract_v1.json`; optional conditional study only in `Phase 4C-2`. | **No** |
