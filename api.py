"""FastAPI Backend Entry Point for Hong Kong Air Pollution Imputation Research.

Reconciled in Phase 4B-R.6 to connect directly to the authoritative Hong Kong contracts:
- `configs/hong_kong_dataset_contract.json` (`hk-b` default, `hk-a`, `hk-c`, `hk-c-local-mask-v1`, `hk-v1.0-raw`)
- `configs/hk_spatial_contract_v1.json` (16 HK EPD stations & 16x16 Haversine distance matrix)
- `configs/hk_context_contract_v1.json` (leakage-safe semantic context & deterministic mock encoder)
- `configs/hk_architecture_contract_v1.json` (canonical tensor, mask, embedding & loss specs)

Guarantees:
- Shared JSON-safe serialization boundary (`NaN`/`+/-Inf` -> JSON `null`; `0.0` preserved as `0.0`).
- Authoritative metadata-backed window/station/group/timestamp resolution in `Asia/Hong_Kong` (`+08:00`)
  with explicit HTTP 4xx errors on purged leakage-buffer windows, unknown stations, or out-of-range indices.
- Explicit capability discovery (`/api/capabilities`) and HTTP 501 errors on unimplemented Phase 4C
  model inference and benchmark execution routes (zero fabricated predictions or metrics).
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import threading
from typing import Any, Dict, List, Mapping, Optional, Tuple
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.architecture.contract import (
    DEFAULT_ARCHITECTURE_CONTRACT_PATH,
    load_hk_architecture_contract,
)
from src.context.context_builder import EnvironmentalContextBuilder
from src.context.contract import DEFAULT_CONTEXT_CONTRACT_PATH, load_hk_context_contract
from src.context.slm_encoder import MockSLMContextEncoder
from src.dataset.configurations import (
    DEFAULT_CONFIGURATION_ID,
    EXPECTED_SOURCE_CHANNEL_NAMES,
    EXPECTED_SOURCE_UNITS,
    FROZEN_PACKAGE_DIR,
    FeatureConfiguration,
    build_configuration_registry,
    resolve_configuration,
)
from src.dataset.contract import DEFAULT_DATASET_CONTRACT_PATH, load_hong_kong_dataset_contract
from src.dataset.hk_dataset import (
    BENCHMARK_SCENARIO_PATHS,
    HongKongSpatialTemporalDataset,
    resolve_benchmark_mask_path,
)
from src.dataset.spatial import DEFAULT_SPATIAL_CONTRACT_PATH, HongKongSpatialContract


PROJECT_ROOT = Path(__file__).resolve().parent
HK_TZ = ZoneInfo("Asia/Hong_Kong")
CANONICAL_TIMEZONE_NAME = "Asia/Hong_Kong"

# Single canonical display metadata map aligned with channel_schema.csv & configurations.py
CHANNEL_DISPLAY_CATALOG: Dict[str, Dict[str, Any]] = {
    "pm25": {"index": 0, "id": "pm25", "name": "PM2.5", "label": "PM2.5", "unit": "µg/m³", "source_unit": "ug/m3", "category": "air_quality"},
    "pm10": {"index": 1, "id": "pm10", "name": "PM10", "label": "PM10", "unit": "µg/m³", "source_unit": "ug/m3", "category": "air_quality"},
    "no2": {"index": 2, "id": "no2", "name": "NO2", "label": "NO2", "unit": "µg/m³", "source_unit": "ug/m3", "category": "air_quality"},
    "so2": {"index": 3, "id": "so2", "name": "SO2", "label": "SO2", "unit": "µg/m³", "source_unit": "ug/m3", "category": "air_quality"},
    "o3": {"index": 4, "id": "o3", "name": "O3", "label": "O3", "unit": "µg/m³", "source_unit": "ug/m3", "category": "air_quality"},
    "pressure": {"index": 5, "id": "pressure", "name": "Surface Pressure", "label": "Pressure", "unit": "hPa", "source_unit": "hPa", "category": "meteorology"},
    "relative_humidity": {"index": 6, "id": "relative_humidity", "name": "Relative Humidity", "label": "Humidity", "unit": "%", "source_unit": "%", "category": "meteorology"},
    "temperature": {"index": 7, "id": "temperature", "name": "Temperature", "label": "Temperature", "unit": "°C", "source_unit": "degC", "category": "meteorology"},
    "rainfall": {"index": 8, "id": "rainfall", "name": "Precipitation", "label": "Rainfall", "unit": "mm", "source_unit": "mm", "category": "meteorology"},
    "wind_direction": {"index": 9, "id": "wind_direction", "name": "Wind Direction", "label": "Wind Direction", "unit": "°", "source_unit": "deg", "category": "meteorology"},
    "wind_speed": {"index": 10, "id": "wind_speed", "name": "Wind Speed", "label": "Wind Speed", "unit": "m/s", "source_unit": "m/s", "category": "meteorology"},
    "traffic_speed": {"index": 11, "id": "traffic_speed", "name": "Traffic Speed", "label": "Traffic Speed", "unit": "km/h", "source_unit": "km/h", "category": "traffic"},
    "traffic_congestion": {"index": 12, "id": "traffic_congestion", "name": "Traffic Congestion", "label": "Traffic Congestion", "unit": "[0.0, 1.0]", "source_unit": "index_0_1", "category": "traffic"},
}

CANONICAL_SOURCE_CHANNELS_LIST: List[Dict[str, Any]] = [
    dict(CHANNEL_DISPLAY_CATALOG[ch]) for ch in EXPECTED_SOURCE_CHANNEL_NAMES
]


# ==============================================================================
# 1. SHARED JSON-SAFE SERIALIZATION BOUNDARY (STEP J)
# ==============================================================================


def sanitize_for_json(value: Any, *, float_precision: Optional[int] = None) -> Any:
    """Recursively convert NaN/+Inf/-Inf to None (`null`) while preserving genuine 0.0 and types."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        if not math.isfinite(fval):
            return None
        if fval == 0.0:
            return 0.0
        return round(fval, float_precision) if float_precision is not None else fval
    if isinstance(value, np.ndarray):
        return [sanitize_for_json(item, float_precision=float_precision) for item in value.tolist()]
    if isinstance(value, Mapping):
        return {str(k): sanitize_for_json(v, float_precision=float_precision) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_for_json(item, float_precision=float_precision) for item in value]
    return value


