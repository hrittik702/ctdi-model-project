/**
 * CTDI Air Imputation Studio - Canonical Dataset & Architecture Contract
 *
 * Reconciled in Phase 4B-R.6 against:
 * - configs/hong_kong_dataset_contract.json (Default: hk-b, 11 channels)
 * - configs/hk_spatial_contract_v1.json (16 Hong Kong EPD stations)
 * - configs/hk_context_contract_v1.json (Context Schema v2.1)
 * - configs/hk_architecture_contract_v1.json (Architecture Contract v1.0)
 */

export const DEFAULT_CONFIG_ID = 'hk-b';

export const SHA256SUMS_MANIFEST_DIGEST =
  'bed6e3412a7c0f1287d769c125a4bd774befccadfa28a47d609a4ef2eae6f6fc';

export const DATASET_METADATA = {
  version: '1.0.0',
  name: 'CTDI Air Pollution Training Dataset v1.0',
  domain: 'Hong Kong Special Administrative Region',
  network: 'Hong Kong EPD Air Quality Network',
  timezone: 'Asia/Hong_Kong (UTC+08:00)',
  default_config_id: DEFAULT_CONFIG_ID,
  spatial_resolution: '16 Monitoring Stations (13 General + 3 Roadside)',
  temporal_coverage: {
    start: '2019-01-01 00:00:00',
    end: '2021-12-31 23:00:00',
    total_physical_hours: 26304,
    total_station_hours: 420864,
    calendar_days: 1096
  },
  windowing: {
    window_hours: 24,
    stride_hours: 1,
    total_windows: 420496,
    retained_windows: 418992,
    purged_buffer_windows: 1504
  },
  splits: {
    train: {
      name: 'Train',
      start: '2019-01-01 00:00:00',
      end: '2021-02-05 23:00:00',
      windows: 294160,
      synchronized_groups: 18385,
      percentage: 69.96,
      missing_pct: 2.57,
      description: 'Primary chronological training split (25 months)'
    },
    buffer_train_val: {
      name: 'Purged Buffer (Train-Val)',
      windows: 752,
      station_windows: 47,
      percentage: 0.18,
      description: '24h calendar buffer (2021-02-06, 25h physical gap) to eliminate leakage'
    },
    validation: {
      name: 'Validation',
      start: '2021-02-07 00:00:00',
      end: '2021-07-20 23:00:00',
      windows: 62608,
      synchronized_groups: 3913,
      percentage: 14.89,
      missing_pct: 2.96,
      description: 'Chronological validation split (5.5 months)'
    },
    buffer_val_test: {
      name: 'Purged Buffer (Val-Test)',
      windows: 752,
      station_windows: 47,
      percentage: 0.18,
      description: '24h calendar buffer (2021-07-21, 25h physical gap) to eliminate leakage'
    },
    test: {
      name: 'Test',
      start: '2021-07-22 00:00:00',
      end: '2021-12-31 23:00:00',
      windows: 62224,
      synchronized_groups: 3889,
      percentage: 14.80,
      missing_pct: 2.75,
      description: 'Chronological test split (5.3 months, benchmark evaluated)'
    }
  },
  missingness: {
    total_pollutant_missing_cells: 1335723,
    overall_missing_pct: 2.66,
    natural_missingness_preserved: true,
    benchmark_masks_count: 12
  }
};

