# Conditioning Mechanism: AdaLN & Cross-Attention

> [!IMPORTANT]
> **Phase 4B-R.6 Conditioning Granularity & Interface Reconciliation (`2026-11-29`):**
> Upstream context encoding (`src/context/`) is reconciled with the future denoiser specification in [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json):
> - **Primary Provisional Interface**: Station-level semantic context $\mathbf{Z}_{\text{station}} \in \mathbb{R}^{B \times 16 \times D_{\text{context}}}$ (`D_context = 128` provisional CPU-friendly default; `512` experimental alternative).
> - **Explicit Experimental Alternatives**: Regional context $\mathbf{z}_{\text{regional}} \in \mathbb{R}^{B \times D_{\text{context}}}$ (`granularity="regional"`) and hierarchical station+regional conditioning (`granularity="hierarchical_station_plus_regional"`). Regional embeddings must **never** be silently broadcast to `[B, 16, D]` and labeled `station_level` (validated by `validate_conditioning_granularity()`).
> - **Temporal Indexing & Fusion Rules (Planned for Phase 4C-1 / 4C-2 — Not Yet Implemented)**:
>   1. *AdaLN / FiLM (Primary)*: $\mathbf{c}_{b,s} = \mathbf{W}_{\text{ctx}}\mathbf{z}_{\text{station},b,s} + \mathbf{e}_{k,b} \in \mathbb{R}^{B \times 16 \times d_{\text{cond}}}$, broadcast across time only via `unsqueeze(2)` $\to [B, 16, 1, d_{\text{model}}]$ to modulate $\mathbf{H} \in \mathbb{R}^{B \times 16 \times 24 \times d_{\text{model}}}$ while preserving exact station alignment $s \in \{0,\dots,15\}$.
>   2. *Cross-Attention (Experimental)*: Station $s$ temporal queries $[B, 24, d_{\text{model}}]$ attend strictly to station $s$ token keys/values $[B, L, d_{\text{model}}]$.
>   3. *Concatenation + $1\times 1$ Projection (Experimental)*: Expand `[B, 16, 1, D_context] -> [B, 16, 24, D_context]` and project jointly with numerical conditioning features.

---

## 1. Dual Conditioning Architecture

The conditional denoising network incorporates two complementary conditioning streams:
1. **Low-Level Numerical Conditioning**: The masked observation tensor $\mathbf{x}_0 \odot \mathbf{M}$ and diffusion step embedding $\mathbf{e}_k$.
2. **High-Level Semantic Conditioning**: The SLM context vector $\mathbf{z}_C \in \mathbb{R}^{d_{\text{diff}}}$.

---

## 2. Adaptive Layer Normalization (AdaLN)

For intermediate residual feature maps $\mathbf{h} \in \mathbb{R}^{B \times S \times K \times d}$, AdaLN dynamically modulates scale and shift:

$$\text{AdaLN}(\mathbf{h}, \mathbf{z}_C, \mathbf{e}_k) = \boldsymbol{\gamma}(\mathbf{z}_C + \mathbf{e}_k) \odot \left( \frac{\mathbf{h} - \mu(\mathbf{h})}{\sigma(\mathbf{h})} \right) + \boldsymbol{\beta}(\mathbf{z}_C + \mathbf{e}_k)$$

where:
- $\boldsymbol{\gamma}(\cdot)$ and $\boldsymbol{\beta}(\cdot)$ are linear projection heads initialized near zero (so initial training matches unconditioned dynamics).
- $\mu(\mathbf{h})$ and $\sigma(\mathbf{h})$ are channel-wise mean and standard deviation.

---

## 3. Cross-Attention Option

For fine-grained multi-token token prompt conditioning:
$$\mathbf{H}_{\text{cross}} = \text{softmax}\left(\frac{\mathbf{H} \mathbf{W}_Q (\mathbf{H}_{\text{slm}} \mathbf{W}_K)^T}{\sqrt{d_k}}\right) \mathbf{H}_{\text{slm}} \mathbf{W}_V$$
where queries come from intermediate spatio-temporal features, and keys/values come from the tokenized SLM sequence.
