# Phase 4B-R.5 — Semantic Leakage Prevention (`Step J`)

## 1. Threat Model
Semantic conditioning can leak evaluation targets if:
1. Context extractors read `target_physical` or unmasked `X` instead of `x_physical_observed`.
2. Inverse normalization converts `fill_value = 0.0` at masked cells into physical training means without re-applying `model_observation_mask == 0 -> NaN`.
3. Optional observed pollutant summaries (`include_observed_aq=True`) include held-out positions.
4. Excluded features in ablation configs (`meteorology` in `hk-a`, `traffic` in `hk-a`/`hk-b`, or `>10 km` remote traffic in `hk-c-local-mask-v1`) leak into prompts from underlying 13-channel storage.
5. Benchmark scenario names (`mcar_30`, `station_outage_full`) or artificial-vs-natural mask splits leak deployment-unavailable labels into prompts.
6. Prompt/embedding caches key solely on `window_id`, reusing unmasked training prompts during masked evaluation.

---

## 2. Enforced Multi-Stage Isolation Architecture
```
Dataset Sample / Batch
   │
   ▼  adapt_hk_dataset_sample()
      • Ignores target_physical, evaluation_mask, natural_observation_mask, benchmark_scenario
      • If representation == 'normalized': denormalizes via config normalizer
      • Hard mask wipe: phys = np.where(model_observation_mask == 1, phys, np.nan)
   │
   ▼  extract_window_features() / extract_synchronized_sample_context()
      • Selects strictly cfg.feature_names
      • Computes min/mean/max/std & missingness strictly over model_observation_mask == 1
   │
   ▼  serialize_context()
      • Neutral observed pattern description; zero scenario labels or causal claims
   │
   ▼  BaseSLMContextEncoder (rejects non-str / raw dict inputs)
      • Keyed in optional caches by compute_context_cache_key(..., mask_sha256=...)
```

---

## 3. Counterfactual Verification Evidence
`EnvironmentalContextBuilder.verify_counterfactual_invariance()` and `tests/test_phase4b_r5_context_recovery.py` verify **bit-for-bit invariance** (`structured_context` equality, `prompts` equality, `cache_keys` equality, and `max_embedding_abs_diff == 0.0` even with `include_observed_aq=True`) under adversarial mutations to:
- Held-out `target_physical` entries (`evaluation_mask == 1`)
- Unmasked values injected into `x_physical_observed` at `model_observation_mask == 0`
- Naturally missing positions (`natural_observation_mask == 0`)
- Excluded meteorological and traffic columns in `hk-a` and `hk-b`
- Masked remote station traffic (`Tap Mun #76`) in `hk-c-local-mask-v1`
- Evaluation bookkeeping labels (`benchmark_scenario`)

Simultaneously, positive sensitivity controls verify that modifying legitimately observed meteorological values (`model_observation_mask == 1`) changes extracted descriptors, prompts, and embeddings as expected.

---

## 4. Remaining Scope Note
When `include_observed_aq=True` is explicitly opted into during future experiments, observed non-missing pollutants within the same window are summarized legitimately from `model_observation_mask == 1`; default remains `include_observed_aq=False` so conditioning relies purely on exogenous covariates and observation topology unless ablated.