/** Approved Hong Kong Dataset Configurations (Step M) */
export const DATASET_CONFIGURATIONS = [
  {
    config_id: 'hk-b',
    short_label: 'Config B (11ch · Default)',
    num_channels: 11,
    is_default: true,
    is_historical_unmodified_raw: false,
    feature_ids: [
      'pm25', 'pm10', 'no2', 'so2', 'o3',
      'pressure', 'relative_humidity', 'temperature', 'rainfall', 'wind_direction', 'wind_speed'
    ],
    traffic_provenance: 'excluded_in_hk_b_default',
    scientific_summary: 'Default primary Hong Kong configuration (5 criteria pollutants + 6 ERA5 meteorology; harbour traffic proxy excluded).'
  },
  {
    config_id: 'hk-a',
    short_label: 'Config A (5ch · Pollutants)',
    num_channels: 5,
    is_default: false,
    is_historical_unmodified_raw: false,
    feature_ids: ['pm25', 'pm10', 'no2', 'so2', 'o3'],
    traffic_provenance: 'excluded_in_hk_a',
    scientific_summary: 'Criteria pollutants only baseline (5 channels; meteorology and traffic excluded).'
  },
  {
    config_id: 'hk-c',
    short_label: 'Config C (13ch · Corrected Proxy)',
    num_channels: 13,
    is_default: false,
    is_historical_unmodified_raw: false,
    feature_ids: [
      'pm25', 'pm10', 'no2', 'so2', 'o3',
      'pressure', 'relative_humidity', 'temperature', 'rainfall', 'wind_direction', 'wind_speed',
      'traffic_speed', 'traffic_congestion'
    ],
    traffic_provenance: 'corrected_6_link_harbour_tunnel_idw_proxy_s02_applied',
    scientific_summary: '13-channel ablation with runtime month-boundary traffic double-aggregation fix (non-local 6-link harbour-tunnel proxy).'
  },
  {
    config_id: 'hk-c-local-mask-v1',
    short_label: 'Config C Local Mask (≤10km)',
    num_channels: 13,
    is_default: false,
    is_historical_unmodified_raw: false,
    feature_ids: [
      'pm25', 'pm10', 'no2', 'so2', 'o3',
      'pressure', 'relative_humidity', 'temperature', 'rainfall', 'wind_direction', 'wind_speed',
      'traffic_speed', 'traffic_congestion'
    ],
    traffic_provenance: 'corrected_and_10km_radius_masked_harbour_proxy_s02_s03_applied',
    scientific_summary: '13-channel sensitivity variant masking traffic to null at 5 remote stations >10 km from the 6 harbour links.'
  },
  {
    config_id: 'hk-v1.0-raw',
    short_label: 'Frozen v1.0 Raw (Audit Only)',
    num_channels: 13,
    is_default: false,
    is_historical_unmodified_raw: true,
    feature_ids: [
      'pm25', 'pm10', 'no2', 'so2', 'o3',
      'pressure', 'relative_humidity', 'temperature', 'rainfall', 'wind_direction', 'wind_speed',
      'traffic_speed', 'traffic_congestion'
    ],
    traffic_provenance: 'unmodified_frozen_v1_historical_raw_with_month_boundary_anomaly',
    scientific_summary: 'Unmodified Frozen Dataset v1.0 raw 13-channel tensor retained strictly for historical audit traceability.'
  }
];

/** 16 Hong Kong EPD Monitoring Stations with genuine coordinates */
export const HONG_KONG_STATIONS = [
  { id: 'CW', name: 'Central / Western', code: 'CW', station_id: 80, type: 'General', lat: 22.2848, lng: 114.1441, height_m: 16.0, district: 'Central and Western' },
  { id: 'E', name: 'Eastern', code: 'E', station_id: 73, type: 'General', lat: 22.2831, lng: 114.2190, height_m: 15.0, district: 'Eastern' },
  { id: 'KT', name: 'Kwun Tong', code: 'KT', station_id: 74, type: 'General', lat: 22.3107, lng: 114.2312, height_m: 15.0, district: 'Kwun Tong' },
  { id: 'SSP', name: 'Sham Shui Po', code: 'SSP', station_id: 66, type: 'General', lat: 22.3304, lng: 114.1591, height_m: 17.0, district: 'Sham Shui Po' },
  { id: 'KC', name: 'Kwai Chung', code: 'KC', station_id: 72, type: 'General', lat: 22.3569, lng: 114.1293, height_m: 13.0, district: 'Kwai Tsing' },
  { id: 'TW', name: 'Tsuen Wan', code: 'TW', station_id: 77, type: 'General', lat: 22.3715, lng: 114.1146, height_m: 17.0, district: 'Tsuen Wan' },
  { id: 'TKO', name: 'Tseung Kwan O', code: 'TKO', station_id: 83, type: 'General', lat: 22.3173, lng: 114.2596, height_m: 16.0, district: 'Sai Kung' },
  { id: 'YL', name: 'Yuen Long', code: 'YL', station_id: 70, type: 'General', lat: 22.4450, lng: 114.0227, height_m: 25.0, district: 'Yuen Long' },
  { id: 'TM', name: 'Tuen Mun', code: 'TM', station_id: 82, type: 'General', lat: 22.3911, lng: 113.9768, height_m: 27.0, district: 'Tuen Mun' },
  { id: 'TC', name: 'Tung Chung', code: 'TC', station_id: 78, type: 'General', lat: 22.2885, lng: 113.9431, height_m: 28.0, district: 'Islands' },
  { id: 'TP', name: 'Tai Po', code: 'TP', station_id: 69, type: 'General', lat: 22.4508, lng: 114.1644, height_m: 28.0, district: 'Tai Po' },
  { id: 'ST', name: 'Sha Tin', code: 'ST', station_id: 75, type: 'General', lat: 22.3764, lng: 114.1846, height_m: 25.0, district: 'Sha Tin' },
  { id: 'TMN', name: 'Tap Mun', code: 'TMN', station_id: 76, type: 'General (Rural Background)', lat: 22.4757, lng: 114.3619, height_m: 11.0, district: 'Tai Po' },
  { id: 'CB', name: 'Causeway Bay', code: 'CB', station_id: 71, type: 'Roadside', lat: 22.2801, lng: 114.1855, height_m: 3.0, district: 'Wan Chai' },
  { id: 'C', name: 'Central', code: 'C', station_id: 79, type: 'Roadside', lat: 22.2802, lng: 114.1606, height_m: 4.5, district: 'Central and Western' },
  { id: 'MK', name: 'Mong Kok', code: 'MK', station_id: 81, type: 'Roadside', lat: 22.3225, lng: 114.1685, height_m: 3.0, district: 'Yau Tsim Mong' }
];

