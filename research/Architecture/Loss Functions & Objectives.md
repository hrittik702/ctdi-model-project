# Loss Functions & Optimization Objectives

> [!WARNING]
> **Phase 4B-R.6 Critical Mathematical & Scientific Supersession Notice (`2026-11-29`):**
> Three defects in the historical Phase 0/4A draft below (Sections 1–3) are **superseded** by [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json) and verified reference specs in `src/architecture/contract.py`:
> 1. **Mask Notation Defect (`1 - M_eval` Superseded)**: Stored benchmark masks use `M_natural == 0` for natural sensor dropouts (`NaN`), so naive `1 - M_eval` erroneously includes naturally missing `NaN` cells! Supervised denoising/reconstruction losses MUST be computed **strictly over `M_target = M_natural AND M_hide AND target_channel_selector`** (`shape [B, 16, 24, 5]`, 5 criteria pollutants only), with explicit zero-safe division when `sum(M_target) == 0` (`compute_masked_denoising_loss_spec()`). Observed inputs must use `torch.where(M_observed > 0, x_norm, 0.0)` instead of `x_0 * M` (`NaN * 0 = NaN`).
> 2. **Normalized Non-Negativity Bug (`ReLU(-x_hat_0)^2` Superseded)**: Applying `ReLU(-x_hat_0)^2` directly to Z-score-normalized predictions penalizes valid below-mean positive pollutant concentrations! Non-negativity regularization MUST convert normalized 5-pollutant clean estimates into physical units (`ug/m3`) via **differentiable PyTorch operations** (never detaching through NumPy):
>    $$\hat{\mathbf{x}}_{\text{phys}} = \hat{\mathbf{x}}_{0,\text{norm}} \odot \boldsymbol{\sigma}_5 + \boldsymbol{\mu}_5, \qquad \mathcal{L}_{\text{nonneg}} = \frac{1}{\max(1, \sum M_{\text{elig}})} \sum M_{\text{elig}} \odot \operatorname{ReLU}(-\hat{\mathbf{x}}_{\text{phys}})^2$$
> 3. **Photochemical `NO2–O3` Penalty Disabled by Default (`lambda_2 = 0.0`)**: Empirical inspection of `12,026` daytime (`08:00–17:00 HKT`) Hong Kong training windows in `X_train.npz` showed that **`35.8%` (`4,305 / 12,026`) have $r(\text{NO}_2, \text{O}_3) > -0.3$** and **`22.3%` (`2,682 / 12,026`) have strictly positive correlation ($r > 0$)** (rising to `52.3% > -0.3` at roadside Mong Kok and `44.8% > -0.3` during autumn regional PRD co-transport). Enforcing `max(0, Corr + 0.3)` universally is scientifically unsupported and is classified as **`heuristic_experimental_disabled_by_default`** (`lambda_2 = 0.0`).

---

## Historical Pre-Reconciliation Formulation (`2026-09` Reference — Superseded Above)

## 1. Denoising Score-Matching Loss

Following standard DDPM formulations, the core objective trains the network to predict the injected Gaussian noise $\boldsymbol{\epsilon} \sim \mathcal{N}(\mathbf{0}, \mathbf{I})$.

Crucially, the loss is computed **strictly on simulated missing entries** ($\mathbf{M}_{\text{eval}} = 0$):

$$\mathcal{L}_{\text{diff}}(\theta) = \mathbb{E}_{k, \mathbf{x}_0, \boldsymbol{\epsilon}} \left[ \frac{1}{\sum (1 - M)} \left\| (\mathbf{1} - \mathbf{M}_{\text{eval}}) \odot \left( \boldsymbol{\epsilon} - \boldsymbol{\epsilon}_\theta(\mathbf{x}_k, k, \mathbf{z}_C, \mathbf{x}_0 \odot \mathbf{M}_{\text{eval}}) \right) \right\|_2^2 \right]$$

---

## 2. Physical & Chemical Regularization Loss

To prevent physically impossible generations, we introduce composite regularizers:

### 2.1 Non-Negativity Constraint
Air pollutant concentrations are strictly non-negative:
$$\mathcal{L}_{\text{nonneg}} = \frac{1}{S \cdot K \cdot C} \sum_{s,t,c} \text{ReLU}(-\hat{\mathbf{x}}_{0, s,t,c})^2$$

### 2.2 Photochemical Ozone Consistency
During daylight hours ($08:00\text{--}17:00$ HKT), photochemical reactions dictate a strong negative covariance between $\text{NO}_2$ and $\text{O}_3$ in the presence of sunlight:
$$\mathcal{L}_{\text{photo}} = \max\left( 0, \text{Corr}(\hat{\text{NO}}_2, \hat{\text{O}}_3) + 0.3 \right)$$
Penalizes positive daytime correlations between $\text{NO}_2$ and $\text{O}_3$.

---

## 3. Composite Training Objective

$$\mathcal{L}_{\text{total}}(\theta) = \mathcal{L}_{\text{diff}}(\theta) + \lambda_1 \mathcal{L}_{\text{nonneg}} + \lambda_2 \mathcal{L}_{\text{photo}}$$
where $\lambda_1 = 0.1$ and $\lambda_2 = 0.05$.
