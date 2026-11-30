"""Build and execute hong_kong_scientific_dataset_analysis.ipynb in place."""

from __future__ import annotations

from pathlib import Path
import nbformat as nbf
from nbclient import NotebookClient


ANALYSIS_DIR = Path(__file__).resolve().parent
NB_PATH = ANALYSIS_DIR / "hong_kong_scientific_dataset_analysis.ipynb"


def build_notebook() -> nbf.NotebookNode:
    """Create the Phase 4B-R.4A read-only scientific dataset investigation notebook."""
    nb = nbf.v4.new_notebook()
    cells = []

    def md(src: str):
        cells.append(nbf.v4.new_markdown_cell(src))

    def code(src: str):
        cells.append(nbf.v4.new_code_cell(src))

    md(
        "# Phase 4B-R.4A: Hong Kong Scientific Dataset Investigation, Validation & Decision Support\n"
        "\n"
        "**Project**: CTDI Air Pollution Missing-Data Imputation  \n"
        "**Scope**: Strictly read-only analytical audit of `data/raw/`, `data/interim/`, and Frozen `CTDI_AirPollution_TrainingDataset_v1.0`  \n"
        "**Issues Audited**: `S01`–`S10` (Traffic proxy, `>111 km/h` month-end doubling, Global vs Local IDW, `+1h` Temporal alignment, Wind units & circular direction, `overview.ipynb` double-denormalization, Doc mismatches, Station catalog & `Tap Mun #76`, Window counts & split buffers, `16×16` Spatial distance matrix) and Feature Configurations `A` (5-ch), `B` (11-ch), `C` (13-ch)."
    )

    code(
        "import json\n"
        "from pathlib import Path\n"
        "import numpy as np\n"
        "import pandas as pd\n"
        "from IPython.display import display, Image\n"
        "import sys\n"
        "\n"
        "ANALYSIS_DIR = Path('.').resolve()\n"
        "if (ANALYSIS_DIR / 'scientific_audit_engine.py').exists():\n"
        "    pass\n"
        "elif (ANALYSIS_DIR / 'analysis' / 'scientific_audit_engine.py').exists():\n"
        "    ANALYSIS_DIR = ANALYSIS_DIR / 'analysis'\n"
        "else:\n"
        "    ANALYSIS_DIR = Path('research/recovery/phase-4b-r/4b-r-4a/analysis').resolve()\n"
        "if str(ANALYSIS_DIR) not in sys.path:\n"
        "    sys.path.insert(0, str(ANALYSIS_DIR))\n"
        "\n"
        "import scientific_audit_engine as sae\n"
        "print('Analysis directory:', ANALYSIS_DIR)\n"
        "print('Frozen dataset dir:', sae.FINAL_PKG_DIR)"
    )

    md("## 1. Executive Execution & Verified Baseline")
    code(
        "results = sae.run_all_analyses(save_outputs=True)\n"
        "summary = results['summary']\n"
        "print(json.dumps(summary, indent=2))\n"
        "assert summary['s08_s10_contract']['total_raw_aq_nans'] == 55876\n"
        "assert summary['s08_s10_contract']['spatial_matrix_max_diff'] == 0.0\n"
        "assert summary['s02_traffic_doubling']['unique_split_station_hours'] == 420096"
    )

    md(
        "## 2. Traffic Proxy & Month-End Double-Counting Investigation (`S01`, `S02`, `S03`)\n"
        "- `S01`: Only `6 / 632` links (`0.95%`) have public geolocation; `5 / 16` stations lie `17.2–24.7 km` away (`median` inter-station speed `r = 0.9401`).\n"
        "- `S02`: Exactly `36` unique timestamps (`35` month-end `23:00:00` hours from `2019-01` to `2021-11` plus `2020-09-30 13:00:00`, totaling `576` station-hours) were **doubled (`2.0x`)** because `traffic_hourly_aggregation.py` lacked post-concat `(link_id, hourly_timestamp)` deduplication across monthly archives and `traffic_spatial_mapping.py` summed weights unnormalized. Outside those `36` hours, max unaffected speed is `77.91 km/h` and max congestion is `0.5367`.\n"
        "- `S03`: `idw_weight_local` (`<=10 km`) is computed but unused in projection."
    )
    code(
        "print('--- S01/S03: Station-to-Harbour Link Proximity (16 Stations) ---')\n"
        "display(results['traffic']['prox_df'])\n"
        "print('\\n--- S02: Top 10 of 36 Doubled Timestamps Responsible for >111 km/h & Max Congestion ---')\n"
        "display(results['traffic']['doubled_summary_df'].head(10))\n"
        "display(Image(filename=str(sae.FIGURES_DIR / 'fig01_traffic_network_and_idw_coverage.png')))\n"
        "display(Image(filename=str(sae.FIGURES_DIR / 'fig02_traffic_interstation_redundancy_and_anomalies.png')))"
    )

    md(
        "## 3. Temporal Alignment Investigation (`S04`)\n"
        "- `HKEPD AQ`: Raw `HOUR 1..24` shifted by `-1` -> interval-START (`00:00` = `[00:00, 01:00)`).\n"
        "- `TD Speedmap Traffic`: `traffic_hourly_aggregation.py` floors `HH:MM:SS` -> interval-START (`00:00` = `[00:00, 01:00)`).\n"
        "- `Open-Meteo ERA5 Meteorology`: 5 instantaneous state variables (`T`, `RH`, `P`, `ws`, `wd`) are instantaneous at timestamp `t` (with `00 UTC = 08:00 HKT` & `12 UTC = 20:00 HKT` assimilation cycles), while `rainfall` is preceding-hour accumulation `[t-1h, t]` (confirmed by `01 UTC = 09:00 HKT` & `13 UTC = 21:00 HKT` spin-up jumps and daily HKO agreement)."
    )
    code(
        "print('--- S04: HKO Daily Reference Comparison (-1h, 0h, +1h) ---')\n"
        "display(results['temporal']['hko_comp_df'])\n"
        "print('\\n--- S04: Hourly Level & First-Difference Lag Correlations ---')\n"
        "display(results['temporal']['lags_df'])\n"
        "display(Image(filename=str(sae.FIGURES_DIR / 'fig03_temporal_alignment_and_era5_fingerprints.png')))"
    )

    md(
        "## 4. Physical Units, Circular Wind Defect & `overview.ipynb` Bug (`S05`, `S06`)"
    )
    code(
        "print('--- S05 Circular Wind Audit across 294,160 Training Windows ---')\n"
        "print(json.dumps(summary['s05_wind_circular'], indent=2))\n"
        "print('\\n--- S06 overview.ipynb Double-Denormalization Verification (seed=42, N=10,000) ---')\n"
        "display(results['units']['overview_df'])\n"
        "display(Image(filename=str(sae.FIGURES_DIR / 'fig04_wind_direction_and_overview_bug.png')))"
    )

    md(
        "## 5. Station Network, Spatial Matrix & Split Contracts (`S07`–`S10`)"
    )
    code(
        "print('--- S08 Station Inventory & Exact 55,876 Natural Pollutant NaNs ---')\n"
        "display(results['contract']['station_table_df'])\n"
        "print('\\n--- S09 Chronological Split & Purge Buffer Verification (Sum = 420,496) ---')\n"
        "display(results['contract']['split_bounds_df'])\n"
        "print('Unsorted metadata station_id order:', results['contract']['st_pkg_order'])\n"
        "print('Sorted NPZ/distance matrix order :', results['contract']['st_sorted_order'])\n"
        "display(Image(filename=str(sae.FIGURES_DIR / 'fig05_station_missingness_and_distance_matrix.png')))"
    )

    md(
        "## 6. Feature Configurations A / B / C Comparison"
    )
    code(
        "print('--- Config A (5ch) / B (11ch) / C (13ch) Train Normalization Impact ---')\n"
        "display(results['contract']['config_norm_df'])\n"
        "display(Image(filename=str(sae.FIGURES_DIR / 'fig06_multimodal_correlation_and_config_abc.png')))"
    )

    nb["cells"] = cells
    nb["metadata"]["kernelspec"] = {
        "display_name": "Python 3 (CTDI .venv)",
        "language": "python",
        "name": "python3",
    }
    return nb


def main() -> None:
    nb = build_notebook()
    NB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(NB_PATH, "w", encoding="utf-8") as f:
        nbf.write(nb, f)

    client = NotebookClient(
        nb,
        timeout=300,
        kernel_name="python3",
        resources={"metadata": {"path": str(NB_PATH.parent)}},
    )
    client.execute()
    with open(NB_PATH, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    print(f"Successfully executed notebook and saved outputs to: {NB_PATH}")


if __name__ == "__main__":
    main()