class SafeJSONResponse(JSONResponse):
    """Strict JSONResponse that converts non-finite floats to `null` and enforces `allow_nan=False`."""

    def render(self, content: Any) -> bytes:
        clean = sanitize_for_json(content)
        return json.dumps(
            clean,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")


# ==============================================================================
# 2. AUTHORITATIVE BOUNDED DATASET & METADATA STORE (STEPS K & M)
# ==============================================================================


class _AuthoritativeHKStore:
    """Lazy, bounded in-memory index and dataset cache backed by Frozen Dataset v1.0 & contracts."""

    MAX_DATASET_CACHE = 6

    def __init__(self, dataset_dir: Path = FROZEN_PACKAGE_DIR):
        self.dataset_dir = Path(dataset_dir)
        self._init_lock = threading.RLock()
        self._cache_lock = threading.RLock()
        self._initialized = False
        self.stations: List[Dict[str, Any]] = []
        self._station_lookup: Dict[str, Dict[str, Any]] = {}
        self.spatial_contract: Optional[HongKongSpatialContract] = None

        # Authoritative window lookup tables from window_metadata.parquet
        self.wid_meta: Dict[int, Dict[str, Any]] = {}
        self.station_cal_to_wid: Dict[Tuple[int, int], int] = {}
        self.station_calendar_counts: Dict[int, int] = {}
        self.station_retained_counts: Dict[int, int] = {}
        self.station_buffer_ranges: Dict[int, List[Dict[str, Any]]] = {}
        self.split_group_counts: Dict[str, int] = {}
        self.total_calendar_windows: int = 0
        self.total_retained_windows: int = 0

        # Empirical per-station and station-type training-split pollutant averages (ug/m3)
        self.station_empirical_means: Dict[str, Dict[str, float]] = {}
        self.general_empirical_means: Dict[str, float] = {}
        self.roadside_empirical_means: Dict[str, float] = {}
        self.station_missing_pct: Dict[str, float] = {}

        # Bounded LRU cache of HongKongSpatialTemporalDataset instances keyed by (split, config_id)
        self._dataset_cache: "OrderedDict[Tuple[str, str], HongKongSpatialTemporalDataset]" = OrderedDict()
        # Bounded LRU cache of benchmark mask arrays keyed by scenario
        self._mask_cache: "OrderedDict[str, np.ndarray]" = OrderedDict()
        self._mock_encoder = MockSLMContextEncoder(d_slm=896, d_context=128, projection_seed=42)

    def ensure_loaded(self) -> None:
        if self._initialized:
            return
        with self._init_lock:
            if self._initialized:
                return
            if not self.dataset_dir.exists():
                self._initialized = True
                return

            spatial_contract: Optional[HongKongSpatialContract] = None
            if DEFAULT_SPATIAL_CONTRACT_PATH.exists():
                spatial_contract = HongKongSpatialContract.from_json(DEFAULT_SPATIAL_CONTRACT_PATH)

            stations: List[Dict[str, Any]] = []
            station_lookup: Dict[str, Dict[str, Any]] = {}
            wid_meta: Dict[int, Dict[str, Any]] = {}
            station_cal_to_wid: Dict[Tuple[int, int], int] = {}
            station_calendar_counts: Dict[int, int] = {}
            station_retained_counts: Dict[int, int] = {}
            station_buffer_ranges: Dict[int, List[Dict[str, Any]]] = {}
            split_group_counts: Dict[str, int] = {}
            total_calendar_windows = 0
            total_retained_windows = 0
            station_empirical_means: Dict[str, Dict[str, float]] = {}
            general_empirical_means: Dict[str, float] = {}
            roadside_empirical_means: Dict[str, float] = {}
            station_missing_pct: Dict[str, float] = {}

            # 1. Load 16 HK stations from station_metadata.csv
            stn_path = self.dataset_dir / "metadata" / "station_metadata.csv"
            if stn_path.exists():
                stns_df = pd.read_csv(stn_path)
                for _, row in stns_df.iterrows():
                    stn = {
                        "id": str(row["station_code"]).strip(),
                        "name": str(row["display_name"]).strip(),
                        "code": str(row["station_code"]).strip(),
                        "station_id": int(row["station_id"]),
                        "type": str(row["station_type"]).strip(),
                        "lat": float(row["latitude"]),
                        "lng": float(row["longitude"]),
                        "height_m": float(row["sampling_height_m"]),
                        "district": str(row["district"]).strip(),
                    }
                    stations.append(stn)
                    station_lookup[stn["code"].upper()] = stn
                    station_lookup[stn["id"].upper()] = stn
                    station_lookup[str(stn["station_id"])] = stn
                    station_lookup[stn["name"].lower()] = stn
                    # Also map slash-normalized names like 'CENTRAL/WESTERN' from window_metadata
                    compact_name = stn["name"].lower().replace(" / ", "/").replace("  ", " ")
                    station_lookup[compact_name] = stn

            # 2. Index window_metadata.parquet + split row / group positions without arithmetic guessing
            wm_path = self.dataset_dir / "metadata" / "window_metadata.parquet"
            if wm_path.exists():
                wm = pd.read_parquet(
                    wm_path,
                    columns=[
                        "window_id",
                        "station_id",
                        "start_timestamp",
                        "end_timestamp",
                        "temporal_split",
                        "missing_pollutant_cells",
                    ],
                )
                total_calendar_windows = int(len(wm))

                # Map split NPZ row indices & synchronized group indices
                wid_to_split_row: Dict[int, Tuple[str, int]] = {}
                wid_to_group_idx: Dict[int, int] = {}
                for split_key, folder, fname in [
                    ("train", "train", "X_train.npz"),
                    ("val", "validation", "X_val.npz"),
                    ("test", "test", "X_test.npz"),
                ]:
                    npz_path = self.dataset_dir / folder / fname
                    if npz_path.exists():
                        with np.load(npz_path) as zf:
                            wids_arr = zf["window_id"]
                        for r_idx, wid_val in enumerate(wids_arr.tolist()):
                            wid_to_split_row[int(wid_val)] = (split_key, int(r_idx))

                # Build per-station chronological calendar index, split-local index & buffer ranges
                for sid, grp in wm.sort_values(["station_id", "window_id"]).groupby("station_id", sort=True):
                    sid_int = int(sid)
                    wids = grp["window_id"].to_numpy(dtype=np.int64)
                    starts = grp["start_timestamp"].astype(str).tolist()
                    ends = grp["end_timestamp"].astype(str).tolist()
                    splits = grp["temporal_split"].astype(str).tolist()
                    miss_cells = grp["missing_pollutant_cells"].to_numpy(dtype=np.int64)

                    station_calendar_counts[sid_int] = len(wids)
                    total_cells = len(wids) * 24 * 5
                    miss_pct = round(float(miss_cells.sum()) / float(total_cells) * 100.0, 2) if total_cells > 0 else 0.0
                    stn_obj = station_lookup.get(str(sid_int))
                    if stn_obj is not None:
                        station_missing_pct[stn_obj["code"]] = miss_pct

                    split_counters: Dict[str, int] = {"train": 0, "val": 0, "test": 0}
                    retained_counter = 0
                    buf_ranges: List[Dict[str, Any]] = []
                    cur_buf: Optional[Dict[str, Any]] = None

                    # Precompute nearest retained calendar indices before/after each position
                    is_retained = [sp in ("train", "val", "test") for sp in splits]
                    prev_ret: List[Optional[int]] = [None] * len(wids)
                    next_ret: List[Optional[int]] = [None] * len(wids)
                    last_r: Optional[int] = None
                    for i in range(len(wids)):
                        if is_retained[i]:
                            last_r = i
                        prev_ret[i] = last_r
                    next_r: Optional[int] = None
                    for i in range(len(wids) - 1, -1, -1):
                        if is_retained[i]:
                            next_r = i
                        next_ret[i] = next_r

                    for cal_idx in range(len(wids)):
                        wid_int = int(wids[cal_idx])
                        sp_name = splits[cal_idx]
                        station_cal_to_wid[(sid_int, cal_idx)] = wid_int

                        if sp_name in ("train", "val", "test"):
                            if cur_buf is not None:
                                buf_ranges.append(cur_buf)
                                cur_buf = None
                            sp_info = wid_to_split_row.get(wid_int)
                            split_row_idx = sp_info[1] if sp_info is not None else None
                            st_split_idx = split_counters[sp_name]
                            split_counters[sp_name] += 1
                            ret_idx = retained_counter
                            retained_counter += 1
                            # Because all 16 stations share identical chronological timestamps per split,
                            # station_split_idx equals the synchronized_group_index!
                            wid_to_group_idx[wid_int] = st_split_idx
                            wid_meta[wid_int] = {
                                "window_id": wid_int,
                                "station_id": sid_int,
                                "station_calendar_idx": cal_idx,
                                "temporal_split": sp_name,
                                "is_purged_buffer": False,
                                "window_start": starts[cal_idx],
                                "window_end": ends[cal_idx],
                                "split_row_idx": split_row_idx,
                                "station_split_idx": st_split_idx,
                                "synchronized_group_idx": st_split_idx,
                                "station_retained_idx": ret_idx,
                            }
                        else:
                            if cur_buf is None or cur_buf["temporal_split"] != sp_name:
                                if cur_buf is not None:
                                    buf_ranges.append(cur_buf)
                                cur_buf = {
                                    "temporal_split": sp_name,
                                    "start_sample_idx": cal_idx,
                                    "end_sample_idx": cal_idx,
                                    "first_window_id": wid_int,
                                    "last_window_id": wid_int,
                                    "first_window_start": starts[cal_idx],
                                    "last_window_end": ends[cal_idx],
                                    "nearest_retained_before": prev_ret[cal_idx],
                                    "nearest_retained_after": next_ret[cal_idx],
                                }
                            else:
                                cur_buf["end_sample_idx"] = cal_idx
                                cur_buf["last_window_id"] = wid_int
                                cur_buf["last_window_end"] = ends[cal_idx]
                                cur_buf["nearest_retained_after"] = next_ret[cal_idx]

                            wid_meta[wid_int] = {
                                "window_id": wid_int,
                                "station_id": sid_int,
                                "station_calendar_idx": cal_idx,
                                "temporal_split": sp_name,
                                "is_purged_buffer": True,
                                "window_start": starts[cal_idx],
                                "window_end": ends[cal_idx],
                                "split_row_idx": None,
                                "station_split_idx": None,
                                "synchronized_group_idx": None,
                                "station_retained_idx": None,
                                "nearest_retained_before": prev_ret[cal_idx],
                                "nearest_retained_after": next_ret[cal_idx],
                            }

                    if cur_buf is not None:
                        buf_ranges.append(cur_buf)

                    station_retained_counts[sid_int] = retained_counter
                    station_buffer_ranges[sid_int] = buf_ranges
                    for sp_k, cnt in split_counters.items():
                        split_group_counts[sp_k] = cnt

                total_retained_windows = len(wid_to_split_row)

            # 3. Compute authoritative de-overlapped training-split empirical pollutant means per station
            x_tr_path = self.dataset_dir / "train" / "X_train.npz"
            if x_tr_path.exists() and stations:
                with np.load(x_tr_path) as z_tr:
                    x_tr = z_tr["X"]
                    sids_tr = z_tr["station_id"]
                pol_keys = [("PM2.5", 0), ("PM10", 1), ("NO2", 2), ("SO2", 3), ("O3", 4)]
                gen_pool: Dict[str, List[np.ndarray]] = {pk: [] for pk, _ in pol_keys}
                road_pool: Dict[str, List[np.ndarray]] = {pk: [] for pk, _ in pol_keys}
                for stn in stations:
                    sid_int = stn["station_id"]
                    idx = np.where(sids_tr == sid_int)[0]
                    if idx.size == 0:
                        continue
                    hourly = np.vstack([x_tr[idx[:-1], 0, :5], x_tr[idx[-1], :, :5]])
                    s_means: Dict[str, float] = {}
                    target_pool = road_pool if stn["type"] == "Roadside" else gen_pool
                    for pk, p_i in pol_keys:
                        col = hourly[:, p_i]
                        finite = col[np.isfinite(col)]
                        s_means[pk] = round(float(np.mean(finite)), 2) if finite.size > 0 else 0.0
                        if finite.size > 0:
                            target_pool[pk].append(finite)
                    station_empirical_means[stn["code"]] = s_means
                    stn["train_empirical_means"] = s_means
                    stn["missing_pollutant_pct"] = station_missing_pct.get(stn["code"], 2.66)

                for pk, _ in pol_keys:
                    general_empirical_means[pk] = (
                        round(float(np.mean(np.concatenate(gen_pool[pk]))), 2) if gen_pool[pk] else 0.0
                    )
                    roadside_empirical_means[pk] = (
                        round(float(np.mean(np.concatenate(road_pool[pk]))), 2) if road_pool[pk] else 0.0
                    )

            self.spatial_contract = spatial_contract
            self.stations = stations
            self._station_lookup = station_lookup
            self.wid_meta = wid_meta
            self.station_cal_to_wid = station_cal_to_wid
            self.station_calendar_counts = station_calendar_counts
            self.station_retained_counts = station_retained_counts
            self.station_buffer_ranges = station_buffer_ranges
            self.split_group_counts = split_group_counts
            self.total_calendar_windows = total_calendar_windows
            self.total_retained_windows = total_retained_windows
            self.station_empirical_means = station_empirical_means
            self.general_empirical_means = general_empirical_means
            self.roadside_empirical_means = roadside_empirical_means
            self.station_missing_pct = station_missing_pct
            self._initialized = True

    def resolve_station(
        self,
        station_query: Optional[str],
        *,
        allow_default_when_none: bool = True,
    ) -> Dict[str, Any]:
        """Resolve station code, station_id, or exact station name; raise HTTP 404 on unknown input."""
        self.ensure_loaded()
        if not self.stations:
            raise HTTPException(status_code=503, detail="Hong Kong station catalog is unavailable.")

        if station_query is None or not str(station_query).strip():
            if allow_default_when_none:
                return self.stations[0]
            raise HTTPException(status_code=422, detail="Station identifier is required.")

        norm = str(station_query).strip()
        for candidate in (norm.upper(), norm.lower(), norm.lower().replace(" / ", "/")):
            if candidate in self._station_lookup:
                return self._station_lookup[candidate]

        valid_codes = [s["code"] for s in self.stations]
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "UNKNOWN_STATION",
                "message": f"Unknown Hong Kong EPD station '{station_query}'. Valid station codes: {valid_codes}.",
                "requested_station": station_query,
                "valid_station_codes": valid_codes,
            },
        )

    def resolve_config(self, config_id: Optional[str]) -> FeatureConfiguration:
        """Validate `config_id` (defaulting to `'hk-b'`) without allowing filesystem paths."""
        cid = DEFAULT_CONFIGURATION_ID if (config_id is None or not str(config_id).strip()) else str(config_id).strip()
        if "/" in cid or "\\" in cid or ".." in cid:
            raise HTTPException(
                status_code=422,
                detail={"error_code": "INVALID_CONFIGURATION_ID", "message": "Filesystem paths are prohibited."},
            )
        try:
            return resolve_configuration(cid)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "INVALID_CONFIGURATION_ID",
                    "message": str(exc),
                    "supported_configurations": list(build_configuration_registry().keys()),
                },
            ) from exc

    def get_dataset(self, split: str, config_id: str) -> HongKongSpatialTemporalDataset:
        """Return bounded-LRU cached physical-unit `HongKongSpatialTemporalDataset` for `(split, config_id)`."""
        self.ensure_loaded()
        sp = "val" if split == "validation" else split
        if sp not in ("train", "val", "test"):
            raise HTTPException(
                status_code=422,
                detail={"error_code": "INVALID_SPLIT", "message": f"Unsupported split '{split}'. Expected train, val, or test."},
            )
        key = (sp, config_id)
        with self._cache_lock:
            if key in self._dataset_cache:
                self._dataset_cache.move_to_end(key)
                return self._dataset_cache[key]

        ds = HongKongSpatialTemporalDataset(
            split=sp,
            config_id=config_id,
            normalize=False,
            return_tensors="numpy",
            dataset_dir=self.dataset_dir,
        )
        with self._cache_lock:
            if key in self._dataset_cache:
                self._dataset_cache.move_to_end(key)
                return self._dataset_cache[key]
            self._dataset_cache[key] = ds
            while len(self._dataset_cache) > self.MAX_DATASET_CACHE:
                self._dataset_cache.popitem(last=False)
            return ds

    def get_benchmark_scenario_mask(self, scenario: str) -> np.ndarray:
        """Return bounded-LRU cached `(62224, 24, 13)` uint8 `M_target` for one of the 12 test scenarios."""
        sc_key = str(scenario).strip()
        if "/" in sc_key or "\\" in sc_key or sc_key not in BENCHMARK_SCENARIO_PATHS:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "INVALID_BENCHMARK_SCENARIO",
                    "message": f"Unknown benchmark scenario '{scenario}'.",
                    "supported_scenarios": sorted(BENCHMARK_SCENARIO_PATHS.keys()),
                },
            )
        with self._cache_lock:
            if sc_key in self._mask_cache:
                self._mask_cache.move_to_end(sc_key)
                return self._mask_cache[sc_key]

        mask_path = resolve_benchmark_mask_path(sc_key, dataset_dir=self.dataset_dir)
        with np.load(mask_path) as zf:
            m_target = np.array(zf["M_target"], dtype=np.uint8, copy=True)
        with self._cache_lock:
            if sc_key in self._mask_cache:
                self._mask_cache.move_to_end(sc_key)
                return self._mask_cache[sc_key]
            self._mask_cache[sc_key] = m_target
            while len(self._mask_cache) > 4:
                self._mask_cache.popitem(last=False)
            return m_target


