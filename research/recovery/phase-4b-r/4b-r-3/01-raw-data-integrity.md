# Phase 4B-R.3 — Raw Hong Kong Dataset Integrity & 682 vs. 683 Forensic Audit

## 1. Complete Current `data/raw/` Inventory

Inspection of `data/raw/` on `2026-11-29` found exactly **`682` regular files** across `5` top-level locations and `22` subdirectories (zero empty data files beyond `4` intentional `.gitkeep` placeholders):

| Domain / Path | File Count | Key Authoritative Artifacts | Observed Integrity & Coverage |
| --- | :---: | --- | --- |
| `_root` (`data/raw/`) | `1` | `source_manifest.json` (`8,858` B) | Valid JSON recording URLs & SHA-256 digests |
| `air_quality/` | `5` | `epd_air_quality_2019_2021_hourly.csv` (`27,136,881` B), `air_quality_missingness_summary.csv`, `generate.ipynb`, `.ipynb_checkpoints/generate-checkpoint.ipynb`, `.gitkeep` | `420,864` rows x `10` cols; `16` CTDI stations (`[66..83]`, #84/#85 excluded); `2019-01-01 00:00`..`2021-12-31 23:00`; SHA-256 `f2b1b46a9c8e...` exact match |
| `meteorology/` | `25` | `hourly_meteorology_16stations_2019_2021.csv` (`25,460,811` B), `by_station/` (`16` CSVs), `hko_daily_reference/` (`6` CSVs), `explore_meteorology.ipynb`, `.gitkeep` | `420,864` rows x `9` cols (`0` NaNs); ERA5 surface reanalysis with `rainfall` (`mm`) and `wind_speed` (`m/s`); SHA-256 `e2e7849675a6...` exact match |
| `station_metadata/` | `5` | `air_quality_stations.csv` (`1,563` B), `weather_stations.csv` (`6,006` B), `traffic_detectors.csv` (`9,547` B), `explore_stations.ipynb`, `.gitkeep` | `18` AQ stations (`16` `in_ctdi_study=True` + #84 Southern, #85 North `False`); all SHA-256s match |
| `traffic/` | `646` | `traffic-speed-info.csv` (`6` georeferenced harbour links, `1,804` B), `speedmap.xsd` (`1,877` B), `samples/` (`4` XMLs + `3` City Dashboard CSVs), `spatial/` (`2` KMZ), `ATC_TRAFFIC_DATA/Index_20260204.xlsx`, `atc_2019_2021/` (`629` XLS/XML/XSD), `source_manifest.json`, `.gitkeep` | Active XML snapshots (`607`/`590`/`608`/`608` links) & schema match `source_manifest.json` SHA-256 bit-for-bit |
| **Total Verified** | **`682`** | Verified against `git ls-tree -r --name-only HEAD -- data/raw` (`682 == 682`, zero delta) | **`0` empty data files, `0` unreadable files** |

### Raw Missingness & Domain Checks Verified Directly

- **Air quality (`epd_air_quality_2019_2021_hourly.csv`)**: Exact criteria pollutant NaNs: `pm25=10,657`, `pm10=11,395`, `no2=11,651`, `so2=11,056`, `o3=11,117` (sum = **`55,876`**).
- **Meteorology (`hourly_meteorology_16stations_2019_2021.csv`)**: `0` NaNs across `420,864` rows; `wind_speed` native `m/s`; `rainfall` `mm` (never visibility).
- **Speedmap bulk XML archive**: Only `4` representative XML snapshots reside locally; the complete `774,686`-snapshot 36-month corpus lives externally at DATA.GOV.HK (`https://app.data.gov.hk/v1/historical-archive/get-file`).

## 2. Exact Forensic Resolution of the `682` vs. `683` Discrepancy

| Timeline Checkpoint | Tracked Files (`git ls-tree`) | Reported Disk Files | Explanation Verified |
| --- | :---: | :---: | --- |
| `36ad0b2` (`2026-09-13 11:27`) | `673` | — | Initial raw commit + gitignored `ATC_TRAFFIC_DATA.zip` (`*.zip` rule in `.gitignore`) |
| `Raw Data Integrity Manifest.md` (`2026-09-13 23:05`) | `673` | `678` | `673` tracked + `3` 2020/2021 XML samples + `speedmap.xsd` + **`1` gitignored `ATC_TRAFFIC_DATA.zip`** = `678` |
| `1f53ec7` (`2026-09-17 06:08`) -> `213a961` (`2026-09-19`) | `682` | **`683`** | Committed those `4` traffic files + `5` notebooks (`673 + 9 = 682` tracked) + **`1` local gitignored `ATC_TRAFFIC_DATA.zip`** = `683` (`Phase 1.1`, `Phase 2`, `Phase 3`) |
| `5792172` (`2026-09-19 22:42`) | `684` | (`683` at `23:17`) | Briefly committed `Untitled.ipynb` + `Untitled-checkpoint.ipynb` (`682 + 2 = 684`) |
| `4e6a72d` (`2026-09-20 00:54`) & Clean Clone (`HEAD 4125eaca`) | **`682`** | **`682`** | Deleted `Untitled*` scratch files back to `682` tracked files; fresh clone excludes gitignored **`ATC_TRAFFIC_DATA.zip`** -> **`682`** on disk |

### Identity of the Missing Local 683rd File

- **Missing local artifact**: `data/raw/traffic/ATC_TRAFFIC_DATA.zip` (`33,710,902` bytes, SHA-256 `b2738720b17f47946cdebae2291bcb56eb0078a2603f412de13b328accfd84f7`), recorded in [`data/raw/traffic/source_manifest.json`](../../../../data/raw/traffic/source_manifest.json#L84-L102) and [`Dataset Provenance & Specifications.md`](../../../Dataset/Dataset%20Provenance%20&%20Specifications.md#L275).
- **Why omitted from Git**: `.gitignore` line `*.zip` has excluded ZIP archives since the earliest commits.
- **Scientific impact**: **Zero.** The Annual Traffic Census archive was formally **`[REJECTED]`** in [`Decision D02`](../../../Decisions/Dataset%20Decisions.md#L39-L70) and [`Raw Data Availability & Verification.md`](../../../Reports/Raw%20Data%20Availability%20&%20Verification.md#L120), never read by any preprocessing script or Frozen Dataset v1.0, and its extracted spreadsheets (`629` files under `atc_2019_2021/` + `Index_20260204.xlsx`) *are* tracked in Git.
- **Classification**: **Outcome B (Obsolete non-portable local archive) + Outcome C (`*.zip` excluded by `.gitignore`, included in local `rglob("*")`)**. Zero CTDI research raw files were lost.

## 3. Resolution Applied

Replaced brittle `== 683` file-count assertions in [`src/dataset/validate_final_dataset.py`](../../../../src/dataset/validate_final_dataset.py#L319-L343) and [`tests/test_experimental_dataset.py`](../../../../tests/test_experimental_dataset.py#L179-L199) with shared manifest-backed SHA-256 verification [`verify_raw_manifest()`](../../../../src/preprocessing/build_provenance.py#L44-L93) across the `682` tracked raw files and `data/raw/source_manifest.json`, explicitly documenting the recovered `682` inventory separately from the historical local `683`-file count.
