/**
 * CTDI Air Imputation Studio - Centralized API Service
 *
 * Reconciled in Phase 4B-R.6 against authoritative FastAPI routes in api.py:
 * - Supports Vite `/api` proxy in dev mode and `VITE_API_BASE_URL` override.
 * - Exposes explicit `/api/capabilities` and `/api/configurations` discovery.
 * - Never fabricates predictions or marks unimplemented Phase 4C models as runnable.
 */

import {
  HONG_KONG_STATIONS,
  DATASET_METADATA,
  DATASET_CONFIGURATIONS,
  CANONICAL_CHANNELS,
  DEFAULT_CONFIG_ID,
  STATION_TRAIN_EMPIRICAL_MEANS,
  STATION_MISSING_RATE_PCT,
  GENERAL_EMPIRICAL_MEANS,
  ROADSIDE_EMPIRICAL_MEANS,
  MODEL_ARCHITECTURE_SPEC,
  DEFAULT_CAPABILITIES_FALLBACK,
  getChannelsForConfig
} from '../constants/datasetContract';

const API_BASE =
  import.meta.env?.VITE_API_BASE_URL !== undefined
    ? import.meta.env.VITE_API_BASE_URL
    : typeof window !== 'undefined' && window.location?.port === '5173'
      ? ''
      : 'http://127.0.0.1:8000';

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

function extractErrorMessage(errorData, status, statusText) {
  const detail = errorData?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (detail && typeof detail === 'object') {
    if (typeof detail.message === 'string' && detail.message.trim()) return detail.message;
    return JSON.stringify(detail);
  }
  return `HTTP ${status}: ${statusText}`;
}

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  try {
    const res = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options.headers
      }
    });

    if (!res.ok) {
      let errorData;
      try {
        errorData = await res.json();
      } catch {
        errorData = { detail: res.statusText };
      }
      throw new ApiError(
        extractErrorMessage(errorData, res.status, res.statusText),
        res.status,
        errorData
      );
    }

    return await res.json();
  } catch (err) {
    if (err instanceof ApiError) throw err;
    throw new ApiError(`Unable to connect to backend service: ${err.message}`, 0, null);
  }
}

function buildQuery(params = {}) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== null && v !== undefined && v !== '') {
      sp.set(k, String(v));
    }
  });
  const str = sp.toString();
  return str ? `?${str}` : '';
}

