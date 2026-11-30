/**
 * Sliding-Window In-Memory Cache with Configuration-Isolated Keys.
 *
 * Keyed by `${configId}:${station}:${sampleIdx}` so switching Hong Kong dataset
 * configurations (`hk-b` default, `hk-a`, `hk-c`, `hk-c-local-mask-v1`, `hk-v1.0-raw`)
 * never returns stale cached observations from a different configuration.
 */

import { api } from './api';
import { DEFAULT_CONFIG_ID } from '../constants/datasetContract';

const MAX_CACHE_ENTRIES = 50;
const PRELOAD_OFFSETS = [-1, 1, -24, 24, -48, 48];

class WindowCache {
  constructor() {
    this.cache = new Map();
    this.inFlight = new Map();
    this.preloadTimer = null;
  }

  _makeKey(station, sampleIdx, configId = DEFAULT_CONFIG_ID) {
    return `${configId || DEFAULT_CONFIG_ID}:${station || 'default'}:${sampleIdx}`;
  }

  has(station, sampleIdx, configId = DEFAULT_CONFIG_ID) {
    return this.cache.has(this._makeKey(station, sampleIdx, configId));
  }

  get(station, sampleIdx, configId = DEFAULT_CONFIG_ID) {
    const key = this._makeKey(station, sampleIdx, configId);
    if (!this.cache.has(key)) return undefined;
    const val = this.cache.get(key);
    this.cache.delete(key);
    this.cache.set(key, val);
    return val;
  }

  set(station, sampleIdx, data, currentIdx = sampleIdx, configId = DEFAULT_CONFIG_ID) {
    const key = this._makeKey(station, sampleIdx, configId);
    if (this.cache.has(key)) {
      this.cache.delete(key);
    }
    this.cache.set(key, { ...data, _station: station, _sampleIdx: sampleIdx, _configId: configId });
    this._evictOutOfContext(currentIdx);
  }

  _evictOutOfContext(currentIdx) {
    if (this.cache.size <= MAX_CACHE_ENTRIES) return;
    const entries = Array.from(this.cache.entries()).map(([k, v]) => ({
      key: k,
      distance: Math.abs((v._sampleIdx ?? currentIdx) - currentIdx)
    }));
    entries.sort((a, b) => b.distance - a.distance);
    while (this.cache.size > MAX_CACHE_ENTRIES && entries.length > 0) {
      const toRemove = entries.shift();
      if (toRemove) {
        this.cache.delete(toRemove.key);
      }
    }
  }

  async fetchSample(sampleIdx, station, currentIdx = sampleIdx, configId = DEFAULT_CONFIG_ID) {
    const cached = this.get(station, sampleIdx, configId);
    if (cached) return cached;

    const key = this._makeKey(station, sampleIdx, configId);
    if (this.inFlight.has(key)) {
      return this.inFlight.get(key);
    }

    const promise = api.getSample(sampleIdx, station, configId)
      .then(data => {
        this.set(station, sampleIdx, data, currentIdx, configId);
        this.inFlight.delete(key);
        return data;
      })
      .catch(err => {
        this.inFlight.delete(key);
        throw err;
      });

    this.inFlight.set(key, promise);
    return promise;
  }

  preloadNeighbors(currentIdx, station, maxSamples = 26281, configId = DEFAULT_CONFIG_ID) {
    if (this.preloadTimer) {
      clearTimeout(this.preloadTimer);
    }
    this.preloadTimer = setTimeout(() => {
      for (const offset of PRELOAD_OFFSETS) {
        const targetIdx = currentIdx + offset;
        if (targetIdx >= 0 && targetIdx < maxSamples) {
          if (!this.has(station, targetIdx, configId)) {
            this.fetchSample(targetIdx, station, currentIdx, configId).catch(() => {});
          }
        }
      }
    }, 60);
  }

  clear() {
    this.cache.clear();
    this.inFlight.clear();
  }
}

export const windowCache = new WindowCache();
export default windowCache;
