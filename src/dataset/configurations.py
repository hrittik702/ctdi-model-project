"""Authoritative feature configurations and physical schema contracts for Hong Kong CTDI datasets.

Implements approved research decisions D01, D02, D03, D05, D06, D07, and D08:
- Default Hong Kong configuration: `hk-b` (11 channels: 5 pollutants + 6 ERA5 meteorology;
  zero dependency on unavailable upstream traffic archives).
- Baseline pollution-only configuration: `hk-a` (5 pollutant channels).
- Optional traffic-ablation configuration: `hk-c` (13 channels: pollutants + met + corrected
  6-link harbour tunnel proxy using `hk-traffic-double-aggregation-fix-v1`).
- Optional coverage-masked traffic variant: `hk-c-local-mask-v1` (masks remote stations > 10 km
  as unavailable without fabricating 0.0 values).
- Explicit historical audit view: `hk-v1.0-raw` (unmodified Dataset v1.0; never selected by default).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FROZEN_PACKAGE_DIR = PROJECT_ROOT / "data" / "final" / "CTDI_AirPollution_TrainingDataset_v1.0"
DEFAULT_CHANNEL_SCHEMA_PATH = FROZEN_PACKAGE_DIR / "metadata" / "channel_schema.csv"

DEFAULT_CONFIGURATION_ID = "hk-b"
SOURCE_DATASET_NAME = "CTDI_AirPollution_TrainingDataset_v1.0"
SOURCE_DATASET_VERSION = "1.0.0"

EXPECTED_SOURCE_CHANNEL_NAMES = [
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
]

EXPECTED_SOURCE_UNITS = {
    "pm25": "ug/m3",
    "pm10": "ug/m3",
    "no2": "ug/m3",
    "so2": "ug/m3",
    "o3": "ug/m3",
    "pressure": "hPa",
    "relative_humidity": "%",
    "temperature": "degC",
    "rainfall": "mm",
    "wind_direction": "degrees",
    "wind_speed": "m/s",
    "traffic_speed": "km/h",
    "traffic_congestion": "[0.0, 1.0]",
}

TEMPORAL_ALIGNMENT_CONTRACT: Dict[str, Any] = {
    "policy_name": "zero_hour_exact_join_v1",
    "approved_decision": "D06",
    "timezone": "Asia/Hong_Kong (UTC+8)",
    "join_shift_hours": 0,
    "revoked_policy": "2026-09-14 blanket +1h shift rule (t_met/traffic = t_aq + 1h) formally superseded by D06.",
    "source_semantics": {
        "air_quality_hkepd": "Interval-start timestamp t representing [t, t+1h) derived from 1-indexed HKEPD HOUR - 1.",
        "traffic_td_speedmap": "Interval-start timestamp t representing [t, t+1h) via hourly string flooring of sub-hourly snapshots.",
        "meteorology_era5_instantaneous": (
            "Instantaneous surface state at exact timestamp t (00 UTC = 08:00 HKT, 12 UTC = 20:00 HKT) "
            "for pressure, relative_humidity, temperature, wind_direction, and wind_speed."
        ),
        "meteorology_era5_rainfall": (
            "Accumulated precipitation over the preceding hour [t-1h, t] indexed at timestamp t "
            "(exhibiting ERA5 01/13 UTC = 09:00/21:00 HKT spin-up characteristics); retained at lag=0h "
            "as antecedent wet-scavenging context without shifting."
        ),
    },
    "causal_constraint_note": (
        "Retrospective 24-hour window imputation uses symmetric historical context within [t0, t0+23h]. "
        "Any future real-time causal forecasting setup must separately account for ERA5 reanalysis latency "
        "and interval-boundary availability."
    ),
}


def load_verified_source_channel_schema(schema_path: Optional[Path] = None) -> pd.DataFrame:
    """Load and validate frozen Dataset v1.0 channel_schema.csv against expected physical contract."""
    resolved = Path(schema_path) if schema_path is not None else DEFAULT_CHANNEL_SCHEMA_PATH
    if not resolved.exists():
        raise FileNotFoundError(f"Verified source channel schema not found: {resolved}")

    df = pd.read_csv(resolved).sort_values("channel_index").reset_index(drop=True)
    if list(df["channel_index"].astype(int)) != list(range(13)):
        raise ValueError(f"Expected contiguous channel indices 0..12, got {df['channel_index'].tolist()}")
    actual_names = df["channel_name"].astype(str).tolist()
    if actual_names != EXPECTED_SOURCE_CHANNEL_NAMES:
        raise ValueError(
            f"Source channel schema names mismatch: expected {EXPECTED_SOURCE_CHANNEL_NAMES}, got {actual_names}"
        )

    for _, row in df.iterrows():
        cname = str(row["channel_name"])
        unit = str(row["unit"])
        expected_unit = EXPECTED_SOURCE_UNITS[cname]
        if unit != expected_unit:
            raise ValueError(
                f"Unit mismatch for channel '{cname}': expected '{expected_unit}', found '{unit}'"
            )
    return df


def build_canonical_feature_schema(schema_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Construct machine-readable canonical feature schema metadata for all 13 physical channels."""
    df = load_verified_source_channel_schema(schema_path)

    metadata_overrides: Dict[str, Dict[str, Any]] = {
        "pm25": {
            "display_name": "PM2.5",
            "source_provider": "HKEPD 16 Continuous AQ Stations",
            "missingness_convention": "natural_missingness_preserved (M_natural=0 for NaN; target eligible when M_natural=1)",
            "role": "target",
            "temporal_semantics": "interval_start [t, t+1h)",
            "scientific_interpretation": "Fine particulate matter concentration (<2.5 um) in air.",
            "known_limitations": "10,657 natural raw hourly dropouts (~2.53%) preserved without pre-imputation.",
        },
        "pm10": {
            "display_name": "PM10",
            "source_provider": "HKEPD 16 Continuous AQ Stations",
            "missingness_convention": "natural_missingness_preserved (M_natural=0 for NaN; target eligible when M_natural=1)",
            "role": "target",
            "temporal_semantics": "interval_start [t, t+1h)",
            "scientific_interpretation": "Respirable suspended particulate matter (<10 um).",
            "known_limitations": "11,395 natural raw hourly dropouts (~2.71%) preserved.",
        },
        "no2": {
            "display_name": "NO2",
            "source_provider": "HKEPD 16 Continuous AQ Stations",
            "missingness_convention": "natural_missingness_preserved (M_natural=0 for NaN; target eligible when M_natural=1)",
            "role": "target",
            "temporal_semantics": "interval_start [t, t+1h)",
            "scientific_interpretation": "Nitrogen dioxide primary/photochemical pollutant.",
            "known_limitations": "11,651 natural raw hourly dropouts (~2.77%) preserved.",
        },
        "so2": {
            "display_name": "SO2",
            "source_provider": "HKEPD 16 Continuous AQ Stations",
            "missingness_convention": "natural_missingness_preserved (M_natural=0 for NaN; target eligible when M_natural=1)",
            "role": "target",
            "temporal_semantics": "interval_start [t, t+1h)",
            "scientific_interpretation": "Sulphur dioxide shipping/industrial/combustion tracer.",
            "known_limitations": "11,056 natural raw hourly dropouts (~2.63%) preserved.",
        },
        "o3": {
            "display_name": "O3",
            "source_provider": "HKEPD 16 Continuous AQ Stations (note: never CO)",
            "missingness_convention": "natural_missingness_preserved (M_natural=0 for NaN; target eligible when M_natural=1)",
            "role": "target",
            "temporal_semantics": "interval_start [t, t+1h)",
            "scientific_interpretation": "Ground-level secondary photochemical ozone (anti-correlated with NOx titration).",
            "known_limitations": "11,117 natural raw hourly dropouts (~2.64%) preserved.",
        },
        "pressure": {
            "display_name": "Surface Pressure",
            "source_provider": "ECMWF ERA5 via Open-Meteo at 16 station coordinates",
            "missingness_convention": "complete_exogenous (0 natural NaNs)",
            "role": "auxiliary",
            "temporal_semantics": "instantaneous state at exact timestamp t",
            "scientific_interpretation": "Synoptic high/low pressure indicator governing inversion and regional stagnation.",
            "known_limitations": "0.1-0.25 deg reanalysis resolution groups adjacent harbour stations similarly.",
        },
        "relative_humidity": {
            "display_name": "Relative Humidity",
            "source_provider": "ECMWF ERA5 via Open-Meteo at 16 station coordinates",
            "missingness_convention": "complete_exogenous (0 natural NaNs)",
            "role": "auxiliary",
            "temporal_semantics": "instantaneous state at exact timestamp t",
            "scientific_interpretation": "Atmospheric moisture driving hygroscopic aerosol growth and wet/photochemical regimes.",
            "known_limitations": "Reanalysis surface estimate rather than 47 HKO AWS gauges.",
        },
        "temperature": {
            "display_name": "Temperature (2m)",
            "source_provider": "ECMWF ERA5 via Open-Meteo at 16 station coordinates",
            "missingness_convention": "complete_exogenous (0 natural NaNs)",
            "role": "auxiliary",
            "temporal_semantics": "instantaneous state at exact timestamp t",
            "scientific_interpretation": "Ambient dry-bulb temperature modulating boundary-layer mixing and ozone kinetics.",
            "known_limitations": "Urban canyon micro-scale heat island smoothed by reanalysis grid.",
        },
        "rainfall": {
            "display_name": "Rainfall",
            "source_provider": "ECMWF ERA5 via Open-Meteo at 16 station coordinates",
            "missingness_convention": "complete_exogenous (0 natural NaNs; 68.16% exact zeros)",
            "role": "auxiliary",
            "temporal_semantics": "preceding-hour accumulation [t-1h, t] indexed at t",
            "scientific_interpretation": "Wet deposition / aerosol washout proxy substituting publicly unrecoverable CTDI visibility (D07 prior / D06 current).",
            "known_limitations": "Zero-inflated (skew=14.88); optional log1p+z-score transform supported; differs from private HKO visibility.",
        },
        "wind_direction": {
            "display_name": "Wind Direction (10m)",
            "source_provider": "ECMWF ERA5 via Open-Meteo at 16 station coordinates",
            "missingness_convention": "complete_exogenous (0 natural NaNs)",
            "role": "auxiliary",
            "temporal_semantics": "instantaneous bearing at exact timestamp t",
            "scientific_interpretation": "Monsoon flow azimuth distinguishing Pearl River Delta continental outflow vs South China Sea maritime air.",
            "known_limitations": "Periodic circular variable [0, 360] deg; standard z_score kept for tensor compatibility while sin/cos ablation supported.",
        },
        "wind_speed": {
            "display_name": "Wind Speed (10m)",
            "source_provider": "ECMWF ERA5 via Open-Meteo at 16 station coordinates",
            "missingness_convention": "complete_exogenous (0 natural NaNs)",
            "role": "auxiliary",
            "temporal_semantics": "instantaneous speed magnitude at exact timestamp t",
            "scientific_interpretation": "Horizontal dispersion intensity; canonical physical unit is strictly m/s (Decision D07).",
            "known_limitations": "Historical prose incorrectly stated km/h; binary tensors store m/s directly.",
        },
        "traffic_speed": {
            "display_name": "Harbour Traffic Speed Proxy",
            "source_provider": "HK TD 1st Gen Speedmap (6 Cross-Harbour Tunnel links IDW p=2)",
            "missingness_convention": "archive_gaps_preserved (2,416 natural station-hour NaNs across splits)",
            "role": "auxiliary",
            "temporal_semantics": "interval_start [t, t+1h) hourly mean of ~2-min snapshots",
            "scientific_interpretation": "Regional harbour-corridor speed proxy (NOT station-local across rural/NT stations; Decision D05).",
            "known_limitations": (
                "Only 6/632 links geolocated; v1.0 raw contains 36 doubled month-boundary timestamps (up to 154.54 km/h), "
                "corrected at runtime by hk-traffic-double-aggregation-fix-v1 to [34.76, 77.91] km/h."
            ),
        },
        "traffic_congestion": {
            "display_name": "Harbour Traffic Congestion Proxy",
            "source_provider": "HK TD 1st Gen Speedmap (6 Cross-Harbour Tunnel links IDW p=2)",
            "missingness_convention": "archive_gaps_preserved (2,416 natural station-hour NaNs across splits)",
            "role": "auxiliary",
            "temporal_semantics": "interval_start [t, t+1h) hourly mean of ordinal saturation (GOOD=0, AVG=0.5, BAD=1.0)",
            "scientific_interpretation": "Macro harbour-tunnel congestion index correlated with urban NO2 (+0.23 at Mong Kok) but uninformative at Tap Mun (+0.002).",
            "known_limitations": (
                "Same 6/632 harbour proxy scope as traffic_speed; v1.0 raw reaches 0.8351 due to 36 doubled timestamps, "
                "repaired at runtime to [0.0000, 0.5367]."
            ),
        },
    }

    records: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        cname = str(row["channel_name"])
        ovr = metadata_overrides[cname]
        records.append({
            "channel_index": int(row["channel_index"]),
            "canonical_name": cname,
            "display_name": ovr["display_name"],
            "feature_category": str(row["group"]),
            "source_provider": ovr["source_provider"],
            "physical_unit": str(row["unit"]),
            "stored_representation": "unnormalized float32 physical values on disk (runtime normalization applied explicitly)",
            "normalization_strategy": (
                "z_score (primary); optional log1p before z_score for rainfall; sin/cos ablation for wind_direction"
                if cname in ("rainfall", "wind_direction")
                else "z_score (train-only fit on unique station-hours)"
            ),
            "missingness_convention": ovr["missingness_convention"],
            "role": ovr["role"],
            "is_target": ovr["role"] == "target",
            "is_auxiliary": ovr["role"] == "auxiliary",
            "temporal_semantics": ovr["temporal_semantics"],
            "scientific_interpretation": ovr["scientific_interpretation"],
            "known_limitations": ovr["known_limitations"],
        })
    return records


