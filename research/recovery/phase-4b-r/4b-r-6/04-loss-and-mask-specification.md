# Phase 4B-R.6 — Mathematical Loss & Mask Specification (`Steps F & G`)

**Spec Validators:** [`src/architecture/contract.py`](../../../../src/architecture/contract.py) (`compute_canonical_masks`, `convert_legacy_eval_mask`, `validate_mask_contract`, `prepare_safe_observed_input_torch`, `inverse_zscore_pollutants_torch`, `compute_masked_denoising_loss_spec`, `compute_physical_nonnegativity_loss_spec`)

---

## 1. Standardized Boolean Mask Algebra (`Step F`)

Historical documentation used `1 - M_eval` as the loss mask without explicitly guarding naturally missing source observations (`M_natural == 0`). Phase 4B-R.6 enforces unambiguous Boolean masks (`1 = True`, `0 = False`):

| Mask Symbol | Shape | Logical Definition | Physical Meaning & Usage Boundary |
| :--- | :---: | :--- | :--- |
| **`M_natural`** | `[B, 16, 24, C]` | Native finite measurement in source dataset | `1` where a genuine non-NaN sensor/reanalysis value exists; `0` at natural telemetry dropouts (`55,876` AQ NaNs preserved bit-for-bit, or remote station traffic in `hk-c-local-mask-v1`). |
| **`M_hide`** | `[B, 16, 24, C]` | Controlled artificial hiding mask | `1` at cells withheld specifically for self-supervised masking or frozen benchmark evaluation (`mcar_*`, `block_*`, `outage_*`). Stored `masks/*.npz` files already precompute `M_target` directly; legacy `M_eval` (`1=keep, 0=hide`) converts explicitly via `convert_legacy_eval_mask()`. |
| **`M_observed`** | `[B, 16, 24, C]` | `M_natural AND NOT M_hide` | Exact set of positions visible to models and `EnvironmentalContextBuilder`. Unobserved entries (`M_observed == 0`) are wiped cleanly via `torch.where(M_observed > 0, x_norm, 0.0)` — **never** `x_0 * M` (`NaN * 0.0 == NaN` in IEEE-754!). |
| **`M_target`** | `[B, 16, 24, 5]` | `(M_natural AND M_hide) AND target_channel_selector` | **Strict supervised loss & benchmark evaluation domain.** Covers strictly the `5` criteria pollutants (`pm25`, `pm10`, `no2`, `so2`, `o3`). Natural missingness (`M_natural == 0`) and auxiliary met/traffic channels (`c >= 5`) are **never** included. |
| **`M_inference_needed`** | `[B, 16, 24, 5]` | `(NOT M_observed)[..., :5]` | Deployment imputation union: encompasses **both** artificially hidden controlled cells (`M_target == 1`) **and** naturally missing sensor dropouts (`M_natural == 0` where no ground truth exists). Inference fills all of `M_inference_needed == 1`, whereas supervised metrics score strictly `M_target == 1`. |

### Empty Target Protection
When a window or batch has $\sum \mathbf{M}_{\text{target}} = 0$ (e.g., all slots naturally observed or zero hidden evaluation points), `compute_masked_denoising_loss_spec()` returns a differentiable zero (`prediction.sum() * 0.0`) rather than dividing by zero (`NaN`).

---

## 2. Diffusion Reconstruction & Denoising Objectives (`Step G`)

- **Unresolved Choice Preserved Honestly**: Phase 4B-R.6 records three valid conditional diffusion parameterizations without prematurely hardcoding one before `Phase 4C-1` ablations:
  1. **$\boldsymbol{\epsilon}$-Prediction (DDPM / CSDI primary candidate)**: Predict normalized Gaussian noise $\hat{\boldsymbol{\epsilon}}_\theta(\mathbf{x}_k, k, \mathbf{z}_C, \mathbf{x}_{\text{obs}}, \mathbf{M}_{\text{obs}})$ over `[B, 16, 24, 5]`; reconstruct Tweedie estimate $\hat{\mathbf{x}}_0 = (\mathbf{x}_k - \sqrt{1 - \bar{\alpha}_k}\hat{\boldsymbol{\epsilon}}_\theta)/\sqrt{\bar{\alpha}_k}$ when applying physical constraints (gated/weighted by signal-to-noise ratio at high noise levels $k$).
  2. **Direct Clean-Sample ($\hat{\mathbf{x}}_0$) Prediction**: Directly output normalized pollutant estimates `[B, 16, 24, 5]` so physical-unit inverse scaling applies directly without high-$k$ amplification instability.
  3. **$v$-Prediction**: Balanced noise/clean parameterization for cosine schedules.