/** Authoritative de-overlapped training-split empirical pollutant means (µg/m³) per station */
export const STATION_TRAIN_EMPIRICAL_MEANS = {
  CW: { 'PM2.5': 18.49, PM10: 28.45, NO2: 35.38, SO2: 3.95, O3: 59.41 },
  E: { 'PM2.5': 16.51, PM10: 30.04, NO2: 36.25, SO2: 2.03, O3: 58.59 },
  KT: { 'PM2.5': 18.49, PM10: 35.62, NO2: 44.89, SO2: 5.05, O3: 51.85 },
  SSP: { 'PM2.5': 16.31, PM10: 30.99, NO2: 47.4, SO2: 5.77, O3: 49.39 },
  KC: { 'PM2.5': 16.23, PM10: 26.47, NO2: 51.64, SO2: 7.23, O3: 44.09 },
  TW: { 'PM2.5': 17.8, PM10: 27.39, NO2: 41.91, SO2: 6.19, O3: 46.11 },
  TKO: { 'PM2.5': 14.75, PM10: 26.83, NO2: 26.37, SO2: 3.93, O3: 68.86 },
  YL: { 'PM2.5': 18.12, PM10: 34.57, NO2: 38.64, SO2: 5.16, O3: 48.48 },
  TM: { 'PM2.5': 22.71, PM10: 38.74, NO2: 44.76, SO2: 4.71, O3: 49.41 },
  TC: { 'PM2.5': 17.21, PM10: 28.61, NO2: 30.97, SO2: 4.97, O3: 55.42 },
  TP: { 'PM2.5': 18.27, PM10: 28.31, NO2: 33.75, SO2: 3.66, O3: 60.22 },
  ST: { 'PM2.5': 16.0, PM10: 27.27, NO2: 30.76, SO2: 5.93, O3: 59.17 },
  TMN: { 'PM2.5': 15.99, PM10: 28.71, NO2: 9.86, SO2: 4.84, O3: 76.14 },
  CB: { 'PM2.5': 25.34, PM10: 40.73, NO2: 75.02, SO2: 5.45, O3: 29.75 },
  C: { 'PM2.5': 20.69, PM10: 33.58, NO2: 74.53, SO2: 5.35, O3: 35.41 },
  MK: { 'PM2.5': 21.45, PM10: 32.87, NO2: 76.34, SO2: 3.96, O3: 31.35 }
};

export const STATION_MISSING_RATE_PCT = {
  SSP: 3.2, TP: 1.89, YL: 3.15, CB: 2.79, KC: 2.4, E: 2.75, KT: 3.2, ST: 3.62,
  TMN: 3.48, TW: 3.02, TC: 3.06, C: 2.23, CW: 1.82, MK: 2.1, TM: 1.95, TKO: 1.83
};

