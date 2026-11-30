# Phase 4B-R.7 — Architecture, Loss/Mask Math & Experimental Roadmap Readiness (`Steps I, J & R`)

---

## 1. Authoritative Architecture Contract Verification (`Step I`)

 Verified [`configs/hk_architecture_contract_v1.json`](../../../../configs/hk_architecture_contract_v1.json) (`SHA-256: 0993b936ede8d370f16c016e02dc16ed76b4ce89d9871d72787a57923a1dddf6`) and [`src/architecture/contract.py`](../../../../src/architecture/contract.py):

- **Cryptographic Contract Chain**: `validate_hk_architecture_contract()` verified exact embedded SHA-256 references to `hong_kong_dataset_contract.json` (`c2dcf011...`), `hk_context_contract_v1.json` (`ac764fe2...`), `hk_spatial_contract_v1.json` (`2f9df9f1...`), and `hk_normalization_stats_v1.json` (`64ad3db8...`).
- **Dimensions & Conditioning**: Six distinct symbols (`d_slm`, `d_context=128` provisional / `512` alt / native `d_slm` passthrough, `d_model=128`, `d_head=32`, `d_num_context=128`, `d_cond=128`) and primary `station_level` `[B, 16, D_context]` vs `regional [B, D_context]` / `hierarchical_station_plus_regional` alternatives are enforced by `EmbeddingDimensionSpec` and `validate_conditioning_granularity()`.
- **Validator Rejection Checks**: Verified `validate_canonical_tensor_batch()` accepts valid `hk-a`/`hk-b`/`hk-c` batches with `[B, 16, 24, 5]` diffusion targets and rejects `[B, 16, 24, 11]`/`[B, 16, 24, 13]` auxiliary target states, 2D regional tensors mislabeled as `station_level`, and asymmetric/non-zero-diagonal distance matrices.
- **Truthful Component Status**: All unimplemented Phase 4C models (`traditional_baseline_models`, `ctdi_spatial_temporal_architecture`, `numerical_conditioning_encoder`, `semantic_projection_adapter`, `conditional_diffusion_architecture`, `physical_output_constraints`, `evaluation_infrastructure`) are explicitly marked `"planned"`; `pretrained_slm_backbone` is marked `"implemented_unverified"`.

---

## 2. Mathematical Loss & Mask Verification (`Step J`)

1. **Boolean Mask Algebra**: `M_observed = M_natural AND NOT M_hide` (`[B, 16, 24, C]`), `M_target = M_natural AND M_hide AND target_channel_selector` (`[B, 16, 24, 5]`), and `M_inference_needed = (NOT M_observed)[..., :5]` cleanly separate deployment imputation positions from supervised/benchmark ground-truth positions. `prepare_safe_observed_input_torch()` uses `torch.where()` so `NaN` never multiplies `0.0`.
2. **Physical Concentration Non-Negativity**: Independent fixture verified `z = -0.5` (positive physical concentrations across all `5` HK pollutants) receives **exact `0.0` penalty and `0.0` gradient**, while `z = -5.0` (`x_phys < 0 ug/m3`) produces strictly positive differentiable PyTorch loss (`scale_by_std=True` supported) and empty `M_target` returns differentiable `0.0` (`0` NaNs).
3. **Photochemical Regularizer & Diffusion Parameterization**: Universal daytime `L_photo` (`NO2–O3`) remains disabled (`lambda_photo = 0.0`), while regime-conditional photochemical constraints remain an optional `Phase 4C-2` hypothesis. Diffusion objective candidates ($\boldsymbol{\epsilon}$-prediction, $\hat{\mathbf{x}}_0$-prediction, $v$-prediction) remain explicitly documented for `Phase 4C-1` empirical selection rather than prematurely hardcoded.

---

## 3. Authoritative Phase 4C Roadmap Reconciliation (`Step R`)

### 3.1 Investigation of Stage Numbering (`Phase 4C-0` vs `Phase 4C-1` vs `Phase 4C-2`)

Step R required investigating whether project roadmaps define `Phase 4C-1` as Hong Kong CTDI development while `4B-R.6` assigned diffusion objectives/loss tuning to `Phase 4C-1`. Direct inspection of `research/audits/2026-11-29/10-recommended-roadmap.md` (`lines 18–25, 71–96`) and `configs/hk_architecture_contract_v1.json` (`lines 54–65, 447–464`) established:

