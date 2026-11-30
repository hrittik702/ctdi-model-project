# Phase 4B-R.7 — Phase 4C Readiness Assessment (`Step T` & Section 28)

---

## 1. Recovery Closure & Phase 4C-0 Readiness Decisions

1. **Recovery Programme Status**: **`COMPLETE WITH APPROVED DEFERRALS`**
   - All mandatory environment, codebase, dataset contract, spatial synchronization, train-only normalization, context leakage, architecture/mask/loss specification, backend thread-safety/JSON/timestamp, frontend gating, and automated verification requirements are complete and independently verified.
   - Upstream 36-month Speedmap XML archive re-extraction (`Decision D11`), local pretrained SLM weight provisioning (`Phase 4C-2`), and optional `NO2–O3` regime regularization remain explicitly and transparently deferred.
2. **Phase 4C-0 Readiness Verdict**: **`READY`**
   - **Zero (`0 / 10`) Mandatory Failure Conditions Triggered**: Frozen Dataset v1.0 is intact (`46/46` SHA-256), cross-split hourly overlap is `0` (`25.0h` physical purge gaps), `M_target` excludes `100%` of natural NaNs and auxiliary channels, `to_model_inputs()` strips ground truth, station ordering `[66, 69..83]` and `[16, 16]` Haversine distances (`1e-6 km` match) are verified, train-only normalization has `0.00e+00` residual error on `294,528` train station-hours, `hk-b` loads deterministically offline, all `12` test masks exist, and all `3` contracts (`dataset`, `context`, `architecture`) cross-validate with `0` contradictions.

---

## 2. Mandatory Phase 4C-0 Prerequisite Matrix (`Step T`)