export const GENERAL_EMPIRICAL_MEANS = { 'PM2.5': 17.46, PM10: 30.14, NO2: 36.4, SO2: 4.88, O3: 55.94 };
export const ROADSIDE_EMPIRICAL_MEANS = { 'PM2.5': 22.48, PM10: 35.7, NO2: 75.29, SO2: 4.92, O3: 32.19 };

/** 13 Canonical Source Channels in strict index ordering */
export const CANONICAL_CHANNELS = [
  { index: 0, id: 'pm25', name: 'PM2.5', label: 'PM2.5', unit: 'µg/m³', category: 'air_quality', group: 'Criteria Pollutants', desc: 'Fine Particulate Matter (<2.5 µm)', mean: 18.4007, std: 12.5468, min: 0.0, max: 167.0 },
  { index: 1, id: 'pm10', name: 'PM10', label: 'PM10', unit: 'µg/m³', category: 'air_quality', group: 'Criteria Pollutants', desc: 'Respirable Suspended Particulates (<10 µm)', mean: 31.1885, std: 20.0397, min: 0.0, max: 241.0 },
  { index: 2, id: 'no2', name: 'NO2', label: 'NO2', unit: 'µg/m³', category: 'air_quality', group: 'Criteria Pollutants', desc: 'Nitrogen Dioxide', mean: 43.7296, std: 32.0178, min: 0.0, max: 366.0 },
  { index: 3, id: 'so2', name: 'SO2', label: 'SO2', unit: 'µg/m³', category: 'air_quality', group: 'Criteria Pollutants', desc: 'Sulphur Dioxide', mean: 4.8857, std: 2.9916, min: 0.0, max: 81.0 },
  { index: 4, id: 'o3', name: 'O3', label: 'O3', unit: 'µg/m³', category: 'air_quality', group: 'Criteria Pollutants', desc: 'Ground-Level Ozone', mean: 51.4587, std: 39.3490, min: 0.0, max: 422.0 },
  { index: 5, id: 'pressure', name: 'Surface Pressure', label: 'Pressure', unit: 'hPa', category: 'meteorology', group: 'Meteorology', desc: 'Surface Atmospheric Pressure (ERA5)', mean: 1010.9061, std: 6.6221, min: 988.8, max: 1029.4 },
  { index: 6, id: 'relative_humidity', name: 'Relative Humidity', label: 'Humidity', unit: '%', category: 'meteorology', group: 'Meteorology', desc: 'Surface Relative Humidity (ERA5)', mean: 81.2846, std: 15.0711, min: 13.0, max: 100.0 },
  { index: 7, id: 'temperature', name: 'Temperature', label: 'Temperature', unit: '°C', category: 'meteorology', group: 'Meteorology', desc: '2-Meter Dry-Bulb Air Temperature (ERA5)', mean: 22.7707, std: 5.0677, min: 2.9, max: 35.6 },
  { index: 8, id: 'rainfall', name: 'Precipitation', label: 'Rainfall', unit: 'mm', category: 'meteorology', group: 'Meteorology', desc: 'Preceding-Hour Surface Precipitation (ERA5)', mean: 0.2320, std: 1.0006, min: 0.0, max: 61.8 },
  { index: 9, id: 'wind_direction', name: 'Wind Direction', label: 'Wind Direction', unit: '°', category: 'meteorology', group: 'Meteorology', desc: '10-Meter Coming-From Wind Bearing (0°–360°)', mean: 116.8105, std: 80.0363, min: 1.0, max: 360.0 },
  { index: 10, id: 'wind_speed', name: 'Wind Speed', label: 'Wind Speed', unit: 'm/s', category: 'meteorology', group: 'Meteorology', desc: '10-Meter Wind Speed (ERA5, m/s)', mean: 3.5634, std: 1.7061, min: 0.0, max: 17.35 },
  { index: 11, id: 'traffic_speed', name: 'Traffic Speed', label: 'Traffic Speed', unit: 'km/h', category: 'traffic', group: 'Traffic Proxy (hk-c)', desc: '6-Link Harbour-Tunnel IDW Proxy Speed (corrected in hk-c: max 77.91 km/h)', mean: 62.0124, std: 5.7145, min: 34.76, max: 77.91 },
  { index: 12, id: 'traffic_congestion', name: 'Traffic Congestion', label: 'Traffic Congestion', unit: '[0.0, 1.0]', category: 'traffic', group: 'Traffic Proxy (hk-c)', desc: '6-Link Harbour-Tunnel IDW Proxy Saturation (corrected in hk-c: max 0.5367)', mean: 0.1195, std: 0.0625, min: 0.0, max: 0.5367 }
];