@dataclass(frozen=True)
class FeatureConfiguration:
    """Authoritative specification of a derived Hong Kong dataset feature configuration."""

    config_id: str
    config_version: str
    source_dataset_version: str
    feature_names: Tuple[str, ...]
    source_channel_indices: Tuple[int, ...]
    target_pollutant_names: Tuple[str, ...]
    target_indices: Tuple[int, ...]
    auxiliary_names: Tuple[str, ...]
    auxiliary_indices: Tuple[int, ...]
    physical_units: Tuple[str, ...]
    feature_categories: Tuple[str, ...]
    applied_transformations: Tuple[str, ...]
    normalization_key: str
    requires_traffic: bool
    is_default: bool
    is_experimental_variant: bool
    is_historical_unmodified: bool
    spatial_metadata_required: bool
    intended_purpose: str
    known_limitations: Tuple[str, ...]
    optional_variants: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def num_channels(self) -> int:
        return len(self.feature_names)

    @property
    def num_targets(self) -> int:
        return len(self.target_pollutant_names)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["num_channels"] = self.num_channels
        d["num_targets"] = self.num_targets
        return d


def build_configuration_registry(schema_path: Optional[Path] = None) -> Dict[str, FeatureConfiguration]:
    """Construct validated configuration registry anchored to verified source channel_schema.csv."""
    schema_records = build_canonical_feature_schema(schema_path)
    by_name = {rec["canonical_name"]: rec for rec in schema_records}
    target_names = tuple(rec["canonical_name"] for rec in schema_records if rec["is_target"])
    target_src_idx = tuple(rec["channel_index"] for rec in schema_records if rec["is_target"])
    if target_names != ("pm25", "pm10", "no2", "so2", "o3") or target_src_idx != (0, 1, 2, 3, 4):
        raise ValueError(f"Unexpected target pollutant contract: {target_names} at {target_src_idx}")

    met_names = tuple(rec["canonical_name"] for rec in schema_records if rec["feature_category"] == "meteorology")
    traffic_names = tuple(rec["canonical_name"] for rec in schema_records if rec["feature_category"] == "traffic")

    def _make_cfg(
        *,
        config_id: str,
        selected_names: Tuple[str, ...],
        applied_transformations: Tuple[str, ...],
        normalization_key: str,
        requires_traffic: bool,
        is_default: bool,
        is_experimental_variant: bool,
        is_historical_unmodified: bool,
        intended_purpose: str,
        known_limitations: Tuple[str, ...],
        optional_variants: Tuple[str, ...] = (),
    ) -> FeatureConfiguration:
        src_indices = tuple(int(by_name[n]["channel_index"]) for n in selected_names)
        tgt_pos = tuple(i for i, n in enumerate(selected_names) if n in target_names)
        aux_names = tuple(n for n in selected_names if n not in target_names)
        aux_pos = tuple(i for i, n in enumerate(selected_names) if n not in target_names)
        units = tuple(str(by_name[n]["physical_unit"]) for n in selected_names)
        cats = tuple(str(by_name[n]["feature_category"]) for n in selected_names)
        return FeatureConfiguration(
            config_id=config_id,
            config_version="1.0.0",
            source_dataset_version=SOURCE_DATASET_VERSION,
            feature_names=selected_names,
            source_channel_indices=src_indices,
            target_pollutant_names=target_names,
            target_indices=tgt_pos,
            auxiliary_names=aux_names,
            auxiliary_indices=aux_pos,
            physical_units=units,
            feature_categories=cats,
            applied_transformations=applied_transformations,
            normalization_key=normalization_key,
            requires_traffic=requires_traffic,
            is_default=is_default,
            is_experimental_variant=is_experimental_variant,
            is_historical_unmodified=is_historical_unmodified,
            spatial_metadata_required=True,
            intended_purpose=intended_purpose,
            known_limitations=known_limitations,
            optional_variants=optional_variants,
        )

    return {
        "hk-a": _make_cfg(
            config_id="hk-a",
            selected_names=target_names,
            applied_transformations=(),
            normalization_key="hk-a",
            requires_traffic=False,
            is_default=False,
            is_experimental_variant=False,
            is_historical_unmodified=False,
            intended_purpose="Pollution-only Hong Kong comparative baseline (5 target pollutants, mirrors CTDI Dataset A).",
            known_limitations=(
                "Excludes meteorological and urban traffic covariates.",
                "Maintains identical 16-station targets, splits, and benchmark eligibility as hk-b and hk-c.",
            ),
        ),
        "hk-b": _make_cfg(
            config_id="hk-b",
            selected_names=target_names + met_names,
            applied_transformations=(),
            normalization_key="hk-b",
            requires_traffic=False,
            is_default=True,
            is_experimental_variant=False,
            is_historical_unmodified=False,
            intended_purpose="Default primary Hong Kong multimodal configuration (5 pollutants + 6 ERA5 meteorology channels; Decision D01).",
            known_limitations=(
                "Traffic channels excluded to prevent 6-link harbour proxy bias and remove dependency on external 36-month traffic archive.",
                "Channel 8 is ERA5 preceding-hour rainfall (mm) rather than private HKO AWS visibility.",
                "Canonical wind_speed unit is m/s (Decision D07).",
            ),
        ),
        "hk-c": _make_cfg(
            config_id="hk-c",
            selected_names=target_names + met_names + traffic_names,
            applied_transformations=("hk-traffic-double-aggregation-fix-v1",),
            normalization_key="hk-c",
            requires_traffic=True,
            is_default=False,
            is_experimental_variant=False,
            is_historical_unmodified=False,
            intended_purpose="Optional traffic-ablation Hong Kong configuration (13 channels with S02 month-boundary runtime fix; Decision D03/D04).",
            known_limitations=(
                "Traffic channels reflect a 6-link Cross-Harbour/Eastern/Western harbour tunnel IDW proxy (626/632 links unlocated); NOT station-local (D05).",
                "hk-traffic-double-aggregation-fix-v1 divides 36 identified doubled timestamps by 2.0 based on Phase 4B-R.4A empirical reconstruction, "
                "not full independent re-extraction from unavailable 36-month raw ZIP archives (D04/D11).",
            ),
            optional_variants=("hk-c-local-mask-v1",),
        ),
        "hk-c-local-mask-v1": _make_cfg(
            config_id="hk-c-local-mask-v1",
            selected_names=target_names + met_names + traffic_names,
            applied_transformations=(
                "hk-traffic-double-aggregation-fix-v1",
                "hk-local-radius-traffic-mask-v1",
            ),
            normalization_key="hk-c-local-mask-v1",
            requires_traffic=True,
            is_default=False,
            is_experimental_variant=True,
            is_historical_unmodified=False,
            intended_purpose="Experimental variant of hk-c masking traffic as unavailable at the 5 remote stations (>10 km from harbour links; Decision D05).",
            known_limitations=(
                "Coverage-masked global harbour proxy ONLY: unmasked stations still blend the 6 harbour tunnel links via global IDW weights, "
                "NOT a true 632-link local-radius IDW reconstruction (which cannot be computed without upstream link coordinates).",
                "Stations outside 10 km (69, 70, 76, 78, 82) carry NaN traffic and auxiliary availability mask = 0 (never fabricated 0.0).",
            ),
        ),
        "hk-v1.0-raw": _make_cfg(
            config_id="hk-v1.0-raw",
            selected_names=target_names + met_names + traffic_names,
            applied_transformations=(),
            normalization_key="hk-v1.0-raw",
            requires_traffic=True,
            is_default=False,
            is_experimental_variant=False,
            is_historical_unmodified=True,
            intended_purpose="Historical audit-only unmodified view of frozen Dataset v1.0 (contains S02 2.0x traffic doubling; DO NOT USE as primary benchmark).",
            known_limitations=(
                "Contains 36 uncorrected month-boundary doubled traffic timestamps (up to 154.54 km/h speed and 0.8351 congestion).",
                "Retained strictly for historical audit reproducibility against SHA256SUMS.",
            ),
        ),
    }


def resolve_configuration(
    config_id: Optional[str] = None,
    *,
    schema_path: Optional[Path] = None,
) -> FeatureConfiguration:
    """Resolve configuration by ID, defaulting strictly to 'hk-b' when config_id is None."""
    registry = build_configuration_registry(schema_path=schema_path)
    target_id = DEFAULT_CONFIGURATION_ID if config_id is None else str(config_id).strip()
    if target_id not in registry:
        valid = sorted(registry.keys())
        raise ValueError(f"Unknown dataset configuration '{config_id}'. Supported configurations: {valid}")
    return registry[target_id]
