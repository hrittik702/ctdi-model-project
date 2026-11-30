# Phase 4B-R.5 — Hong Kong Semantic Context Usage Guide (`Step M`)

## 1. Default Synchronized Sample & Batch Encoding (`hk-b`, `11` Channels)

```python
from torch.utils.data import DataLoader
from src.dataset import HongKongSpatialTemporalDataset, to_model_inputs
from src.context import (
    EnvironmentalContextBuilder,
    MockSLMContextEncoder,
    validate_hk_context_contract,
)

assert validate_hk_context_contract()["valid"] is True

# 1. Load synchronized test dataset (defaults to config_id="hk-b")
ds = HongKongSpatialTemporalDataset(split="test", benchmark_scenario="mcar_30")
builder = EnvironmentalContextBuilder()  # defaults to config_id="hk-b"
mock_encoder = MockSLMContextEncoder(d_slm=896, d_diff=128, pooling_strategy="mean")

# 2. Single synchronized 16-station sample -> [16, 128] station embeddings
bundle_1 = builder.encode_dataset_sample(ds[0], encoder=mock_encoder)
# bundle_1.embeddings.shape == torch.Size([16, 128])
# bundle_1.raw_pooled_embeddings.shape == torch.Size([16, 896])
# len(bundle_1.prompts) == 16

# 3. Lightweight DataLoader batch -> [B, 16, 128] station or [B, 128] regional embeddings
batch = next(iter(DataLoader(ds, batch_size=4, shuffle=False)))
batch_station = builder.encode_dataset_sample(batch, encoder=mock_encoder)
# batch_station.embeddings.shape == torch.Size([4, 16, 128])

batch_regional = builder.encode_dataset_sample(
    batch, encoder=mock_encoder, granularity="synchronized_regional"
)
# batch_regional.embeddings.shape == torch.Size([4, 128])

# 4. Safe adaptation directly from normalized to_model_inputs(batch) (target_physical absent)
model_only = to_model_inputs(batch)
batch_from_norm = builder.encode_dataset_sample(
    model_only,
    encoder=mock_encoder,
    representation="normalized",
    normalization_mode="z_score",
)
```

---

## 2. Configuration-Specific Station Context (`hk-a`, `hk-c`, `hk-c-local-mask-v1`)

```python
for cid in ("hk-a", "hk-b", "hk-c", "hk-c-local-mask-v1"):
    ds_cfg = HongKongSpatialTemporalDataset(split="test", config_id=cid, benchmark_scenario="mcar_10")
    b_cfg = EnvironmentalContextBuilder(config_id=cid)
    # Station 66 (Sham Shui Po, urban <=10 km) vs Station 76 (Tap Mun, rural >10 km)
    ctx_66 = b_cfg.build_station_context_from_sample(ds_cfg[0], station_id=66)
    ctx_76 = b_cfg.build_station_context_from_sample(ds_cfg[0], station_id=76)
```

---

## 3. Explicit Pretrained HuggingFace Encoder Configuration (Offline-Safe)

```python
from src.context import create_slm_encoder

# Instantiates configuration without downloading weights (local_files_only=True, is_mock=False)
hf_encoder = create_slm_encoder(
    backend="huggingface",
    model_name_or_path="/path/to/provisioned/local/Qwen2.5-0.5B",
    revision="main",
    d_slm=896,
    d_diff=128,
    pooling_strategy="mean",
    eager_load=False,  # Call hf_encoder.load_model() once local weights are staged
)
```

---

## 4. Troubleshooting Common Errors
- `ValueError: Out-of-bounds physical values for channel 'pressure'`: A standardized Z-score array was passed without `representation="normalized"` and `normalization_mode="z_score"` (or `"log1p"`).
- `ValueError: Explicit metadata 'month=0' conflicts with timestamp`: Remove placeholder `month=0` keys so `extract_temporal_context()` derives verified `Asia/Hong_Kong` calendar fields from `start_timestamp`.
- `FileNotFoundError: Unable to load pretrained SLM ... local_files_only=True`: Expected when local HuggingFace weights have not been provisioned; use `MockSLMContextEncoder` explicitly for software testing rather than expecting silent fallback.