export function getChannelsForConfig(configId = DEFAULT_CONFIG_ID) {
  const cfg = DATASET_CONFIGURATIONS.find(c => c.config_id === configId) || DATASET_CONFIGURATIONS[0];
  return CANONICAL_CHANNELS.filter(ch => cfg.feature_ids.includes(ch.id));
}

export const POLLUTANT_CHANNELS = CANONICAL_CHANNELS.filter(c => c.category === 'air_quality');
export const METEOROLOGY_CHANNELS = CANONICAL_CHANNELS.filter(c => c.category === 'meteorology');
export const TRAFFIC_CHANNELS = CANONICAL_CHANNELS.filter(c => c.category === 'traffic');

/** 12 Frozen Test Benchmark Mask Scenarios */
export const BENCHMARK_SCENARIOS = [
  { id: 'mcar_10', name: 'MCAR 10%', type: 'MCAR', rate: '10%', description: 'Missing completely at random (10% independent sensor dropout)', path: 'masks/mcar/mcar_10.npz' },
  { id: 'mcar_30', name: 'MCAR 30%', type: 'MCAR', rate: '30%', description: 'Missing completely at random (30% independent sensor dropout)', path: 'masks/mcar/mcar_30.npz' },
  { id: 'mcar_50', name: 'MCAR 50%', type: 'MCAR', rate: '50%', description: 'Missing completely at random (50% independent sensor dropout)', path: 'masks/mcar/mcar_50.npz' },
  { id: 'mcar_70', name: 'MCAR 70%', type: 'MCAR', rate: '70%', description: 'Missing completely at random (70% severe telemetry dropout)', path: 'masks/mcar/mcar_70.npz' },
  { id: 'station_outage_1', name: 'Station Outage (1)', type: 'Spatial Outage', rate: '1 Station', description: 'Complete 24h spatial blackout of 1 monitoring station', path: 'masks/station_outage/station_outage_1.npz' },
  { id: 'station_outage_2', name: 'Station Outage (2)', type: 'Spatial Outage', rate: '2 Stations', description: 'Complete 24h spatial blackout of 2 monitoring stations', path: 'masks/station_outage/station_outage_2.npz' },
  { id: 'station_outage_4', name: 'Station Outage (4)', type: 'Spatial Outage', rate: '4 Stations', description: 'Complete 24h spatial blackout of 4 monitoring stations', path: 'masks/station_outage/station_outage_4.npz' },
  { id: 'station_outage_full', name: 'Station Outage (Full)', type: 'Spatial Outage', rate: 'Full Blackout', description: 'Simultaneous multi-station spatial network blackout', path: 'masks/station_outage/station_outage_full.npz' },
  { id: 'block_10', name: 'Temporal Block 10%', type: 'Temporal Block', rate: '10%', description: 'Consecutive multi-hour burst sensor outage (10% duration)', path: 'masks/temporal_block/block_10.npz' },
  { id: 'block_30', name: 'Temporal Block 30%', type: 'Temporal Block', rate: '30%', description: 'Consecutive multi-hour burst sensor outage (30% duration)', path: 'masks/temporal_block/block_30.npz' },
  { id: 'block_50', name: 'Temporal Block 50%', type: 'Temporal Block', rate: '50%', description: 'Consecutive multi-hour burst sensor outage (50% duration)', path: 'masks/temporal_block/block_50.npz' },
  { id: 'block_70', name: 'Temporal Block 70%', type: 'Temporal Block', rate: '70%', description: 'Severe sustained sensor blackout (70% contiguous duration)', path: 'masks/temporal_block/block_70.npz' }
];

