"""Spatial metadata, distance matrix contract, and synchronized station-group indexing (D09).

Implements Steps H and I cleanly without assuming station_metadata.csv row order matches
tensor blocks or assuming contiguous integer station IDs across [66..83].
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FROZEN_PACKAGE_DIR = PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0"
DEFAULT_STATION_METADATA_CSV = FROZEN_PACKAGE_DIR / "metadata" / "station_metadata.csv"
DEFAULT_INTERIM_DISTANCE_MATRIX = PROJECT_ROOT / "data" / "interim" / "spatial_distance_matrix.npy"
DEFAULT_SPATIAL_CONTRACT_PATH = PROJECT_ROOT / "configs" / "hk_spatial_contract_v1.json"

SPATIAL_CONTRACT_VERSION = "1.0.0"
SPATIAL_INDEX_VERSION = "1.0.0"
EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle Haversine distance in kilometers using Earth mean radius 6371.0 km."""
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    return float(EARTH_RADIUS_KM * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)))


def compute_haversine_distance_matrix(
    station_df: pd.DataFrame,
    ordered_station_ids: Optional[Sequence[int]] = None,
) -> Tuple[np.ndarray, List[int]]:
    """Compute symmetric (S, S) float32 Haversine matrix aligned to sorted or explicit station_ids."""
    if station_df["station_id"].duplicated().any():
        dups = station_df.loc[station_df["station_id"].duplicated(), "station_id"].tolist()
        raise ValueError(f"Duplicate station_id values in metadata: {dups}")

    df = station_df.copy()
    df["station_id"] = df["station_id"].astype(int)
    if ordered_station_ids is None:
        df = df.sort_values("station_id").reset_index(drop=True)
        resolved_ids = df["station_id"].tolist()
    else:
        target_ids = [int(x) for x in ordered_station_ids]
        if len(set(target_ids)) != len(target_ids):
            raise ValueError("Duplicate entries in ordered_station_ids.")
        available = set(df["station_id"].tolist())
        if set(target_ids) != available:
            missing = sorted(available - set(target_ids))
            extra = sorted(set(target_ids) - available)
            raise ValueError(f"Station ID mismatch vs metadata: missing={missing}, unexpected={extra}")
        df = df.set_index("station_id").loc[target_ids].reset_index()
        resolved_ids = target_ids

    n = len(resolved_ids)
    lats = df["latitude"].to_numpy(dtype=np.float64)
    lons = df["longitude"].to_numpy(dtype=np.float64)
    mat = np.zeros((n, n), dtype=np.float32)
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine_km(lats[i], lons[i], lats[j], lons[j])
            mat[i, j] = np.float32(d)
            mat[j, i] = np.float32(d)
    return mat, resolved_ids