| # | Prerequisite | Required Evidence | Actual Verified Evidence (`2026-11-30`) | Status | Blocking Issue |
| :---: | :--- | :--- | :--- | :---: | :--- |
| `1` | Development environment functionality | Isolated Python `3.12` + CPU PyTorch + Node/Vite independent of OS Python | `.venv/bin/python -> cpython-3.12.16` (OS is `3.14.4`); `torch 2.15.0+cpu`, `node v26.13.0`, `vite 5.4.21` verified | **PASS** | None |
| `2` | Dependency consistency | Zero package conflicts; locked manifests; reproducible install | `uv lock --check` (`8ms`), `uv pip check` (`143` packages, `0` conflicts), `/tmp` offline clean-venv sync (`4.58s`) | **PASS** | None |
| `3` | Frozen dataset integrity | `46/46` SHA-256 checksums + `15/15` package validator checks | `sha256sum -c SHA256SUMS`: **`46/46 OK`**; `validate_final_dataset.py`: **`15/15 PASS`** (`10.26s`) | **PASS** | None |
| `4` | Raw data integrity | Cryptographic verification of tracked `data/raw/` inventory | `verify_raw_manifest()`: **`682/682`** tracked raw files + `source_manifest.json` `100%` intact | **PASS** | None |
| `5` | Default Hong Kong configuration | `hk-b` (`11` channels: `5` pollutants + `6` ERA5 met) default everywhere | `DEFAULT_CONFIGURATION_ID == "hk-b"` verified in `dataset`, `context`, `architecture`, `api.py`, and React UI | **PASS** | None |
| `6` | Spatial-temporal synchronization | `18,385 / 3,913 / 3,889` groups of `16` sorted stations `[66, 69..83]` + `[16, 16]` Haversine km | All `26,187` groups verified (`0` missing/duplicate stations); Haversine recomputed (`max_abs_diff = 1e-6 km`) | **PASS** | None |
| `7` | Feature schema & units | Consistent channel order & physical units (`wind_speed` in `m/s`, Ch 9 `rainfall` `mm`) | Verified across `configurations.py`, `hong_kong_dataset_contract.json`, `context`, and `api.py` | **PASS** | None |
| `8` | Training-only normalization | Fitted strictly on `train` observations (`0` `val`/`test` leakage) | Recomputed on `294,528` de-overlapped `train` station-hours (`float64`, `ddof=1`): **`0.00e+00` mean & std diff** | **PASS** | None |
| `9` | Target availability & contract | Explicit `[B, 16, 24, 5]` physical pollutant targets (`ug/m3`) | `target_pollutants_physical` & `target_pollutants_mask` (`[B, 16, 24, 5]`) verified across `hk-a`/`b`/`c` | **PASS** | None |
| `10` | Existing benchmark masks | All `12` test scenarios (`mcar`, `block`, `outage`) intact & target-firewalled | `12/12` `masks/*/*.npz` verified (`0` natural NaNs or auxiliary channels in `M_target`) | **PASS** | None |
| `11` | Chronological split isolation | Zero shared hourly observations across `train`, `val`, `test` | Expanded hourly sets: `0` overlap; exact **`25.0h` physical gaps** (`1,504` buffer windows purged) | **PASS** | None |
| `12` | Leakage prevention | Holdout wipe pre-normalization; `to_model_inputs()` strips targets; counterfactual invariance; overlap rules | Verified `0` diffs under `99,999.0` hidden mutation; stateless per-window test rule codified (`RB-04`) | **PASS** | None |
| `13` | Model input contract | Finite `[B, 16, 24, C]` + binary `M_observed` (`torch.where` NaN-safe) | Verified on DataLoader batches (`B=4`) and `prepare_safe_observed_input_torch()` | **PASS** | None |
| `14` | Scientific correction provenance | Versioned idempotent `S02` `/2.0` traffic fix (`36` timestamps) & `>10 km` mask | `hk_traffic_anomaly_timestamps_v1.json` + runtime idempotency guard (`RuntimeError` on repeat) verified | **PASS** | None |
| `15` | Team reproducibility | Zero machine-specific code paths; Git-tracked dataset + contracts | `0` hardcoded paths in `src/`/`api.py`/`configs/`/`tests/`; `data/final/` (`51` files) & `data/raw/` (`682` files) Git-tracked (`10` legacy interim tests noted as `RC-01`) | **PASS** | None |
| `16` | Automated verification | Regression suite passing without weakened scientific assertions | **`152 / 152` passed in `74.39s`** (`0` failed, `0` skipped, `0` weakened assertions) | **PASS** | None |
| `17` | Architecture consistency | Cross-linked `dataset` $\to$ `context` $\to$ `architecture` JSON contracts & loss/mask specs | `validate_hk_architecture_contract()` `valid=True`; `ReLU(-x_phys)^2` verified; `L_photo` disabled (`0.0`) | **PASS** | None |
| `18` | Evaluation protocol definition | Physical-unit `ug/m3` metrics on `M_target==1`, zero-safe MAPE, stateless window isolation, `val` mask plan | Documented in `Evaluation Metrics.md` and `10-phase-4c-0-handoff.md` (`val` mask generation = `4C-0` Task 1) | **PASS** | None |
| `19` | Repository checkpoint preparedness | Complete `210`-path classification & commit plan ready for human execution | Documented in `08-git-checkpoint-preparation.md` (`0` secrets; `HEAD` intact at `4125eaca...`) | **PASS** | Awaiting human `git commit` |

---

## 3. Explicit Non-Blockers & Entry Procedure for `Phase 4C-0`

- **Not Required for `Phase 4C-0`**: Local pretrained SLM weights (`RB-01`, needed only in `Phase 4C-2`), CUDA GPUs for 50-step DDPM sampling (`RB-02`, needed for full `Phase 4C-1`/`4C-2` sweeps), full 36-month upstream traffic ZIP archives (`RD-01`), and cosmetic UI/bundle warnings (`RC-04`).
- **Immediate Pre-Start Action**: Human reviews `08-git-checkpoint-preparation.md`, commits the Phase `4B-R` recovery checkpoint to Git, and initiates `Phase 4C-0` starting with Task 1 (deterministic validation-split mask suite + `src/evaluation/metrics.py`).