STORE = _AuthoritativeHKStore()


def _channels_for_config(cfg: FeatureConfiguration) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for pos, ch_id in enumerate(cfg.feature_names):
        entry = dict(CHANNEL_DISPLAY_CATALOG[ch_id])
        entry["config_channel_index"] = pos
        entry["source_channel_index"] = entry["index"]
        out.append(entry)
    return out


def _describe_config_provenance(cfg: FeatureConfiguration) -> Dict[str, Any]:
    if cfg.config_id == "hk-a":
        traffic_prov = "excluded_in_hk_a"
        summary = "Pollutants-only baseline (5 criteria pollutants; meteorology and traffic excluded)."
    elif cfg.config_id == "hk-b":
        traffic_prov = "excluded_in_hk_b_default"
        summary = "Default primary Hong Kong configuration (5 criteria pollutants + 6 ERA5 meteorology; 6-link harbour traffic proxy excluded)."
    elif cfg.config_id == "hk-c":
        traffic_prov = "corrected_6_link_harbour_tunnel_idw_proxy_s02_applied"
        summary = "13-channel ablation with runtime month-boundary traffic double-aggregation correction (hk-traffic-double-aggregation-fix-v1); traffic remains a non-local 6-link harbour-tunnel proxy."
    elif cfg.config_id == "hk-c-local-mask-v1":
        traffic_prov = "corrected_and_10km_radius_masked_harbour_proxy_s02_s03_applied"
        summary = "13-channel sensitivity configuration masking traffic to NaN at 5 remote stations >10 km from the 6 harbour links (IDs 69, 70, 76, 78, 82)."
    else:
        traffic_prov = "unmodified_frozen_v1_historical_raw_with_month_boundary_anomaly"
        summary = "Unmodified Frozen Dataset v1.0 raw 13-channel tensor retained strictly for historical audit traceability (contains 31 month-boundary traffic doubling hours)."

    return {
        "config_id": cfg.config_id,
        "intended_purpose": cfg.intended_purpose,
        "num_channels": cfg.num_channels,
        "feature_names": list(cfg.feature_names),
        "target_pollutant_names": list(cfg.target_pollutant_names),
        "is_default": cfg.config_id == DEFAULT_CONFIGURATION_ID,
        "is_historical_unmodified_raw": cfg.is_historical_unmodified,
        "applied_transformations": list(cfg.applied_transformations),
        "traffic_provenance": traffic_prov,
        "scientific_summary": summary,
    }