- **Training vs Evaluation Spaces**:
  - Optimization runs in train-only Z-score space so the `5` criteria pollutants (`SO2 ~ 5 ug/m3` vs `PM10 ~ 31 ug/m3`) have comparable gradient scales.
  - Benchmark evaluation (`Phase 4C-0`) converts medians and ensemble samples back into **physical concentration units ($\mu\text{g/m}^3$)** as primary metrics on `M_target == 1`.

---

## 3. Corrected Differentiable Physical Non-Negativity Regularizer

- **Previous Mathematical Bug**: Historical documentation wrote $\mathcal{L}_{\text{nonneg}} = \operatorname{mean}(\operatorname{ReLU}(-\hat{\mathbf{x}}_0)^2)$ directly on normalized predictions. Because pollutant concentrations in Hong Kong are right-skewed positive variables, valid low-pollution observations routinely take Z-scores in $[-1.5, 0)$ (e.g. `z = -0.5` corresponds to `+12.1 ug/m3` for `PM2.5` since $\mu = 18.40, \sigma = 12.55$). Penalizing `x_norm < 0` biased the model upward toward the mean!
- **Corrected Differentiable PyTorch Formulation**:
  $$\hat{\mathbf{x}}_{\text{phys}} = \hat{\mathbf{x}}_{0,\text{norm}} \odot \boldsymbol{\sigma}_{5,\text{train}} + \boldsymbol{\mu}_{5,\text{train}}, \qquad \mathcal{L}_{\text{nonneg}} = \frac{1}{\max(1, \sum \mathbf{M}_{\text{elig}})} \sum \mathbf{M}_{\text{elig}} \odot \operatorname{ReLU}(-\hat{\mathbf{x}}_{\text{phys}})^2$$
  Optionally normalized by $\boldsymbol{\sigma}_5$ (`scale_by_std=True`) so loss magnitude aligns cleanly across pollutants (`SO2` vs `PM10`). All steps execute purely via PyTorch tensor operations without `.numpy()` calls so gradients backpropagate cleanly into trainable denoiser/conditioning weights.

---

## 4. Empirical Audit & Default Disablement of Photochemical `NO2–O3` Penalty

Historical documentation (`Loss Functions & Objectives.md`) proposed a universal daytime (`08:00–17:00 HKT`) penalty:
$$\mathcal{L}_{\text{photo}} = \max(0, \operatorname{Corr}(\widehat{\text{NO}}_2, \widehat{\text{O}}_3) + 0.3), \quad \lambda_2 = 0.05.$$

Evaluating `12,026` non-empty midnight-anchored (`00:00–23:00 HKT`) daytime slices (`08:00–17:00 HKT`, $\ge 6$ valid paired hours, non-zero variance) across `data/final/CTDI_AirPollution_TrainingDataset_v1.0/train/X_train.npz` established:

| Subgroup Audited in `X_train.npz` | Valid Windows ($N$) | Mean Pearson $r(\text{NO}_2,\text{O}_3)$ | Fraction with $r > -0.3$ (Falsely Penalized!) | Fraction with $r > 0$ (Strictly Positive) |
| :--- | :---: | :---: | :---: | :---: |
| **All Hong Kong Stations Combined** | `12,026` | `-0.403` | **`35.8%`** (`4,305 / 12,026`) | **`22.3%`** (`2,682 / 12,026`) |
| General Stations (urban/suburban) | `9,770` | `-0.422` | `34.1%` | `20.8%` |
| **Roadside Stations** (e.g. `CB`, `C`, `MK`) | `2,256` | `-0.320` | **`43.2%`** (`MK`: **`52.3%`**) | `29.1%` |
| **Autumn Regional Transport (`SON`)** | — | **`-0.290`** | **`44.8%`** | — |
| Low Solar / Overcast Regime | — | `+0.02` to `-0.25` | Frequent | Common |

**Classification & Decision**: Classified as **`heuristic_experimental_disabled_by_default`** (`enabled_by_default = False`, **`default_weight_lambda_photo = 0.0`**). In dense roadside street canyons (`MK`, `CB`), continuous primary $\text{NO}_x$ traffic titration plus turbulent mixing, overcast boundary layers, and regional Pearl River Delta autumn plume co-transport routinely produce weak negative or positive daytime `NO2–O3` correlations. Enforcing `Corr <= -0.3` universally would actively corrupt real physical chemistry; any future study must test it strictly as an optional regime-conditional hypothesis in `Phase 4C-2`.
