# Phase 4B-R.6 — Canonical Architecture & Tensor Contract (`Step B` & `Step E`)

**Authoritative Machine-Readable Contract:** [`configs/hk_architecture_contract_v1.json`](../../../../configs/hk_architecture_contract_v1.json)
**Python Validators & Spec Helpers:** [`src/architecture/contract.py`](../../../../src/architecture/contract.py)

---

## 1. Component Implementation Status Classification

| Component | Classification | Module / Artifact | Intended Responsibility |
| :--- | :---: | :--- | :--- |
| Hong Kong dataset loader | **Implemented & Verified** | `src/dataset/hk_dataset.py` (`HongKongSpatialTemporalDataset`) | Load chronological `train`/`val`/`test` `[B, 16, 24, C]` observations, masks, `[16, 24, 5]` physical pollutant targets, and `[16, 16]` distance matrix. |
| Numerical observation preparation | **Implemented & Verified** | `src/dataset/normalization.py` (`FeatureNormalizer`) + `to_model_inputs()` | Apply strictly `train`-split fitted Z-score/`log1p`/`min_max`/`robust` scaling after masking held-out cells to `NaN` and safely zero-filling missingness (`torch.where`). |
| Natural & artificial missingness handling | **Implemented & Verified** | `src/architecture/contract.py` (`compute_canonical_masks`) | Separate `M_natural`, `M_hide`, `M_observed`, `M_target` (`5` pollutants only), and `M_inference_needed`. |
| Spatial metadata | **Implemented & Verified** | `src/dataset/spatial.py` + `configs/hk_spatial_contract_v1.json` | Canonical `16`-station ordering (`[66, 69, ..., 83]`) and symmetric zero-diagonal Haversine matrix `[16, 16]` (km). |
| Semantic context builder | **Implemented & Verified** | `src/context/context_builder.py` + `configs/hk_context_contract_v1.json` | Produce leakage-safe, config-isolated physical narratives (`v2.1.0`), deterministic `MockSLMContextEncoder` fixtures, and visible-value-bound cache keys. |
| Backend & visualization app | **Implemented & Verified** | `api.py` + `frontend/src/**` | Serve verified HK dataset/station/window/spatial/context views (`SafeJSONResponse`, HKT timestamps, `/api/capabilities`) and gate unimplemented models (`HTTP 501`). |
| Experimental provenance | **Implemented & Verified** | `configs/hk_*.json` + SHA-256 verification | Versioned contract chain linking dataset (`c2dcf01...`), context (`ac764fe...`), spatial (`2f9df9f...`), and normalization (`64ad3db...`). |
| Pretrained SLM backbone | **Implemented, Pretrained Inference Unverified** | `src/context/slm_encoder.py` (`HuggingFaceSLMContextEncoder`) | Offline-safe (`local_files_only=True`, `trust_remote_code=False`, `torch.no_grad()`) backbone wrapper. **Zero local weights present on disk; actual inference NOT VERIFIED.** |
| Traditional baseline models | **Planned** (`Phase 4C-0`) | `src/models/` (unimplemented) | Mean, 1D Linear Interpolation, Spatial IDW/KNN, MLP, and BRITS benchmarks. |
| HK CTDI spatial-temporal architecture | **Planned** (`Phase 4C-0`) | `src/models/` (unimplemented) | 16-station Hong Kong spatial-temporal CNN-Transformer baseline. |
| Numerical conditioning encoder | **Planned** (`Phase 4C-1`) | `src/models/` (unimplemented) | Encode `[B, 16, 24, C]` masked observations + `M_observed` + step `k` into `[B, 16, 24, d_num_context]`. |
| Semantic projection adapter | **Planned** (`Phase 4C-2`) | `src/context/slm_encoder.py` (`projection` untrained test head) | Trainable Linear + LayerNorm adapter mapping frozen `z_raw [B, 16, d_slm] -> z_context [B, 16, D_context]`. |
| Conditional diffusion architecture | **Planned** (`Phase 4C-1` / `4C-2`) | `src/models/` (unimplemented) | Decoupled Haversine spatial graph prior + 24h temporal Transformer denoiser predicting `[B, 16, 24, 5]` pollutant states. |
| Physical output constraints | **Planned** (`Phase 4C-1` / `4C-2`) | `src/architecture/contract.py` (spec verified on fixtures) | Differentiable PyTorch `ReLU(-x_phys)^2` after inverse Z-score; `L_photo` disabled (`lambda_photo = 0.0`). |
| Evaluation infrastructure | **Planned** (`Phase 4C-0`) | `src/evaluation/metrics.py` (`NotImplementedError`) | Physical-unit (`ug/m3`) MAE, RMSE, MAPE/sMAPE, CRPS, PICP_95, MPIW_95 strictly over `M_target == 1`. |
| Upstream 36-month traffic re-extraction | **Deferred** (`Decision D11`) | External TD Speedmap ZIPs absent | Mitigated cleanly by using non-traffic **`hk-b`** (`11` channels) as research default. |