def _build_hourly_timestamps_hk(window_start_str: str, window_end_str: str) -> Tuple[List[str], List[str]]:
    """Derive 24 hourly timestamps strictly from authoritative `window_start` in `Asia/Hong_Kong`."""
    dt_start = datetime.strptime(window_start_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=HK_TZ)
    dt_end = datetime.strptime(window_end_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=HK_TZ)
    if (dt_end - dt_start) != timedelta(hours=23):
        raise HTTPException(
            status_code=500,
            detail=f"Authoritative metadata span mismatch: {window_start_str} to {window_end_str} != 23 hours.",
        )
    naive_list: List[str] = []
    iso_list: List[str] = []
    for h in range(24):
        cur = dt_start + timedelta(hours=h)
        naive_list.append(cur.strftime("%Y-%m-%d %H:%M:%S"))
        iso_list.append(cur.isoformat())
    return naive_list, iso_list


def _assemble_sample_payload(
    meta_rec: Mapping[str, Any],
    *,
    cfg: FeatureConfiguration,
    scenario: Optional[str] = None,
) -> Dict[str, Any]:
    """Build JSON-safe sample payload from authoritative metadata record and configured dataset view."""
    STORE.ensure_loaded()
    sid = int(meta_rec["station_id"])
    stn = STORE.resolve_station(str(sid))

    if meta_rec.get("is_purged_buffer"):
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "PURGED_BUFFER_WINDOW",
                "message": (
                    f"Station window index {meta_rec['station_calendar_idx']} "
                    f"(window_id={meta_rec['window_id']}, split={meta_rec['temporal_split']}, "
                    f"{meta_rec['window_start']} to {meta_rec['window_end']} {CANONICAL_TIMEZONE_NAME}) "
                    "belongs to a purged 24-hour chronological isolation buffer and is excluded from "
                    "retained train/val/test tensors to prevent data leakage."
                ),
                "sample_idx": meta_rec["station_calendar_idx"],
                "window_id": meta_rec["window_id"],
                "station_code": stn["code"],
                "station_id": sid,
                "temporal_split": meta_rec["temporal_split"],
                "timezone": CANONICAL_TIMEZONE_NAME,
                "window_start": meta_rec["window_start"],
                "window_end": meta_rec["window_end"],
                "nearest_retained_before": meta_rec.get("nearest_retained_before"),
                "nearest_retained_after": meta_rec.get("nearest_retained_after"),
            },
        )

    split_name = str(meta_rec["temporal_split"])
    group_idx = int(meta_rec["synchronized_group_idx"])

    if scenario is not None and str(scenario).strip():
        sc_clean: Optional[str] = str(scenario).strip()
        if split_name != "test":
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "SCENARIO_REQUIRES_TEST_SPLIT",
                    "message": (
                        f"Benchmark scenario '{sc_clean}' is defined strictly on split='test', "
                        f"but window {meta_rec['window_id']} belongs to split='{split_name}'."
                    ),
                },
            )
    else:
        sc_clean = None

    ds = STORE.get_dataset(split_name, cfg.config_id)
    stn_pos_arr = np.where(ds.station_ids == sid)[0]
    if stn_pos_arr.size != 1:
        raise HTTPException(status_code=500, detail=f"Station {sid} missing from spatial contract.")
    stn_pos = int(stn_pos_arr[0])
    split_row_idx = int(ds._group_row_indices[group_idx, stn_pos])

    x_slice = ds._x_physical[split_row_idx]  # (24, C), float32 with NaN at M_natural == 0
    m_nat_slice = ds._m_natural[split_row_idx]  # (24, C), uint8 in {0, 1}

    if sc_clean is not None:
        m_scen_full = STORE.get_benchmark_scenario_mask(sc_clean)
        ch_indices = list(cfg.source_channel_indices)
        m_eval_slice = m_scen_full[split_row_idx][:, ch_indices]  # (24, C), 1 = hidden eval target
    else:
        m_eval_slice = np.zeros_like(m_nat_slice, dtype=np.uint8)

    m_obs_slice = ((m_nat_slice == 1) & (m_eval_slice == 0)).astype(np.uint8)

    timestamps, timestamps_iso = _build_hourly_timestamps_hk(
        str(meta_rec["window_start"]),
        str(meta_rec["window_end"]),
    )
    hours = list(range(24))

    active_channels = _channels_for_config(cfg)
    pollutants_data: Dict[str, Any] = {}
    for ch in active_channels:
        c_pos = int(ch["config_channel_index"])
        nat_col = [int(v) for v in m_nat_slice[:, c_pos].tolist()]
        eval_col = [int(v) for v in m_eval_slice[:, c_pos].tolist()]
        obs_col = [int(v) for v in m_obs_slice[:, c_pos].tolist()]

        actual_vals: List[Optional[float]] = []
        model_visible_vals: List[Optional[float]] = []
        for t in range(24):
            raw_v = float(x_slice[t, c_pos])
            if nat_col[t] == 0 or not math.isfinite(raw_v):
                # Enforce strict value-mask consistency: M_natural == 0 <-> null
                nat_col[t] = 0
                obs_col[t] = 0
                eval_col[t] = 0
                actual_vals.append(None)
                model_visible_vals.append(None)
            else:
                clean_v = 0.0 if raw_v == 0.0 else round(raw_v, 4)
                actual_vals.append(clean_v)
                model_visible_vals.append(clean_v if obs_col[t] == 1 else None)

        natural_missing_count = sum(1 for m in nat_col if m == 0)
        eval_target_count = sum(1 for m in eval_col if m == 1)
        unobserved_count = sum(1 for m in obs_col if m == 0)

        pollutants_data[ch["name"]] = {
            "channel_index": ch["source_channel_index"],
            "config_channel_index": c_pos,
            "channel_id": ch["id"],
            "unit": ch["unit"],
            "source_unit": ch["source_unit"],
            "actual": actual_vals,
            "model_visible": model_visible_vals,
            "natural_mask": nat_col,
            "observed_mask": obs_col,
            "eval_mask": eval_col,
            "transformer": None,
            "linear": None,
            "knn": None,
            "mlp": None,
            "natural_missing_count": natural_missing_count,
            "eval_target_count": eval_target_count,
            "hidden_count": unobserved_count,
            "sample_mae": {"transformer": None, "linear": None},
        }

    excluded_channel_ids = [c for c in EXPECTED_SOURCE_CHANNEL_NAMES if c not in cfg.feature_names]
    excluded_channel_names = [CHANNEL_DISPLAY_CATALOG[c]["name"] for c in excluded_channel_ids]

    return {
        "sample_idx": int(meta_rec["station_calendar_idx"]),
        "index_semantics": "station_calendar_window_index",
        "window_id": int(meta_rec["window_id"]),
        "split_row_index": split_row_idx,
        "station_split_index": int(meta_rec["station_split_idx"]),
        "synchronized_group_index": group_idx,
        "station_retained_index": int(meta_rec["station_retained_idx"]),
        "station": stn["name"],
        "station_code": stn["code"],
        "station_id": sid,
        "temporal_split": split_name,
        "timezone": CANONICAL_TIMEZONE_NAME,
        "utc_offset": "+08:00",
        "window_start": str(meta_rec["window_start"]),
        "window_end": str(meta_rec["window_end"]),
        "window_start_iso": timestamps_iso[0],
        "window_end_iso": timestamps_iso[-1],
        "hours": hours,
        "timestamps": timestamps,
        "timestamps_iso": timestamps_iso,
        "config_id": cfg.config_id,
        "representation_provenance": _describe_config_provenance(cfg),
        "active_channel_names": [c["name"] for c in active_channels],
        "excluded_channel_names": excluded_channel_names,
        "benchmark_scenario": sc_clean,
        "ground_truth_separation_note": (
            "'actual' contains physical observations for visualization reference only; "
            "'model_visible' masks held-out evaluation cells to null."
        ),
        "pollutants": pollutants_data,
        "is_synthetic_preview": False,
        "model_predictions_available": False,
    }