- **Both `10-recommended-roadmap.md` and `hk_architecture_contract_v1.json` use the SAME 3-stage numbering and BOTH place Hong Kong CTDI inside `Phase 4C-0`**:
  - **`Phase 4C-0` (`Stage C`)**: Evaluation Harness (`metrics.py`) + Classical Baselines (`E1`: Mean, Linear, IDW) + ML/Sequence Baselines (`E2`: KNN, MLP, BRITS) + **Hong Kong CTDI (`E3`)**. *(Note: if the human team prefers splitting classical baselines into `4C-0a` and neural `BRITS`/`HK-CTDI` into `4C-0b` for smaller PR increments, that can be done cleanly inside `Phase 4C-0` without renumbering `4C-1` or `4C-2`!)*
  - **`Phase 4C-1` (`Stage D`)**: **Unconditioned & Numerical Spatial-Temporal Diffusion (`E4`, `E5`, `E10`)** + differentiable physical non-negativity (`L_nonneg`) — no SLM required.
  - **`Phase 4C-2` (`Stage E`)**: **Structured Non-LM (`E6`) & Pretrained SLM-Conditioned Diffusion (`E7`, `E8`, `E9`)** + mandatory random/shuffled falsification controls (requires provisioned local SLM weights).
  - **`Phase 5+`**: External generalization (e.g. Beijing benchmark comparison) & full interactive studio checkpoint integration.
- **Reconciled Sub-Item Evolutions Since `10-recommended-roadmap.md`**:
  1. Synchronized `[B, 16, 24, C]` PyTorch DataLoader (`Stage C.2` in `10-recommended-roadmap.md`) was **completed early in `Phase 4B-R.4B` (`D09`)**.
  2. Default configuration changed from `13ch` to **`hk-b` (`11ch`)** per `D01`; `E10` (`hk-a`/`hk-b`/`hk-c`/`hk-c-local-mask-v1`) applies first on `4C-0` CTDI and then on `4C-1`/`4C-2` diffusion.
  3. Differentiable physical `L_nonneg` begins in `Phase 4C-1` (alongside diffusion denoiser outputs), whereas universal `L_photo` is disabled (`0.0`).
  4. Legacy `A0–A6` ablations are superseded by **`E1`–`E10` + mandatory falsification controls** (`ST-VAE` and `LoRA SLM` optional extensions).
  5. Backend/UI capabilities unlock **incrementally** (`4C-0` $\to$ `4C-1` $\to$ `4C-2`) via `/api/capabilities`.

### 3.2 Phase Dependency Graph & Deliverables Summary

```mermaid
flowchart LR
    R7["Phase 4B-R.7<br/>Readiness Gate & Git Checkpoint<br/>(COMPLETE)"] --> P4C0["Phase 4C-0<br/>Metrics (ug/m3 on M_target) +<br/>Val Masking + E1/E2/E3 (incl. HK CTDI)"]
    P4C0 --> P4C1["Phase 4C-1<br/>Spatial-Temporal Diffusion (No SLM)<br/>E4 (hk-a) + E5 (hk-b) + E10 + L_nonneg"]
    P4C1 --> P4C2["Phase 4C-2<br/>Local SLM Weights + z_raw Cache +<br/>E6 (Non-LM MLP) + E7/E8/E9 + Controls"]
    P4C2 --> P5["Phase 5+<br/>Cross-City Generalization &<br/>Full Studio Checkpoint Wiring"]
```

| Phase | Objective | Mandatory Prerequisites | Required Implementations & Deliverables | Verification Criteria |
| :--- | :--- | :--- | :--- | :--- |
| **`Phase 4C-0`** | Reproducible HK benchmark harness, classical/ML baselines (`E1`, `E2`), & HK CTDI (`E3`) | `4B-R.7` sign-off + Git checkpoint + deterministic `val` masking protocol | `src/evaluation/metrics.py` (`MAE`, `RMSE`, guarded `MAPE`/`sMAPE`/`WAPE`), stateless window runner, `E1`–`E3` models, `results/hk/phase-4c-0/` across `12` test masks $\times$ `3` seeds `[42, 123, 2026]` | Zero cross-window test leakage, observed `M_observed==1` preserved `100%`, unit/integration tests pass |
| **`Phase 4C-1`** | Spatial-temporal conditional diffusion without SLM (`E4`, `E5`, `E10`) | `Phase 4C-0` metrics & CTDI reference + GPU compute for full 50-step sampling | Spatial Haversine GCN + 24h Temporal Transformer denoiser (`[B,16,24,5]`), numerical encoder, `L_nonneg`, `CRPS`/`PICP_95`/`MPIW_95` | CPU 10-step smoke test + 3-seed benchmark vs `E3` HK CTDI |
| **`Phase 4C-2`** | Test whether pretrained SLM conditioning beats numerical & non-LM controls (`E6`–`E9`) | `Phase 4C-1` diffusion backbone + trusted local SLM weights on disk | Offline `HuggingFaceSLMContextEncoder` verification, split `z_raw` cache, trainable projection + AdaLN, `E6` MLP + random/shuffled controls | Counterfactual leakage re-audit + block-bootstrap comparison `E7` vs `E5`/`E6`/controls |
