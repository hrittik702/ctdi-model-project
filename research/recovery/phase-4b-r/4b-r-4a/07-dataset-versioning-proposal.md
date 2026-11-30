# 07 — Dataset Versioning & Remediation Proposal (`v1.0` vs `v1.1`)

## 1. The Core Versioning Dilemma

`CTDI_AirPollution_TrainingDataset_v1.0` (`46` SHA-256 files, `15/15` validator checks, `418,992` windows) carries an explicit immutability guarantee (`SHA256SUMS`, `DATASET_CARD.md`, `tests/test_teammate_consumption.py`). Meanwhile, Phase 4B-R.4A uncovered **two physical defects on disk** in `v1.0` plus **two packaging defects**:
1. **`S02` Traffic Month-End Doubling**: `36` timestamps (`576` station-hours, `0.1379%` of valid traffic hours) were `2.0x` summed in channels `11..12`, inflating `traffic_speed` to `154.54 km/h`, `traffic_congestion` to `0.8351`, and raw `normalization_stats.json` std from `5.2141` to `5.7545`.
2. **`S01`/`S03` Traffic Proxy (`6/632` links, global IDW)**: `5` remote stations (`>10 km`) carry downtown harbour tunnel traffic (`r = 0.88–0.94` with urban stations).
3. **`S06` Broken `overview.ipynb`** packaged inside `v1.0` (performs double-denormalization).
4. **`S10` Missing `spatial_distance_matrix.npy` + unsorted `station_metadata.csv`** inside `v1.0/metadata/`.

*(Crucially: Channels `0..10`, `M_natural`, `M_target`, timestamps, and `+0h` alignment are all scientifically sound and need ZERO numerical changes on disk.)*

---

## 2. Versioning Options Evaluated

| Attribute | Option A: Keep Frozen `v1.0` Immutable + Canonical Runtime Layer *(Recommended Near-Term)* | Option B: Materialize Patched `v1.1` Package From Frozen `v1.0` + Interim (`data/final/...v1.1/`) | Option C: Full Upstream Rebuild `v1.1` from Raw XMLs |
| --- | --- | --- | --- |
| **Preserves `v1.0` `46/46` `SHA256SUMS`?** | **YES (`100%` intact)** | Coexists as new `v1.1` sibling (does not overwrite `v1.0`) | New `v1.1` sibling |
| **Fixes `S02` (`>111 km/h`, `0.8351` cong) cleanly?** | **YES — deterministic `/2.0` transform on exact `36` timestamps in `src/dataset/` loader + clean `Config B`/`C` stats** | **YES — baked permanently into `.npz/.parquet` tensors** | **YES — fixed in upstream scripts** |
| **Offline Feasibility Today?** | **`100%` Offline (`0` blockers)** | `99.64%` Offline (`v1.0` splits), except `1,504` purged buffer rows in `aligned_hourly_station_data.parquet` lack `48` buffer traffic hours unless downloaded | **BLOCKED** externally (`774,686` remote XMLs + missing `626` road link coords) |
| **Solves `S06` `overview.ipynb` & `S10` `spatial_distance_matrix.npy`?** | Loader helper supplies `16x16` matrix in `[66..83]` order; errata warn readers of `v1.0` `overview.ipynb` | Can bundle `spatial_distance_matrix.npy`, sorted `station_metadata.csv`, and fixed `overview.ipynb` directly inside `v1.1` | Full clean release |
| **Solves `S01` (`626/632` links)?** | Handled via Config B (`11ch`) vs Config C (`13ch`) ablation | Still limited to `6` links unless external coordinates acquired | Still limited to `6` links unless external coordinates acquired |
| **Risk of Breaking Existing `v1.0` Tests / Parity?** | **ZERO breakage** (`85/85` existing tests remain valid) | Duplicates `~121 MB` package & requires updating test/API fixture targets or dual-version support | High rebuild effort + blocked |

---

## 3. Recommended Versioning Strategy

1. **Immediate Decision (Phase 4B-R.4B -> Phase 4C Entry)**: **Adopt Option A (Keep `CTDI_AirPollution_TrainingDataset_v1.0` 100% Frozen & Bit-for-Bit Intact) + Implement Deterministic Scientific Runtime Layer in `src/dataset/`**.
   - Rationale:
     - **Channels `0..10` and all `12` test benchmark masks (`M_target`) require ZERO binary changes.**
     - **`S02` affects only `36` known timestamps (`0.1379%` valid traffic hours) by exact factor `2.0x`**, so deterministic runtime repair (`clean_doubled_traffic=True`) and `FeatureNormalizer` stats recomputed cleanly over `S02`-repaired training hours yield **identical downstream tensors** in PyTorch without breaking `46/46` SHA-256 verification or duplicating `121 MB` binaries.
     - **`S01`/`S03` cannot be resolved by regenerating `v1.1` offline**, so **Config B (`11` ch AQ+Met) vs Config C (`13` ch S02-cleaned) ablation** cleanly tests traffic utility at runtime.
     - **`S10` (`spatial_distance_matrix.npy` & `[66..83]` ordering)** is solved deterministically by bundling a validated `load_spatial_distance_matrix()` + synchronized `[B, 16, 24, C]` dataset collator in `src/dataset/` (`0.0` Haversine diff vs `data/interim/spatial_distance_matrix.npy`), while patching upstream `traffic_hourly_aggregation.py` and `traffic_spatial_mapping.py` in source code for future pipeline runs.
2. **Deferred Criterion for Future `CTDI_AirPollution_TrainingDataset_v1.1`**:
   - Cut a full `v1.1` physical release **only if** external Transport Department JTIS road-link coordinates (`626` links) and/or 36-month archival extraction are completed, OR once external publication distribution warrants bundling sorted `station_metadata.csv`, `spatial_distance_matrix.npy`, pre-cleaned `traffic_*`, and corrected `overview.ipynb` into a standalone release.
3. **Zero Silent Drift Guardrail**: Any experiment run on `v1.0` **must** log explicitly in experiment configs/results whether `s02_clean_traffic=True`, `feature_config={A_5ch, B_11ch, C_13ch}`, and `s03_mask_remote_traffic={False, True}` were enabled.