---

## 2. Logical Architecture Diagram (`Phase 4B-R.6`)

```mermaid
flowchart TD
    subgraph VerifiedInfra["Implemented & Verified Data / Context / App Infrastructure"]
        RAW["Frozen Dataset v1.0 (46/46 SHA-256)<br/>hk-b Default (11ch) · hk-a (5ch) · hk-c (13ch)"]
        LOADER["HongKongSpatialTemporalDataset<br/>[B, 16, 24, C] Observed + [B, 16, 24, 5] Targets"]
        MASKS["Canonical Boolean Mask Boundary<br/>M_observed = M_natural AND NOT M_hide<br/>M_target = M_natural AND M_hide (5 pollutants)"]
        SPAT["HongKongSpatialContract<br/>16 Stations + [16, 16] Haversine Matrix"]
        CTX["EnvironmentalContextBuilder (v2.1.0)<br/>Leak-Free Physical Narratives + Visible-Bound Cache Keys"]
        MOCK["MockSLMContextEncoder (is_mock=True)<br/>Software Testing Only"]
        APP["FastAPI (SafeJSONResponse, HKT, /api/capabilities)<br/>+ Reconciled React UI (Model Exec Gated HTTP 501)"]
    end

    subgraph UnverifiedHF["Implemented, Pretrained Inference Unverified"]
        HF["HuggingFaceSLMContextEncoder<br/>Frozen Backbone (local_files_only=True, torch.no_grad)<br/>No Local Pretrained Weights on Disk"]
    end

    subgraph Planned4C["Planned for Phase 4C (Strictly Unimplemented)"]
        P4C0["Phase 4C-0: Eval Harness (ug/m3 on M_target)<br/>Statistical/ML Baselines + HK CTDI"]
        P4C1["Phase 4C-1: Numerical Spatial-Temporal Diffusion<br/>[B, 16, 24, C] + M_obs -> [B, 16, 24, 5]"]
        P4C2["Phase 4C-2: Trainable Projection Adapter +<br/>SLM-Conditioned Diffusion + Controls"]
    end

    RAW --> LOADER
    LOADER --> MASKS
    LOADER --> SPAT
    LOADER --> APP
    MASKS --> CTX
    CTX --> APP
    CTX --> MOCK
    CTX --> HF
    MASKS --> P4C0
    MASKS --> P4C1
    SPAT --> P4C1
    HF -->|"Detached z_raw [B,16,d_slm]"| P4C2
    P4C1 --> P4C2
```

---

## 3. Canonical Tensor-Flow Diagram (`hk-b` Default, `C = 11`)

```mermaid
flowchart LR
    XOBS["x_observed<br/>[B, 16, 24, C] float32<br/>Z-score (NaN->0 via torch.where)"] --> NUMENC["Numerical Context Encoder<br/>[B, 16, 24, d_num_context=128]"]
    MOBS["model_observation_mask M_obs<br/>[B, 16, 24, C] uint8"] --> NUMENC
    XPHYS["x_physical_observed<br/>[B, 16, 24, C] (masked M_obs==1)"] --> BUILDER["EnvironmentalContextBuilder<br/>16 Station Prompts / Group"]
    BUILDER --> SLMB["Frozen SLM Backbone<br/>z_raw: [B, 16, d_slm] (requires_grad=False)"]
    SLMB --> ADJ["Trainable Projection Adapter<br/>z_context: [B, 16, D_context=128] (requires_grad=True)"]
    XK["Noisy Target State x_k<br/>[B, 16, 24, 5] float32 (5 Pollutants Only)"] --> DEN["Spatial-Temporal Denoiser<br/>H: [B, 16, 24, d_model=128]"]
    DMAT["distance_matrix D<br/>[16, 16] float32 km"] --> DEN
    STEP["Diffusion Step Emb e_k<br/>[B, d_cond]"] --> FUSE["Station Conditioning Fusion<br/>c: [B, 16, d_cond] -> [B, 16, 1, d_model]"]
    ADJ --> FUSE
    FUSE -->|"AdaLN (expand time only)"| DEN
    NUMENC --> DEN
    DEN --> OUT["eps_hat / x_hat_0<br/>[B, 16, 24, 5] float32"]
    OUT --> INV["PyTorch Inverse Z-Score<br/>x_phys = x_norm * std_5 + mean_5<br/>[B, 16, 24, 5] ug/m3"]
    MTGT["target_pollutants_mask M_target<br/>& target_pollutants_physical [B,16,24,5]"] --> LOSS["Masked MSE on M_target==1<br/>+ Nonneg ReLU(-x_phys)^2"]
    INV --> LOSS
```

---

## 4. Authoritative Tensor Interface Specification

