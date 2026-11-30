# Phase 4B-R.5 — Dataset & Spatial-Temporal Integration (`Steps G, H, M`)

## 1. Safe Dataset Adapter (`adapt_hk_dataset_sample()`)
`src/context/contract.py` bridges `HongKongSpatialTemporalDataset` (`[16, 24, C]` samples and `[B, 16, 24, C]` batches, as well as `to_model_inputs(batch)`) to `EnvironmentalContextBuilder`:
- Reads `x_physical_observed` (or explicitly denormalizes `x_observed` when `representation="normalized"` is supplied) and `model_observation_mask`.
- Ignores `target_physical`, `evaluation_mask`, `natural_observation_mask`, and `benchmark_scenario`.
- Validates `station_ids` against `configs/hk_spatial_contract_v1.json` (`16` unique stations in `{66, 69..83}`), rejecting incomplete, duplicate, or unknown station IDs while preserving exact row-to-`station_id` correspondence even if caller rows are permuted.

---

## 2. Configuration-Aware Feature Isolation (`Step G`)

| `config_id` | Default | Tensor Shape | Meteorology in Context | Traffic Proxy in Context | Train Sample Prompt Stats (`N=800`) |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **`hk-a`** | No | `[B, 16, 24, 5]` | Excluded (`0.0%`) | Excluded (`0.0%`) | `557.8` chars (`68.9` words) |
| **`hk-b`** | **Yes** | `[B, 16, 24, 11]` | Active (`100.0%`) | Excluded (`0.0%`) | `867.2` chars (`112.0` words) |
| **`hk-c`** | No | `[B, 16, 24, 13]` | Active (`100.0%`) | 6-link harbour proxy (`100.0%`, `S02` `/2.0`) | `966.9` chars (`124.0` words) |
| **`hk-c-local-mask-v1`** | No | `[B, 16, 24, 13]` | Active (`100.0%`) | Covered `<=10 km` (`68.75%`); `>10 km` masked (`31.25%`) | `964.8` chars (`122.5` words) |

Passing an unsliced `(24, 13)` positional array under `hk-a` or `hk-b` raises `ValueError`; passing a 13-key dictionary row slices strictly to `cfg.feature_names` so excluded modalities can never re-enter through the semantic pathway.

---

## 3. Supported Context Granularities & Output Shapes (`Step H`)
`EnvironmentalContextBuilder` exposes three cleanly separated granularities without locking Phase 4B-R.6 into one downstream conditioning topology:
1. **`station_window`**: Single `(24, C)` station slice -> `Dict` context, `str` prompt, `[1, D]` embedding.
2. **`synchronized_station` (default on dataset samples)**:
   - Unbatched `[16, 24, C]` -> `16` station prompts (`List[str]`), `embeddings` **`[16, D]`**, `raw_pooled_embeddings` **`[16, d_slm]`**.
   - Batched `[B, 16, 24, C]` -> `B x 16` station prompts (`List[List[str]]`), `embeddings` **`[B, 16, D]`**, `raw_pooled_embeddings` **`[B, 16, d_slm]`**.
3. **`synchronized_regional`**: Network-wide summary computed strictly over `model_observation_mask == 1` across the `16` stations -> `[1, D]` (unbatched) or **`[B, D]`** (batched).