/** Authoritative Phase 4B-R.6 Hong Kong Architecture Contract Specification (Models Unimplemented) */
export const MODEL_ARCHITECTURE_SPEC = {
  architecture: '16-Station Spatial Graph Prior + 24-Hour Temporal Transformer Conditional Diffusion (with Phase 4C-0 HK CTDI Baseline)',
  version: 'Hong Kong Architecture Contract v1.0.0',
  active_config_id: 'hk-b',
  num_stations: 16,
  sequence_length: 24,
  window_size: 24,
  input_channels: 11,
  in_features: 11,
  target_pollutant_channels: 5,
  input_features_with_mask: 22,
  d_slm_candidate: 896,
  d_context_provisional: 128,
  d_context_alternatives: [512],
  conditioning_granularity: 'station_level [B, 16, D_context] (provisional default)',
  d_model: 128,
  n_heads: 4,
  nhead: 4,
  d_head: 32,
  num_layers: 4,
  dim_feedforward: 256,
  dropout: 0.1,
  positional_encoding: '24-hour temporal relative/sinusoidal + 16-station Haversine graph prior',
  loss_function: 'Masked Denoising Score-Matching on M_target == 1 (5 pollutants) + Differentiable Physical-Unit Non-Negativity Regularizer',
  normalization: 'Train-split-only Z-Score Standardization (configs/hk_normalization_stats_v1.json)'
};

export const DEFAULT_CAPABILITIES_FALLBACK = {
  hk_dataset_browsing: { available: true, status: 'verified', reason: 'Frozen Hong Kong EPD Dataset v1.0 available.' },
  dataset_configuration_metadata: { available: true, status: 'verified', reason: 'Configurations hk-b (default), hk-a, hk-c, hk-c-local-mask-v1, hk-v1.0-raw defined.' },
  station_analysis: { available: true, status: 'verified', reason: '16 Hong Kong EPD stations available.' },
  window_visualization: { available: true, status: 'verified', reason: '24-hour window trajectories available when backend is connected.' },
  spatial_metadata: { available: true, status: 'verified', reason: '16x16 Haversine spatial contract defined.' },
  context_generation: { available: true, status: 'verified', reason: 'Leakage-safe semantic context serialization available when backend is connected.' },
  mock_encoder_verification: { available: true, status: 'verified_software_test_only', reason: 'MockSLMContextEncoder available for software shape verification only.' },
  real_pretrained_slm_inference: { available: false, status: 'unverified_no_local_weights', phase_required: 'Phase 4C-2', reason: 'No trusted local pretrained SLM weights exist in workspace.' },
  baseline_model_inference: { available: false, status: 'not_implemented', phase_required: 'Phase 4C-0', reason: 'Model not implemented. Available after Phase 4C-0.' },
  ctdi_inference: { available: false, status: 'not_implemented', phase_required: 'Phase 4C-0', reason: 'Model not implemented. Available after Phase 4C-0.' },
  diffusion_inference: { available: false, status: 'not_implemented', phase_required: 'Phase 4C-1 / Phase 4C-2', reason: 'Model not implemented. Available after Phase 4C-1 / Phase 4C-2.' },
  benchmark_execution: { available: false, status: 'not_implemented', phase_required: 'Phase 4C-0', reason: 'Evaluation harness and Hong Kong models are not implemented. Available after Phase 4C-0.' },
  experiment_history: { available: false, status: 'no_experiments_executed', phase_required: 'Phase 4C-0', reason: 'Zero Hong Kong benchmark experiments have been executed yet.' }
};

export const LIFECYCLE_STATES = {
  API_ONLINE: 'API_ONLINE',
  API_OFFLINE: 'API_OFFLINE',
  MODEL_NOT_TRAINED: 'MODEL_NOT_TRAINED',
  MODEL_LOADED: 'MODEL_LOADED',
  INFERENCE_AVAILABLE: 'INFERENCE_AVAILABLE',
  INFERENCE_UNAVAILABLE: 'INFERENCE_UNAVAILABLE',
  DATASET_AVAILABLE: 'DATASET_AVAILABLE'
};

export const CHANNEL_PALETTE = {
  'PM2.5': '#3B82F6',
  'PM10': '#8B5CF6',
  'NO2': '#10B981',
  'SO2': '#F59E0B',
  'O3': '#EC4899',
  'Surface Pressure': '#06B6D4',
  'Relative Humidity': '#6366F1',
  'Temperature': '#F97316',
  'Precipitation': '#3B82F6',
  'Wind Direction': '#14B8A6',
  'Wind Speed': '#84CC16',
  'Traffic Speed': '#10B981',
  'Traffic Congestion': '#EF4444'
};