| Tensor Name | Symbol / Key | Shape | Axis Semantics | Dtype & Space | Producer $\to$ Consumer | Grads Required |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| Observed numerical features | `x_observed` | `[B, 16, 24, C]` | batch, station, hour, channel (`C=11` default `hk-b`, `5` `hk-a`, `13` `hk-c`) | `float32`, train-only Z-score; `0.0` at `M_observed == 0` via `torch.where` | `HongKongSpatialTemporalDataset` $\to$ Baselines / Numerical Encoder | `False` |
| Visible physical observations | `x_physical_observed` | `[B, 16, 24, C]` | batch, station, hour, channel | `float32`, physical units (`ug/m3`, `hPa`, `%`, `degC`, `mm`, `deg`, `m/s`), `NaN` at `M_observed == 0` | `HongKongSpatialTemporalDataset` $\to$ `EnvironmentalContextBuilder` / Viz | `False` |
| Model observation mask | `model_observation_mask` (`M_observed`) | `[B, 16, 24, C]` | batch, station, hour, channel | `uint8` (`0`/`1`), `M_natural AND NOT M_hide` | `HongKongSpatialTemporalDataset` $\to$ Models / Context Adapter | `False` |
| Natural observation mask | `natural_observation_mask` (`M_natural`) | `[B, 16, 24, C]` | batch, station, hour, channel | `uint8` (`0`/`1`), finite source record indicator | `HongKongSpatialTemporalDataset` $\to$ Mask Validator / Data Audit | `False` |
| Physical target pollutants | `target_pollutants_physical` | `[B, 16, 24, 5]` | batch, station, hour, pollutant (`pm25, pm10, no2, so2, o3`) | `float32` physical `ug/m3` (`NaN` where `M_natural == 0`) | `HongKongSpatialTemporalDataset` (stripped by `to_model_inputs()`) $\to$ Loss & Phase `4C-0` Metrics | `False` |
| Supervised target mask | `target_pollutants_mask` (`M_target`) | `[B, 16, 24, 5]` | batch, station, hour, pollutant (`5` only; auxiliary channels excluded) | `uint8` (`0`/`1`), `M_natural AND M_hide AND selector` | `HongKongSpatialTemporalDataset` (stripped by `to_model_inputs()`) $\to$ Loss & Phase `4C-0` Metrics | `False` |
| Spatial distance matrix | `distance_matrix` | `[16, 16]` | `station_i`, `station_j` | `float32` Haversine km (symmetric, zero diagonal) | `HongKongSpatialContract` $\to$ Spatial Graph Prior | `False` |
| Canonical station IDs | `station_ids` | `[16]` or `[B, 16]` | station index `0..15` | `int64` (`[66, 69, ..., 83]`) | `HongKongSpatialContract` $\to$ Align Validator / Context Builder | `False` |
| Temporal metadata | `window_start`, `window_end` | `[B]` strings | group timestamp anchors | `Asia/Hong_Kong` (`YYYY-MM-DD HH:MM:SS`, `23h` span) | `window_metadata.parquet` $\to$ Context Builder / Backend API | N/A |
| Native SLM embeddings | `z_raw_slm` | `[B, 16, d_slm]` or `[B, d_slm]` | batch, (station), native SLM hidden | `float32`, attention-mask-pooled (`torch.no_grad()` detached) | `HuggingFaceSLMContextEncoder` / Mock $\to$ Projection Adapter | `False` |
| Projected semantic context | `z_context` | `[B, 16, D_context]` (default) or `[B, D_context]` (alt) | batch, (station), `D_context` (`128` provisional, `512` alt) | `float32` | Trainable Projection Adapter $\to$ Conditioning Heads | `True` (in Phase `4C-2`) |
| Future noise & prediction states | `x_k`, `epsilon`, `epsilon_hat`, `x_hat_0` | `[B, 16, 24, 5]` | batch, station, hour, `5` pollutants | `float32` normalized (`epsilon_hat` / `x_hat_0` need grads during training) | Forward Diffusion & Planned Denoiser $\to$ Reverse Step / Loss | `True` (on prediction) |
| Final imputation output | `x_hat_physical` / `x_hat_ensemble` | `[B, 16, 24, 5]` / `[N, B, 16, 24, 5]` | (sample), batch, station, hour, `5` pollutants | `float32` `ug/m3` (observed `M_observed == 1` clamped/preserved) | Planned Diffusion / Baseline Sampler $\to$ Evaluation & UI | `False` |

### Strict 5-Pollutant Diffusion Output Rule
Auxiliary meteorology (`hk-b` indices `5..10`) and harbour traffic (`hk-c` indices `11..12`) enter the denoiser **strictly as observed conditioning inputs** (`[B, 16, 24, C]`). The noisy diffusion variable $\mathbf{x}_k$ and model outputs operate strictly on `[B, 16, 24, 5]`; passing `[B, 16, 24, 11]` or `[B, 16, 24, 13]` as `diffusion_state_or_pred` raises `ValueError` in `validate_canonical_tensor_batch()`. Backward compatibility for `target_physical` / `evaluation_mask` (`[16, 24, C]`) in `HongKongSpatialTemporalDataset.__getitem__` is preserved alongside explicit verification that `evaluation_mask[..., 5:] == 0`.
