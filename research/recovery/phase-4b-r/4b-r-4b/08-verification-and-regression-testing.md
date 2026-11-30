# Phase 4B-R.4B — Verification & Regression Testing Protocol

## 1. Dedicated Phase 4B-R.4B Test Suite (`tests/test_phase4b_r4b_dataset_contract.py`)
Authored comprehensive deterministic unit and production integration coverage across:
1. **Clean Isolated Imports (`1` test)**: Fresh subprocess import of all new `src.dataset.*` and updated `src.preprocessing.*` modules with zero filesystem side effects.
2. **Step B Traffic Consolidation (`8` tests)**: Identical duplicate collapse, weighted partial-hour merge (`observation_count`), excess-count ambiguity diagnostics, disabled-merge failure, missing/invalid count failure, NaN sibling handling, uniqueness validator, empty input handling.
3. **Step C Spatial IDW Normalization (`10` tests)**: Realized-weight normalization for missing links, `NaN` emission (never `0.0`) on missing links, independent speed vs congestion denominators, negative/non-finite weight rejection, duplicate link-hour rejection, `use_local_radius=True` remote `NaN` behavior, empty DataFrame schema, deterministic `(station_id, timestamp)` sort, single-link scale invariance.
4. **Step D Runtime Transforms & Provenance (`3` tests)**: Evidence SHA-256 check (`9898d5ff...`, `36` timestamps / `576` station-hours), overlapping window `/2.0` transform + natural NaN preservation + non-value idempotence `RuntimeError`, local-radius NaN/mask=0 + idempotence `RuntimeError`.
5. **Steps E–K Configs, Spatial Group Index, Subset Normalization (`3` tests)**: Default `'hk-b'` (`11` ch, `m/s` wind speed), `0h` join policy, shuffled station metadata Haversine symmetry, synchronized group reordering + incomplete/split-contamination failures, subset `C=5/11/13` `transform`/`denormalize` roundtrips including `log1p` rainfall.
6. **Step L Synthetic Synchronized Dataset & Firewall (`1` test)**: Shuffled synthetic `v1` package loading `[2, 16, 24, 11]`, sorted station alignment, zero-leakage target firewall, `S02` `/2.0` verification on `hk-c`.
7. **Production Frozen Dataset Integration (`3` tests)**: Live validation against `data/final/CTDI_AirPollution_TrainingDataset_v1.0/` + `configs/`: contract validation (`18,385 / 3,913 / 3,889`), distance matrix parity vs `data/interim/spatial_distance_matrix.npy`, `hk-a`/`hk-b`/`hk-c`/`hk-c-local-mask-v1`/`hk-v1.0-raw` separation, `val` split (`3,913` groups), and alignment across all `12` frozen benchmark scenarios.

---

## 2. Full Verification Matrix
Post-edit verification executes across:
- Python syntax/AST compilation check across all active Python files
- `uv pip check` dependency compatibility check
- Complete pytest regression suite (`tests/test_api_endpoints.py`, `test_context.py`, `test_experimental_dataset.py`, `test_phase4b_r2_stabilization.py`, `test_phase4b_r3_reproducibility.py`, `test_phase4b_r4b_dataset_contract.py`, `test_teammate_consumption.py`)
- Frozen Dataset v1.0 validator (`src/dataset/validate_final_dataset.py`, `15` checks)
- Cryptographic SHA-256 verification (`checksums/SHA256SUMS`, `46` files) & raw inventory verification (`682` files)
- End-to-end usage example smoke check, isolated Vite build verification, and `git status` scope inspection.