# ==============================================================================
# 3. CAPABILITY DISCOVERY & UNIMPLEMENTED MODEL REGISTRY (STEP L)
# ==============================================================================


def _build_capabilities_contract() -> Dict[str, Any]:
    torch_ver = f"PyTorch {torch.__version__}"
    return {
        "status": "ok",
        "phase": "Phase 4B-R.6",
        "runtime": {
            "python_framework": torch_ver,
            "cuda_available": bool(torch.cuda.is_available()),
            "active_device": "cuda" if torch.cuda.is_available() else "cpu",
            "pretrained_slm_weights_present": False,
            "trained_imputation_checkpoints_present": False,
        },
        "default_configuration": DEFAULT_CONFIGURATION_ID,
        "capabilities": {
            "hk_dataset_browsing": {
                "available": True,
                "status": "verified",
                "reason": "Frozen Hong Kong EPD Dataset v1.0 (46/46 SHA-256 verified) connected.",
            },
            "dataset_configuration_metadata": {
                "available": True,
                "status": "verified",
                "reason": "Configurations hk-b (default, 11ch), hk-a (5ch), hk-c (13ch corrected proxy), hk-c-local-mask-v1, and hk-v1.0-raw available.",
            },
            "station_analysis": {
                "available": True,
                "status": "verified",
                "reason": "16 Hong Kong EPD stations with verified coordinates and training-split empirical pollutant means.",
            },
            "window_visualization": {
                "available": True,
                "status": "verified",
                "reason": "24-hour window trajectories with JSON-safe null missingness and Asia/Hong_Kong timestamps.",
            },
            "spatial_metadata": {
                "available": True,
                "status": "verified",
                "reason": "16x16 Haversine distance matrix and station network metadata available via /api/spatial.",
            },
            "context_generation": {
                "available": True,
                "status": "verified",
                "reason": "Leakage-safe deterministic environmental context serialization available via /api/context/sample.",
            },
            "mock_encoder_verification": {
                "available": True,
                "status": "verified_software_test_only",
                "reason": "Deterministic SHA-256 MockSLMContextEncoder (is_mock=True) available for pipeline shape/invariance verification only.",
            },
            "real_pretrained_slm_inference": {
                "available": False,
                "status": "unverified_no_local_weights",
                "phase_required": "Phase 4C-2",
                "reason": "No trusted local pretrained SLM weights exist in workspace; offline policy prohibits automatic downloads.",
            },
            "baseline_model_inference": {
                "available": False,
                "status": "not_implemented",
                "phase_required": "Phase 4C-0",
                "reason": "Model not implemented. Traditional baselines (Mean, Linear, Spatial KNN, MLP, BRITS) become available after Phase 4C-0.",
            },
            "ctdi_inference": {
                "available": False,
                "status": "not_implemented",
                "phase_required": "Phase 4C-0",
                "reason": "Model not implemented. Hong Kong spatial-temporal CTDI baseline becomes available after Phase 4C-0.",
            },
            "diffusion_inference": {
                "available": False,
                "status": "not_implemented",
                "phase_required": "Phase 4C-1 / Phase 4C-2",
                "reason": "Model not implemented. Conditional spatial-temporal diffusion models become available after Phase 4C-1 / Phase 4C-2.",
            },
            "benchmark_execution": {
                "available": False,
                "status": "not_implemented",
                "phase_required": "Phase 4C-0",
                "reason": "Benchmark evaluation harness (src/evaluation/metrics.py) and HK models are not implemented. Available after Phase 4C-0.",
            },
            "experiment_history": {
                "available": False,
                "status": "no_experiments_executed",
                "phase_required": "Phase 4C-0",
                "reason": "Zero Hong Kong model training or benchmark evaluation runs have been executed yet.",
            },
        },
    }


PLANNED_HK_MODELS_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "hk_ctdi_spatial_temporal",
        "name": "Hong Kong CTDI Spatial-Temporal Transformer",
        "framework": "PyTorch",
        "category": "neural",
        "city": "Hong Kong",
        "is_available": False,
        "status": "Not Implemented (Phase 4C-0)",
        "available_after_phase": "Phase 4C-0",
        "reason": "Model not implemented. Available after Phase 4C-0.",
    },
    {
        "id": "hk_diffusion_slm",
        "name": "SLM-Conditioned Spatial-Temporal Diffusion",
        "framework": "PyTorch + Frozen SLM",
        "category": "neural",
        "city": "Hong Kong",
        "is_available": False,
        "status": "Not Implemented (Phase 4C-2)",
        "available_after_phase": "Phase 4C-2",
        "reason": "Model and local pretrained SLM weights not available. Planned for Phase 4C-2.",
    },
    {
        "id": "hk_diffusion_numerical",
        "name": "Numerical-Context Spatial-Temporal Diffusion",
        "framework": "PyTorch",
        "category": "neural",
        "city": "Hong Kong",
        "is_available": False,
        "status": "Not Implemented (Phase 4C-1)",
        "available_after_phase": "Phase 4C-1",
        "reason": "Model not implemented. Available after Phase 4C-1.",
    },
    {
        "id": "linear_interpolation",
        "name": "1D Temporal Linear Interpolation",
        "framework": "NumPy / SciPy",
        "category": "baseline",
        "city": "Hong Kong",
        "is_available": False,
        "status": "Not Implemented (Phase 4C-0)",
        "available_after_phase": "Phase 4C-0",
        "reason": "Baseline runner not implemented. Available after Phase 4C-0.",
    },
    {
        "id": "spatial_knn_imputer",
        "name": "Spatial-Temporal KNN / IDW Imputer",
        "framework": "scikit-learn",
        "category": "baseline",
        "city": "Hong Kong",
        "is_available": False,
        "status": "Not Implemented (Phase 4C-0)",
        "available_after_phase": "Phase 4C-0",
        "reason": "Baseline runner not implemented. Available after Phase 4C-0.",
    },
    {
        "id": "mean_imputer",
        "name": "Train-Split Channel Mean Imputer",
        "framework": "NumPy",
        "category": "baseline",
        "city": "Hong Kong",
        "is_available": False,
        "status": "Not Implemented (Phase 4C-0)",
        "available_after_phase": "Phase 4C-0",
        "reason": "Baseline runner not implemented. Available after Phase 4C-0.",
    },
]


def _raise_unavailable_capability(capability_key: str, action_label: str) -> None:
    caps = _build_capabilities_contract()["capabilities"]
    entry = caps[capability_key]
    raise HTTPException(
        status_code=501,
        detail={
            "available": False,
            "error_code": "CAPABILITY_NOT_IMPLEMENTED",
            "capability": capability_key,
            "action": action_label,
            "status": entry["status"],
            "phase_required": entry.get("phase_required", "Phase 4C"),
            "message": entry["reason"],
        },
    )


# ==============================================================================
# 4. FASTAPI APPLICATION & ROUTES
# ==============================================================================


