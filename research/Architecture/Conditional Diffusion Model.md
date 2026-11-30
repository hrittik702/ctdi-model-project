# Conditional Diffusion Model Formulation

> [!IMPORTANT]
> **Phase 4B-R.6 Specification & Scope Reconciliation (`2026-11-29`):**
> - **Implementation Status**: **`PLANNED (Phase 4C-1 / Phase 4C-2)`** — no conditional diffusion module is implemented in `src/models/` yet.
> - **5-Pollutant Diffusion State vs. `C`-Channel Conditioning**: Forward noise injection $\mathbf{x}_k$ and reverse generation operate **strictly on the 5 target criteria pollutants** (`PM2.5`, `PM10`, `NO2`, `SO2`, `O3`) of shape **`[B, 16, 24, 5]`** (normalized). Auxiliary meteorological (`hk-b`) and traffic (`hk-c`) channels enter exclusively through the observed conditioning stream `(x_observed, M_observed)` of shape `[B, 16, 24, C]` (`torch.where(M_observed > 0, x_norm, 0.0)` — never `x_0 * M` which propagates `NaN * 0 = NaN`).
> - **Prediction Parameterization**: Both $\boldsymbol{\epsilon}$-prediction (CSDI/DDPM standard, default candidate) and direct $\hat{\mathbf{x}}_0$-prediction remain explicit Phase 4C-1 candidates documented in [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json); under $\boldsymbol{\epsilon}$-prediction, $\hat{\mathbf{x}}_0 = (\mathbf{x}_k - \sqrt{1 - \bar{\alpha}_k}\hat{\boldsymbol{\epsilon}}_\theta)/\sqrt{\bar{\alpha}_k}$ is reconstructed analytically when physical-unit constraints are evaluated.
> - **Mask Distinction**: At reverse sampling steps, observed pollutant entries (`M_observed[..., :5] == 1`) are clamped/conditioned, while missing entries (`M_inference_needed = NOT M_observed[..., :5]`, comprising both controlled `M_target` and naturally missing slots) are generated; however, supervised training loss and benchmark metrics evaluate **strictly on `M_target == 1`** (never on naturally missing positions where `M_natural == 0`).

---

## 1. Denoising Diffusion Probabilistic Model (DDPM)

Following Tashiro et al. (CSDI 2021) and Ho et al. (DDPM 2020), the forward process adds Gaussian noise to the true ground-truth tensor $\mathbf{x}_0$ over $N = 50$ discrete diffusion steps:

$$q(\mathbf{x}_k \mid \mathbf{x}_0) = \mathcal{N}\left(\mathbf{x}_k; \sqrt{\bar{\alpha}_k} \mathbf{x}_0, (1 - \bar{\alpha}_k) \mathbf{I}\right)$$

where:
- $\beta_k \in [\beta_1, \beta_N]$ follows a smooth cosine variance schedule:
  $$\bar{\alpha}_k = \frac{f(k)}{f(0)}, \quad f(k) = \cos\left( \frac{k/N + s}{1 + s} \cdot \frac{\pi}{2} \right)^2$$
- $\alpha_k = 1 - \beta_k$ and $\bar{\alpha}_k = \prod_{s=1}^k \alpha_s$.

---

## 2. Reverse Denoising Sampling

The reverse transition $p_\theta(\mathbf{x}_{k-1} \mid \mathbf{x}_k, \mathbf{z}_C, \mathbf{x}_0 \odot \mathbf{M})$ is parameterized as:

$$\mathbf{x}_{k-1} = \frac{1}{\sqrt{\alpha_k}} \left( \mathbf{x}_k - \frac{\beta_k}{\sqrt{1 - \bar{\alpha}_k}} \boldsymbol{\epsilon}_\theta(\mathbf{x}_k, k, \mathbf{z}_C, \mathbf{x}_0 \odot \mathbf{M}) \right) + \sigma_k \mathbf{z}$$
where $\mathbf{z} \sim \mathcal{N}(\mathbf{0}, \mathbf{I})$ for $k > 1$, and $\mathbf{z} = \mathbf{0}$ for $k = 1$.

### Imputation Reconstruction Condition
At each reverse step $k$, known observations are preserved by resetting:
$$\mathbf{x}_{k-1} \leftarrow \mathbf{M} \odot \mathbf{x}_{0, k-1} + (1 - \mathbf{M}) \odot \mathbf{x}_{k-1}$$
where $\mathbf{x}_{0, k-1} \sim q(\mathbf{x}_{k-1} \mid \mathbf{x}_0)$ is the forward noised ground truth. This guarantees exact preservation of true sensor readings.