def validate_distance_matrix(
    distance_matrix: np.ndarray,
    expected_num_stations: int = 16,
    *,
    reference_matrix: Optional[np.ndarray] = None,
    atol: float = 1e-5,
) -> Dict[str, Any]:
    """Validate distance matrix shape, finiteness, zero diagonal, symmetry, and optional parity."""
    arr = np.asarray(distance_matrix)
    if arr.shape != (expected_num_stations, expected_num_stations):
        raise ValueError(f"Expected matrix shape {(expected_num_stations, expected_num_stations)}, got {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("Distance matrix contains non-finite values.")
    if np.any(arr < 0.0):
        raise ValueError("Distance matrix contains negative entries.")
    if not np.allclose(np.diag(arr), 0.0, atol=1e-6):
        raise ValueError("Distance matrix diagonal is not zero.")
    sym_err = float(np.max(np.abs(arr - arr.T)))
    if sym_err > 1e-5:
        raise ValueError(f"Distance matrix is asymmetric (max diff {sym_err}).")

    ref_diff = None
    if reference_matrix is not None:
        ref = np.asarray(reference_matrix)
        if ref.shape != arr.shape:
            raise ValueError(f"Reference matrix shape mismatch: {ref.shape} vs {arr.shape}")
        ref_diff = float(np.max(np.abs(arr - ref)))
        if ref_diff > atol:
            raise ValueError(f"Distance matrix diverges from reference matrix by {ref_diff} > {atol}")

    off_diag = arr[~np.eye(expected_num_stations, dtype=bool)]
    return {
        "shape": list(arr.shape),
        "dtype": str(arr.dtype),
        "min_nonzero_km": round(float(off_diag.min()), 4),
        "max_km": round(float(arr.max()), 4),
        "mean_pairwise_km": round(float(off_diag.mean()), 4),
        "symmetry_max_diff": sym_err,
        "reference_max_abs_diff": ref_diff,
        "matrix_sha256": hashlib.sha256(arr.astype(np.float32).tobytes()).hexdigest(),
    }


@dataclass(frozen=True)
class HongKongSpatialContract:
    """Validated canonical 16-station spatial ordering, coordinates, and distance matrix."""

    contract_version: str
    source_dataset_version: str
    station_ids: Tuple[int, ...]
    station_codes: Tuple[str, ...]
    station_names: Tuple[str, ...]
    station_types: Tuple[str, ...]
    latitudes: Tuple[float, ...]
    longitudes: Tuple[float, ...]
    distance_matrix: np.ndarray
    distance_units: str
    distance_method: str
    coordinate_source: str
    matrix_sha256: str

    def get_distance_matrix(self, station_order: Optional[Sequence[int]] = None) -> np.ndarray:
        """Return (16, 16) float32 distance matrix ordered monotonically or in explicit requested order."""
        if station_order is None or tuple(int(s) for s in station_order) == self.station_ids:
            return self.distance_matrix.copy()

        requested = [int(s) for s in station_order]
        if len(set(requested)) != len(requested):
            raise ValueError("Requested station_order contains duplicate station_ids.")
        id_to_idx = {sid: idx for idx, sid in enumerate(self.station_ids)}
        if set(requested) != set(id_to_idx.keys()):
            missing = sorted(set(id_to_idx.keys()) - set(requested))
            extra = sorted(set(requested) - set(id_to_idx.keys()))
            raise ValueError(f"Requested station_order mismatch: missing={missing}, unexpected={extra}")
        perm = [id_to_idx[sid] for sid in requested]
        return self.distance_matrix[np.ix_(perm, perm)].copy()

    def to_metadata_dict(self) -> Dict[str, Any]:
        """Serialize contract and rounded matrix into JSON-compatible spatial artifact."""
        return {
            "contract_version": self.contract_version,
            "source_dataset_version": self.source_dataset_version,
            "station_count": len(self.station_ids),
            "canonical_station_order_note": (
                "Sorted ascending by official station_id; differs from unsorted station_metadata.csv physical row order."
            ),
            "station_ids": list(self.station_ids),
            "station_codes": list(self.station_codes),
            "station_names": list(self.station_names),
            "station_types": list(self.station_types),
            "latitudes": list(self.latitudes),
            "longitudes": list(self.longitudes),
            "distance_method": self.distance_method,
            "distance_units": self.distance_units,
            "coordinate_source": self.coordinate_source,
            "matrix_shape": list(self.distance_matrix.shape),
            "matrix_dtype": str(self.distance_matrix.dtype),
            "matrix_sha256": self.matrix_sha256,
            "distance_matrix_km": [[float(x) for x in row] for row in self.distance_matrix],
        }

    @classmethod
    def from_json(cls, filepath: Path) -> "HongKongSpatialContract":
        """Load and validate a persisted `hk_spatial_contract_v1.json` artifact."""
        p = Path(filepath)
        if not p.exists():
            raise FileNotFoundError(f"Spatial contract JSON not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        dmat = np.asarray(data["distance_matrix_km"], dtype=np.float32)
        station_ids = tuple(int(s) for s in data["station_ids"])
        stats = validate_distance_matrix(dmat, expected_num_stations=len(station_ids))
        if stats["matrix_sha256"] != data["matrix_sha256"]:
            raise ValueError(
                f"Spatial distance matrix checksum mismatch in {p}: "
                f"{stats['matrix_sha256']} != {data['matrix_sha256']}"
            )
        return cls(
            contract_version=str(data["contract_version"]),
            source_dataset_version=str(data["source_dataset_version"]),
            station_ids=station_ids,
            station_codes=tuple(str(x) for x in data["station_codes"]),
            station_names=tuple(str(x) for x in data["station_names"]),
            station_types=tuple(str(x) for x in data["station_types"]),
            latitudes=tuple(float(x) for x in data["latitudes"]),
            longitudes=tuple(float(x) for x in data["longitudes"]),
            distance_matrix=dmat,
            distance_units=str(data["distance_units"]),
            distance_method=str(data["distance_method"]),
            coordinate_source=str(data["coordinate_source"]),
            matrix_sha256=stats["matrix_sha256"],
        )


def build_spatial_contract(
    *,
    station_metadata_path: Optional[Path] = None,
    interim_matrix_path: Optional[Path] = None,
    output_json_path: Optional[Path] = None,
) -> HongKongSpatialContract:
    """Build, cross-validate, and optionally persist the versioned spatial metadata contract."""
    meta_path = Path(station_metadata_path) if station_metadata_path is not None else DEFAULT_STATION_METADATA_CSV
    if not meta_path.exists():
        raise FileNotFoundError(f"Station metadata CSV not found: {meta_path}")

    df_raw = pd.read_csv(meta_path)
    if "in_ctdi_study" in df_raw.columns:
        df_raw = df_raw[df_raw["in_ctdi_study"].astype(str).str.lower() == "true"].copy()
    if len(df_raw) != 16:
        raise ValueError(f"Expected 16 active stations in {meta_path}, found {len(df_raw)}")

    df_sorted = df_raw.sort_values("station_id").reset_index(drop=True)
    dmat, sorted_ids = compute_haversine_distance_matrix(df_sorted)

    ref_mat = None
    ref_path = Path(interim_matrix_path) if interim_matrix_path is not None else DEFAULT_INTERIM_DISTANCE_MATRIX
    if ref_path.exists():
        ref_mat = np.load(ref_path)

    stats = validate_distance_matrix(dmat, expected_num_stations=len(sorted_ids), reference_matrix=ref_mat, atol=1e-4)

    name_col = "display_name" if "display_name" in df_sorted.columns else "station_name"
    contract = HongKongSpatialContract(
        contract_version=SPATIAL_CONTRACT_VERSION,
        source_dataset_version="1.0.0",
        station_ids=tuple(int(x) for x in sorted_ids),
        station_codes=tuple(str(x) for x in df_sorted["station_code"].tolist()),
        station_names=tuple(str(x) for x in df_sorted[name_col].tolist()),
        station_types=tuple(str(x) for x in df_sorted["station_type"].tolist()),
        latitudes=tuple(float(x) for x in df_sorted["latitude"].tolist()),
        longitudes=tuple(float(x) for x in df_sorted["longitude"].tolist()),
        distance_matrix=dmat,
        distance_units="km",
        distance_method="Great-Circle Haversine (WGS-84 mean radius 6371.0 km)",
        coordinate_source="CTDI_AirPollution_TrainingDataset_v1.0/metadata/station_metadata.csv (sorted ascending station_id)",
        matrix_sha256=stats["matrix_sha256"],
    )

    if output_json_path is not None:
        out = Path(output_json_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(contract.to_metadata_dict(), indent=2) + "\n", encoding="utf-8")
    return contract


def build_synchronized_group_index(
    window_metadata_df: pd.DataFrame,
    window_ids: Sequence[int],
    station_ids: Sequence[int],
    *,
    split_name: str,
    canonical_station_ids: Sequence[int],
) -> Dict[str, Any]:
    """Construct verified `[N_groups, S]` row index array mapping split rows into synchronized groups.

    Groups strictly on `(split, start_timestamp)` and aligns rows strictly to `canonical_station_ids`
    irrespective of physical row storage order. Fails loudly on duplicate, missing, or cross-split stations.
    """
    canon_ids = [int(s) for s in canonical_station_ids]
    n_expected_stations = len(canon_ids)
    canon_set = set(canon_ids)
    if len(canon_set) != n_expected_stations:
        raise ValueError("canonical_station_ids must be unique.")

    w_arr = np.asarray(window_ids, dtype=np.int64)
    s_arr = np.asarray(station_ids, dtype=np.int64)
    if len(w_arr) != len(s_arr):
        raise ValueError("window_ids and station_ids length mismatch.")

    # Align window metadata strictly onto the exact row order of this split tensor
    meta_idx = window_metadata_df.set_index("window_id")
    if meta_idx.index.duplicated().any():
        raise ValueError("window_metadata contains duplicate window_id values.")

    try:
        meta_aligned = meta_idx.loc[w_arr]
    except KeyError as exc:
        raise ValueError(f"window_id entries missing from window_metadata: {exc}") from exc

    if not np.array_equal(meta_aligned["station_id"].to_numpy(dtype=np.int64), s_arr):
        raise ValueError("Station IDs in split tensor do not match window_metadata for same window_id.")

    # Check split purity before grouping
    expected_split_label = "val" if split_name == "validation" else split_name
    actual_splits = set(meta_aligned["temporal_split"].astype(str).unique().tolist())
    if actual_splits != {expected_split_label}:
        raise ValueError(
            f"Split contamination detected while indexing '{split_name}': found splits {sorted(actual_splits)}"
        )

    df_rows = pd.DataFrame({
        "row_pos": np.arange(len(w_arr), dtype=np.int32),
        "window_id": w_arr,
        "station_id": s_arr,
        "start_timestamp": pd.to_datetime(meta_aligned["start_timestamp"].values),
        "end_timestamp": pd.to_datetime(meta_aligned["end_timestamp"].values),
    })

    station_rank = {sid: idx for idx, sid in enumerate(canon_ids)}
    df_rows["station_rank"] = df_rows["station_id"].map(station_rank)
    if df_rows["station_rank"].isna().any():
        unknown = sorted(set(s_arr.tolist()) - canon_set)
        raise ValueError(f"Unexpected station_id(s) {unknown} absent from spatial contract.")

    group_rows_list: List[np.ndarray] = []
    group_window_ids: List[np.ndarray] = []
    group_starts: List[str] = []
    group_ends: List[str] = []

    for ts_start, grp in df_rows.groupby("start_timestamp", sort=True):
        grp_stations = grp["station_id"].tolist()
        if len(grp_stations) != len(set(grp_stations)):
            dups = sorted(grp.loc[grp["station_id"].duplicated(), "station_id"].tolist())
            raise ValueError(f"Duplicate station_id(s) {dups} at split='{expected_split_label}', start_timestamp={ts_start}")
        if set(grp_stations) != canon_set:
            missing = sorted(canon_set - set(grp_stations))
            extra = sorted(set(grp_stations) - canon_set)
            raise ValueError(
                f"Incomplete 16-station group at split='{expected_split_label}', start_timestamp={ts_start}: "
                f"missing={missing}, unexpected={extra}"
            )
        if grp["end_timestamp"].nunique() != 1:
            raise ValueError(f"Inconsistent end_timestamp inside synchronized group {ts_start}")

        grp_sorted = grp.sort_values("station_rank")
        group_rows_list.append(grp_sorted["row_pos"].to_numpy(dtype=np.int32))
        group_window_ids.append(grp_sorted["window_id"].to_numpy(dtype=np.int64))
        group_starts.append(pd.Timestamp(ts_start).strftime("%Y-%m-%d %H:%M:%S"))
        group_ends.append(pd.Timestamp(grp_sorted["end_timestamp"].iloc[0]).strftime("%Y-%m-%d %H:%M:%S"))

    row_index_matrix = np.stack(group_rows_list, axis=0)
    wid_matrix = np.stack(group_window_ids, axis=0)
    return {
        "index_version": SPATIAL_INDEX_VERSION,
        "split": expected_split_label,
        "station_ids": canon_ids,
        "num_groups": int(row_index_matrix.shape[0]),
        "num_stations": int(row_index_matrix.shape[1]),
        "row_indices": row_index_matrix,
        "window_ids": wid_matrix,
        "window_starts": group_starts,
        "window_ends": group_ends,
        "index_sha256": hashlib.sha256(row_index_matrix.tobytes() + wid_matrix.tobytes()).hexdigest(),
    }