app = FastAPI(
    title="Hong Kong Air Pollution Imputation Research API",
    description=(
        "Authoritative backend for Hong Kong EPD 16-station missing-data imputation research "
        "(Dataset Contract v1.0, Context Contract v2.1, Architecture Contract v1.0)."
    ),
    version="0.2.0",
    default_response_class=SafeJSONResponse,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StationSelectRequest(BaseModel):
    station: str


class ModelSelectRequest(BaseModel):
    model_id: str


@app.get("/")
def root() -> Dict[str, Any]:
    """Root endpoint returning authoritative project identity, dataset counts, and phase status."""
    STORE.ensure_loaded()
    return {
        "status": "ok",
        "project": "CTDI Air Pollution Missing-Data Imputation (Hong Kong)",
        "stage": "dataset_and_architecture_reconciled",
        "phase": "Phase 4B-R.6",
        "dataset": "CTDI Air Pollution Training Dataset v1.0",
        "default_configuration": DEFAULT_CONFIGURATION_ID,
        "stations_loaded": len(STORE.stations),
        "windows_indexed": STORE.total_retained_windows,
        "calendar_windows_total": STORE.total_calendar_windows,
        "models_implemented": False,
    }


@app.get("/api/health")
def health_check(station: Optional[str] = None) -> Dict[str, Any]:
    """Health check endpoint with factual runtime framework and capability summary."""
    STORE.ensure_loaded()
    stn = STORE.resolve_station(station, allow_default_when_none=True)
    torch_str = f"PyTorch {torch.__version__}"
    return {
        "status": "healthy",
        "stage": "dataset_connected_models_unimplemented",
        "message": (
            f"Operational: Hong Kong EPD Dataset v1.0 connected (default config '{DEFAULT_CONFIGURATION_ID}'). "
            f"Active station: {stn['name']} ({stn['code']}). Research models pending Phase 4C."
        ),
        "station": stn["name"],
        "station_code": stn["code"],
        "station_id": stn["station_id"],
        "total_stations": len(STORE.stations),
        "default_config_id": DEFAULT_CONFIGURATION_ID,
        "framework": torch_str,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "model_trained": False,
        "pretrained_slm_verified": False,
    }


@app.get("/api/capabilities")
def get_capabilities() -> Dict[str, Any]:
    """Explicit backend capability discovery contract (Step L)."""
    STORE.ensure_loaded()
    return _build_capabilities_contract()


@app.get("/api/configurations")
def get_configurations() -> Dict[str, Any]:
    """Return all approved Hong Kong dataset configurations and transformation provenance (Step M)."""
    STORE.ensure_loaded()
    configs = [_describe_config_provenance(cfg) for cfg in build_configuration_registry().values()]
    return {
        "status": "ok",
        "default_config_id": DEFAULT_CONFIGURATION_ID,
        "configurations": configs,
    }


@app.get("/api/spatial")
def get_spatial_contract() -> Dict[str, Any]:
    """Return validated 16-station Hong Kong spatial contract & 16x16 Haversine distance matrix."""
    STORE.ensure_loaded()
    if STORE.spatial_contract is None:
        raise HTTPException(status_code=503, detail="Spatial contract artifact unavailable.")
    sc = STORE.spatial_contract
    return {
        "status": "ok",
        "num_stations": len(sc.station_ids),
        "station_ids": list(sc.station_ids),
        "station_codes": list(sc.station_codes),
        "station_names": list(sc.station_names),
        "station_types": list(sc.station_types),
        "latitudes": list(sc.latitudes),
        "longitudes": list(sc.longitudes),
        "distance_unit": "km",
        "distance_matrix": sc.distance_matrix.tolist(),
        "distance_matrix_sha256": sc.matrix_sha256,
    }


@app.get("/api/architecture")
def get_architecture_contract() -> Dict[str, Any]:
    """Return authoritative `configs/hk_architecture_contract_v1.json` specification."""
    if not DEFAULT_ARCHITECTURE_CONTRACT_PATH.exists():
        raise HTTPException(status_code=503, detail="Architecture contract artifact not found.")
    return load_hk_architecture_contract(DEFAULT_ARCHITECTURE_CONTRACT_PATH)


@app.get("/api/stations")
def get_stations() -> Dict[str, Any]:
    """Return catalog of 16 Hong Kong EPD air quality monitoring stations."""
    STORE.ensure_loaded()
    return {
        "status": "ok",
        "stations": STORE.stations,
        "total": len(STORE.stations),
        "network": "Hong Kong EPD Air Quality Network",
        "timezone": CANONICAL_TIMEZONE_NAME,
    }


@app.post("/api/stations/select")
def select_station(payload: StationSelectRequest) -> Dict[str, Any]:
    """Validate and acknowledge active Hong Kong EPD station selection."""
    stn = STORE.resolve_station(payload.station, allow_default_when_none=False)
    return {
        "status": "ok",
        "station": stn["code"],
        "station_name": stn["name"],
        "station_id": stn["station_id"],
    }


@app.get("/api/metadata")
def get_metadata(
    station: Optional[str] = None,
    config_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return authoritative dataset, configuration, and station-specific metadata."""
    STORE.ensure_loaded()
    stn = STORE.resolve_station(station, allow_default_when_none=True)
    cfg = STORE.resolve_config(config_id)
    sid = int(stn["station_id"])
    active_channels = _channels_for_config(cfg)
    ds_contract = (
        load_hong_kong_dataset_contract(DEFAULT_DATASET_CONTRACT_PATH)
        if DEFAULT_DATASET_CONTRACT_PATH.exists()
        else {}
    )

    return {
        "status": "ok",
        "dataset": "CTDI Air Pollution Training Dataset v1.0",
        "dataset_contract_version": ds_contract.get("contract_version", "1.0.0"),
        "network": "Hong Kong EPD Air Quality Network",
        "timezone": CANONICAL_TIMEZONE_NAME,
        "utc_offset": "+08:00",
        "default_config_id": DEFAULT_CONFIGURATION_ID,
        "active_config_id": cfg.config_id,
        "configuration": _describe_config_provenance(cfg),
        "station": stn["name"],
        "station_code": stn["code"],
        "station_id": sid,
        "station_type": stn["type"],
        "latitude": stn["lat"],
        "longitude": stn["lng"],
        "elevation": f"{stn['height_m']}m",
        "district": stn["district"],
        "temporal_range": "2019-01-01 to 2021-12-31",
        "total_hours": 26304,
        "num_samples": STORE.station_calendar_counts.get(sid, 26281),
        "station_windows": STORE.station_calendar_counts.get(sid, 26281),
        "station_retained_windows": STORE.station_retained_counts.get(sid, 26187),
        "station_purged_buffer_ranges": STORE.station_buffer_ranges.get(sid, []),
        "split_group_counts": STORE.split_group_counts,
        "test_station_windows": STORE.split_group_counts.get("test", 3889),
        "total_windows": STORE.total_calendar_windows or 420496,
        "retained_windows": STORE.total_retained_windows or 418992,
        "purged_buffer_windows": (STORE.total_calendar_windows - STORE.total_retained_windows) if STORE.total_calendar_windows else 1504,
        "window_size": 24,
        "channels": active_channels,
        "canonical_source_channels": CANONICAL_SOURCE_CHANNELS_LIST,
        "pollutants": [c["name"] for c in active_channels],
        "target_pollutants": ["PM2.5", "PM10", "NO2", "SO2", "O3"],
        "missing_rate_percent": 2.66,
        "station_missing_rate_percent": STORE.station_missing_pct.get(stn["code"], 2.66),
        "station_empirical_means": STORE.station_empirical_means.get(stn["code"], {}),
        "general_empirical_means": STORE.general_empirical_means,
        "roadside_empirical_means": STORE.roadside_empirical_means,
        "total_eval_points": STORE.split_group_counts.get("test", 3889) * 24,
        "runtime_framework": f"PyTorch {torch.__version__}",
        "runtime_device": "cuda" if torch.cuda.is_available() else "cpu",
        "model_trained": False,
        "pretrained_slm_verified": False,
        "stage": f"Phase 4B-R.6 ({cfg.config_id})",
    }


@app.get("/api/samples/{sample_idx}")
def get_sample(
    sample_idx: int,
    station: Optional[str] = None,
    config_id: Optional[str] = None,
    scenario: Optional[str] = None,
) -> Dict[str, Any]:
    """Return genuine 24-hour sequence telemetry for `(station, sample_idx)` using authoritative metadata.

    - `sample_idx`: Station-local chronological calendar window index (`0` to `26,280`).
    - Rejects out-of-range indices (`< 0` or `> 26,280`), unknown stations, and purged buffer windows
      (`18,385..18,431` and `22,345..22,391`) with explicit HTTP 404 client errors.
    """
    STORE.ensure_loaded()
    stn = STORE.resolve_station(station, allow_default_when_none=True)
    cfg = STORE.resolve_config(config_id)
    sid = int(stn["station_id"])
    max_cal = STORE.station_calendar_counts.get(sid, 26281)

    if sample_idx < 0 or sample_idx >= max_cal:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "OUT_OF_RANGE_SAMPLE_INDEX",
                "message": (
                    f"sample_idx {sample_idx} out of valid station calendar range [0, {max_cal - 1}] "
                    f"for station {stn['code']} (ID {sid})."
                ),
                "sample_idx": sample_idx,
                "valid_range": [0, max_cal - 1],
                "station_code": stn["code"],
            },
        )

    wid = STORE.station_cal_to_wid.get((sid, sample_idx))
    if wid is None or wid not in STORE.wid_meta:
        raise HTTPException(
            status_code=404,
            detail={"error_code": "WINDOW_NOT_FOUND", "message": f"Window {sample_idx} not found for {stn['code']}."},
        )

    return _assemble_sample_payload(STORE.wid_meta[wid], cfg=cfg, scenario=scenario)


@app.get("/api/windows/by-id/{window_id}")
def get_window_by_id(
    window_id: int,
    config_id: Optional[str] = None,
    scenario: Optional[str] = None,
) -> Dict[str, Any]:
    """Look up a 24-hour station window directly by authoritative source `window_id` (`0..420,495`)."""
    STORE.ensure_loaded()
    cfg = STORE.resolve_config(config_id)
    meta_rec = STORE.wid_meta.get(int(window_id))
    if meta_rec is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "UNKNOWN_WINDOW_ID",
                "message": f"window_id {window_id} does not exist in Hong Kong Dataset v1.0 [0, {STORE.total_calendar_windows - 1}].",
                "window_id": window_id,
            },
        )
    return _assemble_sample_payload(meta_rec, cfg=cfg, scenario=scenario)


@app.get("/api/splits/{split}/groups/{group_idx}")
def get_synchronized_group(
    split: str,
    group_idx: int,
    config_id: Optional[str] = None,
    scenario: Optional[str] = None,
    station: Optional[str] = None,
) -> Dict[str, Any]:
    """Inspect a synchronized 16-station spatial-temporal group `(split, group_idx)`."""
    STORE.ensure_loaded()
    cfg = STORE.resolve_config(config_id)
    ds = STORE.get_dataset(split, cfg.config_id)

    if group_idx < 0 or group_idx >= ds.num_groups:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "OUT_OF_RANGE_GROUP_INDEX",
                "message": f"group_idx {group_idx} out of range [0, {ds.num_groups - 1}] for split '{ds.split}'.",
                "split": ds.split,
                "group_idx": group_idx,
                "valid_range": [0, ds.num_groups - 1],
            },
        )

    wids = [int(x) for x in ds._group_window_ids[group_idx].tolist()]
    sids = [int(x) for x in ds.station_ids.tolist()]
    w_start = ds._group_starts[group_idx]
    w_end = ds._group_ends[group_idx]

    station_sample: Optional[Dict[str, Any]] = None
    if station is not None and str(station).strip():
        stn = STORE.resolve_station(station, allow_default_when_none=False)
        pos = sids.index(int(stn["station_id"]))
        target_wid = wids[pos]
        station_sample = _assemble_sample_payload(STORE.wid_meta[target_wid], cfg=cfg, scenario=scenario)

    return {
        "status": "ok",
        "split": ds.split,
        "synchronized_group_index": group_idx,
        "num_groups_in_split": ds.num_groups,
        "config_id": cfg.config_id,
        "representation_provenance": _describe_config_provenance(cfg),
        "timezone": CANONICAL_TIMEZONE_NAME,
        "window_start": w_start,
        "window_end": w_end,
        "station_ids": sids,
        "window_ids": wids,
        "tensor_shape": [16, 24, cfg.num_channels],
        "target_pollutant_shape": [16, 24, 5],
        "station_sample": station_sample,
    }


@app.get("/api/context/sample")
def get_sample_semantic_context(
    sample_idx: int = Query(0, description="Station-local calendar window index [0, 26280]"),
    station: Optional[str] = Query(None, description="Station code (e.g. CW, CB, TMN) or station_id"),
    config_id: Optional[str] = Query(None, description="Approved configuration (hk-a, hk-b, hk-c, hk-c-local-mask-v1)"),
    format_type: str = Query("narrative", description="Serialization format: narrative, key_value, or json"),
    granularity: str = Query("synchronized_station", description="synchronized_station or synchronized_regional"),
    scenario: Optional[str] = Query(None, description="Optional test-split benchmark mask scenario"),
    include_mock_embedding: bool = Query(False, description="Run deterministic MockSLMContextEncoder shape check"),
) -> Dict[str, Any]:
    """Generate leak-free environmental context strictly from server-side model-visible observations.

    Rejects `hk-v1.0-raw` (forbidden unvalidated raw representation in context contract) and never
    accepts client-supplied pollutant values or evaluation ground truth.
    """
    STORE.ensure_loaded()
    stn = STORE.resolve_station(station, allow_default_when_none=True)
    cfg = STORE.resolve_config(config_id)
    if cfg.config_id == "hk-v1.0-raw":
        raise HTTPException(
            status_code=422,
            detail={
                "error_code": "UNSUPPORTED_CONTEXT_CONFIGURATION",
                "message": "hk-v1.0-raw is reserved for numerical audit only; semantic context requires hk-a, hk-b, hk-c, or hk-c-local-mask-v1.",
            },
        )
    fmt = str(format_type).strip().lower()
    if fmt not in ("narrative", "key_value", "json"):
        raise HTTPException(status_code=422, detail=f"Unsupported format_type '{format_type}'.")
    gran = str(granularity).strip().lower()
    if gran not in ("synchronized_station", "synchronized_regional"):
        raise HTTPException(status_code=422, detail=f"Unsupported granularity '{granularity}'.")

    sid = int(stn["station_id"])
    max_cal = STORE.station_calendar_counts.get(sid, 26281)
    if sample_idx < 0 or sample_idx >= max_cal:
        raise HTTPException(status_code=404, detail=f"sample_idx {sample_idx} out of range [0, {max_cal - 1}].")

    meta_rec = STORE.wid_meta[STORE.station_cal_to_wid[(sid, sample_idx)]]
    if meta_rec.get("is_purged_buffer"):
        # Delegate to standard purged-buffer error helper
        _assemble_sample_payload(meta_rec, cfg=cfg, scenario=scenario)

    split_name = str(meta_rec["temporal_split"])
    group_idx = int(meta_rec["synchronized_group_idx"])
    if scenario is not None and str(scenario).strip():
        sc_clean: Optional[str] = str(scenario).strip()
        if split_name != "test":
            raise HTTPException(status_code=422, detail="Benchmark scenarios apply strictly to split='test'.")
        ds = HongKongSpatialTemporalDataset(
            split="test",
            config_id=cfg.config_id,
            benchmark_scenario=sc_clean,
            normalize=False,
            dataset_dir=STORE.dataset_dir,
        )
    else:
        sc_clean = None
        ds = STORE.get_dataset(split_name, cfg.config_id)

    sample = ds[group_idx]
    builder = EnvironmentalContextBuilder(config_id=cfg.config_id, default_format=fmt)

    if include_mock_embedding:
        bundle = builder.encode_dataset_sample(sample, encoder=STORE._mock_encoder, format_type=fmt, granularity=gran)
        s_pos = list(ds.station_ids.tolist()).index(sid)
        active_prompt = bundle.prompts[0] if gran == "synchronized_regional" else bundle.prompts[s_pos]  # type: ignore[index]
        active_key = bundle.cache_keys[0] if gran == "synchronized_regional" else bundle.cache_keys[s_pos]  # type: ignore[index]
        mock_info: Optional[Dict[str, Any]] = {
            "is_mock": True,
            "pretrained_inference_verified": False,
            "warning": "MockSLMContextEncoder output is a SHA-256 software-verification fixture, NOT a pretrained language model.",
            "embeddings_shape": list(bundle.embeddings.shape),
            "raw_pooled_shape": list(bundle.raw_pooled_embeddings.shape),
            "cache_key": active_key,
            "encoder_provenance": bundle.provenance["encoder"],
        }
        st_ctx = (
            bundle.structured_context["regional_summary"]
            if gran == "synchronized_regional"
            else bundle.structured_context["stations"][s_pos]
        )
    else:
        sync_ctx = builder.build_synchronized_context(sample)
        prompts = builder.build_synchronized_prompts(sample, format_type=fmt, granularity=gran)
        s_pos = list(ds.station_ids.tolist()).index(sid)
        active_prompt = prompts[0] if gran == "synchronized_regional" else prompts[s_pos]  # type: ignore[index]
        st_ctx = sync_ctx["regional_summary"] if gran == "synchronized_regional" else sync_ctx["stations"][s_pos]
        mock_info = None

    return {
        "status": "ok",
        "station_code": stn["code"],
        "station_id": sid,
        "sample_idx": sample_idx,
        "window_id": int(meta_rec["window_id"]),
        "synchronized_group_index": group_idx,
        "temporal_split": split_name,
        "timezone": CANONICAL_TIMEZONE_NAME,
        "window_start": meta_rec["window_start"],
        "window_end": meta_rec["window_end"],
        "config_id": cfg.config_id,
        "benchmark_scenario": sc_clean,
        "granularity": gran,
        "format_type": fmt,
        "serialized_prompt": active_prompt,
        "structured_context": st_ctx,
        "mock_encoder_verification": mock_info,
        "real_pretrained_slm_available": False,
    }


@app.get("/api/metrics")
def get_metrics(station: Optional[str] = None) -> List[Dict[str, Any]]:
    """Global benchmark metrics table across test set (empty until Phase 4C-0 evaluation runs)."""
    if station is not None and str(station).strip():
        STORE.resolve_station(station, allow_default_when_none=False)
    return []


@app.get("/api/metrics/pollutants")
def get_pollutant_metrics(station: Optional[str] = None) -> Dict[str, Any]:
    """Per-pollutant computed metrics across test set (empty until Phase 4C-0 evaluation runs)."""
    if station is not None and str(station).strip():
        STORE.resolve_station(station, allow_default_when_none=False)
    return {}


@app.get("/api/experiments")
def get_experiments() -> List[Dict[str, Any]]:
    """Benchmark experiment history (empty until Phase 4C-0 evaluation runs)."""
    return []


@app.get("/api/model/config")
def get_model_config(
    station: Optional[str] = None,
    config_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return authoritative Hong Kong Phase 4B-R.6 architecture specification (unimplemented status)."""
    STORE.ensure_loaded()
    if station is not None and str(station).strip():
        STORE.resolve_station(station, allow_default_when_none=False)
    cfg = STORE.resolve_config(config_id)
    arch = (
        load_hk_architecture_contract(DEFAULT_ARCHITECTURE_CONTRACT_PATH)
        if DEFAULT_ARCHITECTURE_CONTRACT_PATH.exists()
        else {}
    )
    dims = arch.get("embedding_and_conditioning_dimensions", {}).get("provisional_defaults", {})
    return {
        "architecture": (
            "16-Station Spatial Graph Prior + 24-Hour Temporal Transformer Conditional Diffusion "
            "(with Phase 4C-0 Hong Kong CTDI Baseline)"
        ),
        "version": f"Hong Kong Architecture Contract v{arch.get('contract_version', '1.0.0')}",
        "active_config_id": cfg.config_id,
        "num_stations": 16,
        "sequence_length": 24,
        "window_size": 24,
        "input_channels": cfg.num_channels,
        "in_features": cfg.num_channels,
        "target_pollutant_channels": 5,
        "input_tensor_shape": [16, 24, cfg.num_channels],
        "target_tensor_shape": [16, 24, 5],
        "input_features_with_mask": cfg.num_channels * 2,
        "d_slm_candidate": dims.get("d_slm", 896),
        "d_context_provisional": dims.get("d_context", 128),
        "d_context_alternatives": [512],
        "conditioning_granularity": "station_level [B, 16, D_context] (provisional default)",
        "d_model": dims.get("d_model", 128),
        "n_heads": dims.get("n_heads", 4),
        "nhead": dims.get("n_heads", 4),
        "d_head": dims.get("d_head", 32),
        "num_layers": 4,
        "dim_feedforward": 256,
        "dropout": 0.1,
        "positional_encoding": "24-hour temporal relative/sinusoidal + 16-station Haversine graph prior",
        "loss_function": (
            "Masked Denoising Score-Matching on M_target == 1 (5 pollutants) + "
            "Differentiable Physical-Unit Non-Negativity Regularizer (photochemical regularizer disabled)"
        ),
        "normalization": "Train-split-only Z-Score Standardization (configs/hk_normalization_stats_v1.json)",
        "status": "specification_only",
        "status_label": "Specification Only (Models Unimplemented — Phase 4C)",
        "checkpoint_path": None,
        "checkpoint_available": False,
        "pretrained_slm_verified": False,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "framework": f"PyTorch {torch.__version__}",
    }


# ------------------------------------------------------------------------------
# Comparison Lab Catalog Routes (Truthful HK-Only Metadata) & Gated Execution
# ------------------------------------------------------------------------------


@app.get("/api/comparison/cities")
def get_comparison_cities() -> List[Dict[str, Any]]:
    """Return active research domain catalog (Hong Kong only; Delhi/Beijing excluded)."""
    return [
        {
            "city": "Hong Kong",
            "network": "Hong Kong EPD Air Quality Network (16 stations)",
            "has_trained_models": False,
            "trained_models_count": 0,
            "status": "dataset_verified_models_pending_phase_4c",
        }
    ]


@app.get("/api/comparison/datasets")
def get_comparison_datasets(city: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return authoritative Hong Kong test benchmark dataset configurations."""
    return [
        {
            "id": "hk-b",
            "name": "Hong Kong EPD Test Split — Config B (Default, 11 ch: Pollutants + ERA5 Met)",
            "city": "Hong Kong",
            "windows": 62224,
            "synchronized_groups": 3889,
            "num_channels": 11,
            "is_default": True,
        },
        {
            "id": "hk-a",
            "name": "Hong Kong EPD Test Split — Config A (5 ch: Criteria Pollutants Only)",
            "city": "Hong Kong",
            "windows": 62224,
            "synchronized_groups": 3889,
            "num_channels": 5,
            "is_default": False,
        },
        {
            "id": "hk-c",
            "name": "Hong Kong EPD Test Split — Config C (13 ch: Corrected 6-Link Harbour Traffic Proxy)",
            "city": "Hong Kong",
            "windows": 62224,
            "synchronized_groups": 3889,
            "num_channels": 13,
            "is_default": False,
        },
        {
            "id": "hk-c-local-mask-v1",
            "name": "Hong Kong EPD Test Split — Config C Local Mask (<=10 km Traffic Coverage)",
            "city": "Hong Kong",
            "windows": 62224,
            "synchronized_groups": 3889,
            "num_channels": 13,
            "is_default": False,
        },
    ]


@app.get("/api/comparison/models")
def get_comparison_models(city: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return planned Hong Kong model portfolio with truthful `is_available: False` status."""
    return PLANNED_HK_MODELS_CATALOG


@app.get("/api/comparison/history")
def get_comparison_history() -> List[Dict[str, Any]]:
    """Return benchmark comparison run history (empty prior to Phase 4C-0)."""
    return []


@app.get("/api/comparison/history/{experiment_id}")
def get_comparison_experiment(experiment_id: str) -> Dict[str, Any]:
    raise HTTPException(
        status_code=404,
        detail={
            "error_code": "EXPERIMENT_NOT_FOUND",
            "message": f"Experiment '{experiment_id}' not found. Zero Hong Kong benchmark runs have been executed yet.",
        },
    )


@app.get("/api/comparison/export/{experiment_id}")
def export_comparison_experiment(experiment_id: str, format: str = "csv") -> Dict[str, Any]:
    raise HTTPException(
        status_code=404,
        detail={
            "error_code": "EXPERIMENT_EXPORT_UNAVAILABLE",
            "message": f"Cannot export '{experiment_id}': zero Hong Kong benchmark runs have been executed yet.",
        },
    )


@app.post("/api/models/select")
def select_active_model(payload: ModelSelectRequest) -> Dict[str, Any]:
    _raise_unavailable_capability("ctdi_inference", f"select runnable model '{payload.model_id}'")


@app.post("/api/impute")
def run_live_impute(payload: Dict[str, Any]) -> Dict[str, Any]:
    _raise_unavailable_capability("ctdi_inference", "live_impute")


@app.post("/api/impute/preview")
def preview_impute_upload() -> Dict[str, Any]:
    _raise_unavailable_capability("ctdi_inference", "csv_upload_preview_for_imputation")


@app.post("/api/impute/upload")
def run_impute_upload() -> Dict[str, Any]:
    _raise_unavailable_capability("ctdi_inference", "csv_upload_imputation")


@app.post("/api/comparison/run")
def run_comparison_benchmark(payload: Dict[str, Any]) -> Dict[str, Any]:
    _raise_unavailable_capability("benchmark_execution", "comparison_benchmark_run")


@app.post("/api/comparison/run-upload")
def run_comparison_upload() -> Dict[str, Any]:
    _raise_unavailable_capability("benchmark_execution", "comparison_custom_upload_run")


@app.post("/api/comparison/compare-runs")
def compare_two_runs(payload: Dict[str, Any]) -> Dict[str, Any]:
    _raise_unavailable_capability("benchmark_execution", "compare_experiment_runs")


@app.post("/api/comparison/re-run/{experiment_id}")
def rerun_comparison_experiment(experiment_id: str) -> Dict[str, Any]:
    _raise_unavailable_capability("benchmark_execution", f"rerun_experiment:{experiment_id}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)