export const api = {
  /** Health check & runtime status */
  async getHealth(station = null) {
    try {
      const res = await request(`/api/health${buildQuery({ station })}`);
      const isHealthy = res?.status === 'healthy' || res?.status === 'ok';
      return {
        status: isHealthy ? 'ok' : (res?.status || 'unknown'),
        stage: res?.stage || 'dataset_connected_models_unimplemented',
        message: res?.message || 'FastAPI service operational',
        model_name: 'Hong Kong Imputation Architecture (Unimplemented)',
        status_label: 'Models Not Implemented (Phase 4C)',
        framework: res?.framework || 'Unavailable',
        device: res?.device || 'unavailable',
        default_config_id: res?.default_config_id || DEFAULT_CONFIG_ID,
        model_trained: Boolean(res?.model_trained),
        pretrained_slm_verified: Boolean(res?.pretrained_slm_verified)
      };
    } catch {
      return {
        status: 'offline',
        stage: 'offline',
        message: 'FastAPI service unreachable',
        model_name: 'Hong Kong Imputation Architecture (Unimplemented)',
        status_label: 'API Offline',
        framework: 'Unavailable (Backend Offline)',
        device: 'unavailable',
        default_config_id: DEFAULT_CONFIG_ID,
        model_trained: false,
        pretrained_slm_verified: false
      };
    }
  },

  /** Capability discovery contract */
  async getCapabilities() {
    try {
      const res = await request('/api/capabilities');
      if (res?.capabilities) return res;
    } catch {
      // Fallback when offline
    }
    return {
      status: 'offline_fallback',
      phase: 'Phase 4B-R.6',
      runtime: {
        python_framework: 'Unavailable (Backend Offline)',
        cuda_available: false,
        active_device: 'unavailable',
        pretrained_slm_weights_present: false,
        trained_imputation_checkpoints_present: false
      },
      default_configuration: DEFAULT_CONFIG_ID,
      capabilities: DEFAULT_CAPABILITIES_FALLBACK
    };
  },

  /** Approved Hong Kong dataset configurations */
  async getConfigurations() {
    try {
      const res = await request('/api/configurations');
      if (Array.isArray(res?.configurations) && res.configurations.length > 0) return res;
    } catch {
      // Fallback to validated static contract
    }
    return {
      status: 'ok',
      default_config_id: DEFAULT_CONFIG_ID,
      configurations: DATASET_CONFIGURATIONS
    };
  },

  /** 16 Hong Kong monitoring stations catalog */
  async getStations() {
    try {
      const res = await request('/api/stations');
      if (res?.stations?.length > 0) return res;
    } catch {
      // Graceful fallback to canonical frozen dataset stations
    }
    return {
      status: 'ok',
      stations: HONG_KONG_STATIONS,
      total: HONG_KONG_STATIONS.length,
      network: 'Hong Kong EPD Air Quality Network',
      timezone: 'Asia/Hong_Kong'
    };
  },

  /** Switch active monitoring station */
  async selectStation(stationId) {
    try {
      return await request('/api/stations/select', {
        method: 'POST',
        body: JSON.stringify({ station: stationId })
      });
    } catch {
      return { status: 'ok', station: stationId };
    }
  },

  /** Dataset, configuration & station metadata */
  async getMetadata(station = null, configId = DEFAULT_CONFIG_ID) {
    try {
      const res = await request(`/api/metadata${buildQuery({ station, config_id: configId })}`);
      if (res && res.station) return res;
    } catch {
      // Graceful fallback to canonical frozen dataset metadata
    }
    const currentStn =
      HONG_KONG_STATIONS.find(s => s.id === station || s.code === station || s.name === station) ||
      HONG_KONG_STATIONS[0];
    const activeChannels = getChannelsForConfig(configId);
    const cfgObj =
      DATASET_CONFIGURATIONS.find(c => c.config_id === configId) || DATASET_CONFIGURATIONS[0];
    return {
      status: 'ok',
      dataset: DATASET_METADATA.name,
      network: DATASET_METADATA.network,
      timezone: 'Asia/Hong_Kong',
      utc_offset: '+08:00',
      default_config_id: DEFAULT_CONFIG_ID,
      active_config_id: cfgObj.config_id,
      configuration: cfgObj,
      station: currentStn.name,
      station_code: currentStn.code,
      station_id: currentStn.station_id,
      station_type: currentStn.type,
      latitude: currentStn.lat,
      longitude: currentStn.lng,
      elevation: `${currentStn.height_m}m`,
      district: currentStn.district,
      temporal_range: '2019-01-01 to 2021-12-31',
      total_hours: DATASET_METADATA.temporal_coverage.total_physical_hours,
      num_samples: 26281,
      station_windows: 26281,
      station_retained_windows: 26187,
      test_station_windows: 3889,
      total_windows: DATASET_METADATA.windowing.total_windows,
      retained_windows: DATASET_METADATA.windowing.retained_windows,
      purged_buffer_windows: DATASET_METADATA.windowing.purged_buffer_windows,
      window_size: 24,
      channels: activeChannels,
      canonical_source_channels: CANONICAL_CHANNELS,
      pollutants: activeChannels.map(c => c.name),
      target_pollutants: ['PM2.5', 'PM10', 'NO2', 'SO2', 'O3'],
      missing_rate_percent: 2.66,
      station_missing_rate_percent: STATION_MISSING_RATE_PCT[currentStn.code] ?? 2.66,
      station_empirical_means: STATION_TRAIN_EMPIRICAL_MEANS[currentStn.code] || {},
      general_empirical_means: GENERAL_EMPIRICAL_MEANS,
      roadside_empirical_means: ROADSIDE_EMPIRICAL_MEANS,
      total_eval_points: 3889 * 24,
      runtime_framework: 'Unavailable (Backend Offline)',
      model_trained: false,
      pretrained_slm_verified: false,
      stage: `Offline Fallback (${cfgObj.config_id})`
    };
  },

  /** Global benchmark metrics table across test set */
  async getMetrics(station = null) {
    try {
      const res = await request(`/api/metrics${buildQuery({ station })}`);
      if (Array.isArray(res) && res.length > 0) return res;
    } catch {
      // No trained model yet
    }
    return [];
  },

  /** Real computed per-pollutant test set metrics */
  async getPollutantMetrics(station = null) {
    try {
      const res = await request(`/api/metrics/pollutants${buildQuery({ station })}`);
      if (res && Object.keys(res).length > 0) return res;
    } catch {
      // No trained model yet
    }
    return {};
  },

  /** 24-hour sequence trajectory for `(station, sampleIdx, configId)` */
  async getSample(sampleIdx, station = null, configId = DEFAULT_CONFIG_ID, scenario = null) {
    const query = buildQuery({ station, config_id: configId, scenario });
    const res = await request(`/api/samples/${sampleIdx}${query}`);
    if (res && res.hours) return res;
    throw new ApiError(`Sample ${sampleIdx} unavailable for station ${station}`, 404, null);
  },

  /** Leak-free server-side semantic context preview */
  async getSampleContext({
    sampleIdx = 0,
    station = null,
    configId = DEFAULT_CONFIG_ID,
    formatType = 'narrative',
    granularity = 'synchronized_station',
    scenario = null,
    includeMockEmbedding = false
  }) {
    const query = buildQuery({
      sample_idx: sampleIdx,
      station,
      config_id: configId,
      format_type: formatType,
      granularity,
      scenario,
      include_mock_embedding: includeMockEmbedding
    });
    return request(`/api/context/sample${query}`);
  },

  /** Live inference forward pass (returns HTTP 501 prior to Phase 4C-0) */
  async liveImpute({ sampleIdx = 0, missingRate = 0.30, mechanism = 'random', seed = 42, blockLength = 4, station = null }) {
    return request('/api/impute', {
      method: 'POST',
      body: JSON.stringify({
        sample_idx: Number(sampleIdx),
        missing_rate: Number(missingRate),
        mechanism,
        seed: Number(seed),
        block_length: Number(blockLength),
        station
      })
    });
  },

  /** Historical benchmark experiments */
  async getExperiments() {
    try {
      const res = await request('/api/experiments');
      if (Array.isArray(res) && res.length > 0) return res;
    } catch {
      // Empty before Phase 4C runs
    }
    return [];
  },

  /** Architecture specification & checkpoint availability */
  async getModelConfig(station = null, configId = DEFAULT_CONFIG_ID) {
    try {
      const res = await request(`/api/model/config${buildQuery({ station, config_id: configId })}`);
      if (res && res.architecture) return res;
    } catch {
      // Return canonical architecture specification
    }
    return {
      ...MODEL_ARCHITECTURE_SPEC,
      active_config_id: configId,
      status: 'specification_only',
      status_label: 'Specification Only (Models Unimplemented — Phase 4C)',
      checkpoint_path: null,
      checkpoint_available: false,
      pretrained_slm_verified: false,
      device: 'unavailable',
      framework: 'Unavailable (Backend Offline)'
    };
  },

  async uploadAndPreviewCSV(file) {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE}/api/impute/preview`, {
      method: 'POST',
      body: formData
    });
    if (!res.ok) {
      let err;
      try { err = await res.json(); } catch { err = { detail: res.statusText }; }
      throw new ApiError(extractErrorMessage(err, res.status, res.statusText), res.status, err);
    }
    return await res.json();
  },

  async uploadAndImputeCSV(file) {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE}/api/impute/upload`, {
      method: 'POST',
      body: formData
    });
    if (!res.ok) {
      let err;
      try { err = await res.json(); } catch { err = { detail: res.statusText }; }
      throw new ApiError(extractErrorMessage(err, res.status, res.statusText), res.status, err);
    }
    return await res.json();
  },

  /* -------------------------------------------------------------
   * MODEL COMPARISON & BENCHMARKING LAB METHODS (TRUTHFULLY GATED)
   * ----------------------------------------------------------- */
  async getComparisonModels(city = null) {
    try {
      const res = await request(`/api/comparison/models${buildQuery({ city })}`);
      if (Array.isArray(res) && res.length > 0) return res;
    } catch {
      // Truthful fallback: zero models are runnable prior to Phase 4C-0
    }
    return [
      { id: 'hk_ctdi_spatial_temporal', name: 'Hong Kong CTDI Spatial-Temporal Transformer', framework: 'PyTorch', status: 'Not Implemented (Phase 4C-0)', category: 'neural', city: 'Hong Kong', is_available: false, available_after_phase: 'Phase 4C-0', reason: 'Model not implemented. Available after Phase 4C-0.' },
      { id: 'hk_diffusion_slm', name: 'SLM-Conditioned Spatial-Temporal Diffusion', framework: 'PyTorch + Frozen SLM', status: 'Not Implemented (Phase 4C-2)', category: 'neural', city: 'Hong Kong', is_available: false, available_after_phase: 'Phase 4C-2', reason: 'Model and local pretrained SLM weights not available. Planned for Phase 4C-2.' },
      { id: 'hk_diffusion_numerical', name: 'Numerical-Context Spatial-Temporal Diffusion', framework: 'PyTorch', status: 'Not Implemented (Phase 4C-1)', category: 'neural', city: 'Hong Kong', is_available: false, available_after_phase: 'Phase 4C-1', reason: 'Model not implemented. Available after Phase 4C-1.' },
      { id: 'linear_interpolation', name: '1D Temporal Linear Interpolation', framework: 'NumPy / SciPy', status: 'Not Implemented (Phase 4C-0)', category: 'baseline', city: 'Hong Kong', is_available: false, available_after_phase: 'Phase 4C-0', reason: 'Baseline runner not implemented. Available after Phase 4C-0.' },
      { id: 'spatial_knn_imputer', name: 'Spatial-Temporal KNN / IDW Imputer', framework: 'scikit-learn', status: 'Not Implemented (Phase 4C-0)', category: 'baseline', city: 'Hong Kong', is_available: false, available_after_phase: 'Phase 4C-0', reason: 'Baseline runner not implemented. Available after Phase 4C-0.' },
      { id: 'mean_imputer', name: 'Train-Split Channel Mean Imputer', framework: 'NumPy', status: 'Not Implemented (Phase 4C-0)', category: 'baseline', city: 'Hong Kong', is_available: false, available_after_phase: 'Phase 4C-0', reason: 'Baseline runner not implemented. Available after Phase 4C-0.' }
    ];
  },

  async getComparisonDatasets(city = null) {
    try {
      const res = await request(`/api/comparison/datasets${buildQuery({ city })}`);
      if (Array.isArray(res) && res.length > 0) return res;
    } catch {
      // Fallback
    }
    return [
      { id: 'hk-b', name: 'Hong Kong EPD Test Split — Config B (Default, 11 ch)', city: 'Hong Kong', is_default: true },
      { id: 'hk-a', name: 'Hong Kong EPD Test Split — Config A (5 ch Pollutants Only)', city: 'Hong Kong', is_default: false },
      { id: 'hk-c', name: 'Hong Kong EPD Test Split — Config C (13 ch Corrected Proxy)', city: 'Hong Kong', is_default: false },
      { id: 'hk-c-local-mask-v1', name: 'Hong Kong EPD Test Split — Config C Local Mask (≤10 km)', city: 'Hong Kong', is_default: false }
    ];
  },

  async getComparisonCities() {
    try {
      const res = await request('/api/comparison/cities');
      if (Array.isArray(res) && res.length > 0) return res;
    } catch {
      // Fallback matching object schema expected by ModelComparisonLabView
    }
    return [
      {
        city: 'Hong Kong',
        network: 'Hong Kong EPD Air Quality Network (16 stations)',
        has_trained_models: false,
        trained_models_count: 0
      }
    ];
  },

  async selectActiveModel(modelId) {
    return request('/api/models/select', {
      method: 'POST',
      body: JSON.stringify({ model_id: modelId })
    });
  },

  async runComparison({
    dataset_id = DEFAULT_CONFIG_ID,
    city = 'Hong Kong',
    model_ids = null,
    strategy = 'random',
    missing_rate = 0.30,
    block_length = 4,
    target_pollutant_outage = null,
    seed = 42,
    num_windows = 5
  }) {
    return request('/api/comparison/run', {
      method: 'POST',
      body: JSON.stringify({
        dataset_id,
        city,
        model_ids,
        strategy,
        missing_rate: Number(missing_rate),
        block_length: Number(block_length),
        target_pollutant_outage,
        seed: Number(seed),
        num_windows: Number(num_windows)
      })
    });
  },

  async runComparisonUpload({
    file,
    city = 'Hong Kong',
    model_ids = null,
    strategy = 'random',
    missing_rate = 0.30,
    block_length = 4,
    target_pollutant_outage = null,
    seed = 42,
    num_windows = 5
  }) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('city', city);
    if (model_ids) formData.append('model_ids', JSON.stringify(model_ids));
    formData.append('strategy', strategy);
    formData.append('missing_rate', String(missing_rate));
    formData.append('block_length', String(block_length));
    if (target_pollutant_outage) formData.append('target_pollutant_outage', target_pollutant_outage);
    formData.append('seed', String(seed));
    formData.append('num_windows', String(num_windows));

    const res = await fetch(`${API_BASE}/api/comparison/run-upload`, {
      method: 'POST',
      body: formData
    });
    if (!res.ok) {
      let err;
      try { err = await res.json(); } catch { err = { detail: res.statusText }; }
      throw new ApiError(extractErrorMessage(err, res.status, res.statusText), res.status, err);
    }
    return await res.json();
  },

  async getComparisonHistory() {
    try {
      const res = await request('/api/comparison/history');
      if (Array.isArray(res)) return res;
    } catch {
      // Fallback
    }
    return [];
  },

  async getComparisonExperiment(experimentId) {
    return request(`/api/comparison/history/${encodeURIComponent(experimentId)}`);
  },

  async compareTwoExperiments(id_a, id_b) {
    return request('/api/comparison/compare-runs', {
      method: 'POST',
      body: JSON.stringify({ id_a, id_b })
    });
  },

  async reRunComparisonExperiment(experimentId) {
    return request(`/api/comparison/re-run/${encodeURIComponent(experimentId)}`, {
      method: 'POST'
    });
  },

  getComparisonExportUrl(experimentId, format = 'csv') {
    return `${API_BASE}/api/comparison/export/${encodeURIComponent(experimentId)}?format=${format}`;
  }
};

export default api;
