# Phase 4B-R.4A — Hong Kong Scientific Dataset Investigation & Decision Preparation

**Phase**: `Phase 4B-R.4A` (Analytical Investigation & Decision Preparation ONLY)<br>
**Project**: CTDI Air Pollution Missing-Data Imputation (Hong Kong Focus)<br>
**Status**: **COMPLETE — Ready for Decision Review & Phase 4B-R.4B Authorization**<br>
**Repository Baseline**: `main` @ `4125eaca2151117cd400a005a88f2d6917b12f38` (read-only against `data/`, `src/`, `tests/`, `api.py`, `frontend/`)

---

## Navigation Index

| Artifact | Purpose & Coverage |
| --- | --- |
| [00-executive-summary.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/00-executive-summary.md) | Executive synthesis, root-cause highlights across `S01`–`S10`, dataset versioning verdict (`v1.0` + runtime hygiene vs `v1.1`), Configs `A`/`B`/`C`, and R.4B readiness |
| [01-traffic-scientific-investigation.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/01-traffic-scientific-investigation.md) | Deep forensics on **`S01`** (`6/632` harbour links, `INTERSECTION.kmz` check, inter-station correlation), **`S02`** (`36` month-archive doubled hours, `>111 km/h`, congestion ceiling `0.8351`), and **`S03`** (global vs local `10 km` IDW) |
| [02-temporal-alignment-investigation.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/02-temporal-alignment-investigation.md) | Empirical proof on **`S04`** (`+1h` shift vs `0h` across HKEPD, TD Speedmap, Open-Meteo ERA5 instantaneous vs precipitation spin-up, HKO daily comparison, lag delta correlations, boundary leakage) |
| [03-feature-schema-and-units.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/03-feature-schema-and-units.md) | Forensics on **`S05`** (`wind_speed` `m/s` vs `km/h` + circular wind bug across `294,160` windows), **`S06`** (`overview.ipynb` double-denormalization), and **`S07`** (complete file+line erratum catalog) |
| [04-station-and-spatial-contract.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/04-station-and-spatial-contract.md) | Forensics on **`S08`** (`16+2` stations, Tap Mun `#76` vs North `#85`), **`S09`** (`420,496` vs `419,496`, `55,876` vs `1,335,723`, purge buffers), and **`S10`** (`16x16` matrix ordering `[66..83]` vs unsorted `station_metadata.csv`) |
| [05-eda-and-dataset-statistics.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/05-eda-and-dataset-statistics.md) | Full unique station-hour (`420,096` / `420,864`) EDA, missingness structure, rainfall zero-inflation (`68.16%`), station profiles, and benchmark mask coverage |
| [06-feature-configuration-study.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/06-feature-configuration-study.md) | Quantitative comparison of **Config A** (5-ch pollutants), **Config B** (11-ch AQ+Met), and **Config C** (13-ch AQ+Met+Traffic, raw vs `S02`/`S03` repaired) + normalization impacts |
| [07-dataset-versioning-proposal.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/07-dataset-versioning-proposal.md) | Formal evaluation of keeping Frozen `v1.0` immutable with runtime wrappers + doc errata vs cutting `v1.1` (and when a full `v1.1` rebuild is justified) |
| [08-research-decision-matrix.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/08-research-decision-matrix.md) | Authoritative **`S01`–`S10`** Research Decision Matrix specifying options, impacts, invalidation checks, recommended resolution, owner, and pre-4C timing |
| [09-phase-4b-r-4b-implementation-plan.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/09-phase-4b-r-4b-implementation-plan.md) | Complete review of Phase 4B-R.3 tests (`Section 20`), codebase context/API bugs, prioritized Phase 4B-R.4B execution plan, and verification checklist |
| [10-integrity-and-handoff.md](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/10-integrity-and-handoff.md) | Final immutability verification (`46/46` SHA256SUMS, `15/15` validator, `85/85` pytest, `143` uv packages, `682` raw files) and Phase 4B-R.4B authorization boundaries |

---

## Reproducible Analytical Artifacts (`analysis/`)

- **Analytical Engine**: [scientific_audit_engine.py](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/scientific_audit_engine.py)
- **Executed Notebook**: [hong_kong_scientific_dataset_analysis.ipynb](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/hong_kong_scientific_dataset_analysis.ipynb)
- **Machine-Readable Outputs**: [audit_results.json](file:///home/hrittik702/Desktop/ctdi-model-project/research/recovery/phase-4b-r/4b-r-4a/analysis/audit_results.json) + `10` summary CSV tables (`s01_s03_*`, `s02_*`, `s04_*`, `s06_*`, `s08_*`, `s09_*`, `config_*`)
- **Figures (`analysis/figures/`)**: `fig01` through `fig06` (PNG, `150` DPI)
