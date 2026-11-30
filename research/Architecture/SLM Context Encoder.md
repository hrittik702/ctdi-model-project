# Environmental Context Builder & SLM Encoder

> [!WARNING]
> **Phase 4B-R.5 Supersession Notice (`2026-11-29`):**
> The conceptual pseudocode in Section 1 & Section 2 below (`Wind ... km/h`, unmasked `1/L` token average, unversioned 13-channel assumptions) is **superseded** by the verified implementation in `src/context/{contract,context_features,context_serializer,context_builder,slm_encoder}.py` and [hk_context_contract_v1.json](../../configs/hk_context_contract_v1.json):
> - Canonical wind speed unit is **`m/s`** (not `km/h`), wind direction uses circular averaging with concentration `R`, and default feature configuration is **`hk-b`** (`11` channels, traffic excluded).
> - Token pooling uses attention-mask-aware `mean`, padding-side-safe `last_token`, or `attention_pool`.
> - `MockSLMContextEncoder` (`is_mock=True`) is strictly separated from `HuggingFaceSLMContextEncoder` (`local_files_only=True`, zero silent fallback; **real pretrained inference NOT VERIFIED locally due to absent local weights**).
> - **Phase 4B-R.6 Dimension & Gradient Ownership Reconciliation (`2026-11-29`)**: Native SLM hidden size `d_slm` (model-dependent; `896` reported for `Qwen/Qwen2.5-0.5B`, unverified locally) is separated from projected context dimension `d_context` (**`128` provisional CPU-friendly default**; **`512` experimental alternative**; `use_projection=False` preserves native `d_slm`). `HuggingFaceSLMContextEncoder.encode_tokens()` executes frozen backbones under `torch.no_grad()` (not `torch.inference_mode()`) so detached `z_raw` tensors support standard PyTorch autograd through downstream trainable projection adapters (`encoder.projection`) in Phase 4C-2. Current deterministic projections are untrained test initializations, not trained semantic adapters.

---

## 1. Deterministic Context Synthesis

The context builder (`src/context/builder.py`) converts numerical aggregates of each 24-hour window into structured atmospheric English descriptors:

```python
class EnvironmentalContextBuilder:
    def build_prompt(
        self,
        station_name: str,
        station_type: str,
        date_str: str,
        met_summary: Dict[str, float],
        traffic_summary: Dict[str, float]
    ) -> str:
        prompt = (
            f"[ATMOSPHERIC CONTEXT: HONG KONG]\n"
            f"Date: {date_str} | Target Station: {station_name} ({station_type})\n"
            f"Meteorology: Temp {met_summary['temp']:.1f}°C, RH {met_summary['rh']:.0f}%, "
            f"Pressure {met_summary['pres']:.1f} hPa, Wind {met_summary['ws']:.1f} km/h from {met_summary['wd']}°.\n"
            f"Urban State: Corridor Traffic Speed {traffic_summary['speed']:.1f} km/h, "
            f"Saturation Level: {traffic_summary['congestion']}.\n"
            f"Synoptic Evaluation: {self._deduce_synoptic_regime(met_summary)}"
        )
        return prompt
```

---

## 2. SLM Embedding Extraction

The prompt is tokenized and passed through a lightweight Small Language Model:
$$\mathbf{H} = \text{SLM}(\text{Tokens}) \in \mathbb{R}^{L \times d_{\text{slm}}}$$

The contextual representation is obtained via mean-pooling across non-padding tokens:
$$\mathbf{z}_{\text{raw}} = \frac{1}{L} \sum_{l=1}^L \mathbf{H}_l$$

A trainable projection layer aligns the embedding dimension to the diffusion model:
$$\mathbf{z}_C = \mathbf{W}_p \mathbf{z}_{\text{raw}} + \mathbf{b}_p \in \mathbb{R}^{d_{\text{diff}}}$$
where $W_p \in \mathbb{R}^{d_{\text{diff}} \times d_{\text{slm}}}$ is updated during diffusion training while the SLM weights remain frozen.
