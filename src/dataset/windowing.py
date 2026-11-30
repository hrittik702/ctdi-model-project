"""Windowing orchestration entry point delegating to canonical Phase 3 logic.

Delegates without duplicating scientific windowing algorithms to
`src/preprocessing/build_windows.py`.
"""

from pathlib import Path
from typing import Any, Dict, Optional, Union
import pandas as pd


REQUIRED_ALIGNED_COLUMNS = (
    "station_id",
    "station_name",
    "timestamp",
    "pm25",
    "pm10",
    "no2",
    "so2",
    "o3",
    "pressure",
    "relative_humidity",
    "temperature",
    "rainfall",
    "wind_direction",
    "wind_speed",
    "traffic_speed",
    "traffic_congestion",
)


def create_sliding_windows(
    aligned_parquet_path: Optional[Union[str, Path]] = None,
    output_dir: Optional[Union[str, Path]] = None,
    df_aligned: Optional[pd.DataFrame] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Build canonical 24-hour sliding windows by delegating to `src.preprocessing.build_windows`.

    Args:
        aligned_parquet_path: Path to Phase 2 aligned hourly Parquet file.
        output_dir: Destination directory for windowing outputs (`24h_windows.parquet`, etc.).
        df_aligned: Optional pre-loaded aligned DataFrame (takes precedence for dry validation).
        dry_run: If True, verify inputs and return execution metadata without writing files.

    Returns:
        Summary dictionary produced by `construct_windows_and_masks` or dry-run plan metadata.
    """
    from src.preprocessing import build_windows

    if df_aligned is None and aligned_parquet_path is None:
        raise ValueError(
            "Must provide either aligned_parquet_path or df_aligned to create_sliding_windows()."
        )

    resolved_out = Path(output_dir) if output_dir is not None else build_windows.OUT_DIR
    resolved_in = Path(aligned_parquet_path) if aligned_parquet_path is not None else None

    if resolved_in is not None and not resolved_in.exists():
        raise FileNotFoundError(f"Aligned hourly dataset not found: {resolved_in}")

    if dry_run:
        if df_aligned is not None:
            missing_cols = [c for c in REQUIRED_ALIGNED_COLUMNS if c not in df_aligned.columns]
            if missing_cols:
                raise ValueError(f"Aligned DataFrame missing required columns: {missing_cols}")
        return {
            "status": "DRY_RUN_READY",
            "input_path": str(resolved_in) if resolved_in is not None else "<in-memory>",
            "output_dir": str(resolved_out),
            "window_length": build_windows.WINDOW_LENGTH,
            "window_stride": build_windows.WINDOW_STRIDE,
            "expected_total_windows": build_windows.EXPECTED_TOTAL_WINDOWS,
        }

    if df_aligned is None:
        return build_windows.run_phase_3(input_path=resolved_in, output_dir=resolved_out)

    build_windows.validate_input_dataset(df_aligned)
    build_windows.audit_natural_missingness(df_aligned)
    return build_windows.construct_windows_and_masks(df_aligned, output_dir=resolved_out)
