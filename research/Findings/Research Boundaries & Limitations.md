# Research Boundaries & Known Limitations

---

## 1. Source Fidelity vs. Exact Dataset Reproduction

- **Limitation**: While we have accurately reconstructed the source system schemas (607-link parent Speedmap, EPD criteria pollutants, IDW power $p=2$), reproducing the original authors' exact floating-point numbers byte-for-byte is impossible without access to their private local caches or raw code.
- **Scientific Impact**: Benchmarking will test the fidelity of our reconstructed dataset against their published performance metrics (MAE/RMSE), noting any residual variance as source-system variance.

---

## 2. Spatial Point Centroid Approximation

- **Limitation**: Road links are linear geometries with varying lengths ($100\text{m}$ to $3\text{km}$), but following CTDI Section III-A, they are approximated as dimensionless spatial points located at their geographic midpoints.
- **Scientific Impact**: High-curvature roads or extensive highway segments are collapsed to single coordinate pairs, which may introduce minor spatial smoothing in IDW calculations.

---

## 3. Hourly Temporal Aggregation of Categorical Congestion

- **Limitation**: Road saturation levels are reported at 5-minute intervals as discrete strings (`GOOD`, `AVERAGE`, `BAD`). Aggregating 12 snapshots into a single hourly float requires numerical averaging of categorical labels.
- **Scientific Impact**: Hourly averages (e.g., $0.35$) represent fractional congestion intensity rather than discrete traffic states.

---

## 4. Test-Time Sampling Latency of Diffusion Models

- **Limitation**: Generating 50 posterior trajectories across 50 reverse diffusion steps requires $50 \times 50 = 2,500$ forward evaluations of the denoising backbone per test sample.
- **Scientific Impact**: Point regression models (like CTDI or BRITS) produce imputations in a single feedforward pass ($<10\text{ms}$), whereas diffusion sampling requires $\approx 1\text{--}3\text{ seconds}$ per batch.

---

## 5. Semantic Context Conditioning & SLM Infrastructure Limitations (Phase 4B-R.5, `2026-11-29`)

- **Unverified Pretrained SLM Inference Locally**: While `HuggingFaceSLMContextEncoder` implements offline-safe loading (`local_files_only=True`, `trust_remote_code=False`, zero silent fallback to mock), no trusted local pretrained SLM weights exist in the workspace (`~/.cache/huggingface` absent). Real pretrained SLM inference is therefore classified as **`NOT VERIFIED`** until weights are explicitly provisioned. `MockSLMContextEncoder` (`is_mock=True`) is strictly for software verification.
- **Empirical Utility Not Yet Demonstrated**: Whether natural-language SLM embeddings add predictive or calibration value beyond direct numerical meteorological/missingness conditioning (since both derive from the exact same model-visible observations) is an **untested scientific hypothesis** requiring controlled Phase 4C ablations.
- **Phase 4B-R.6 Architectural & Physical-Loss Boundaries (`2026-11-29`)**:
  - `d_context = 128` and station-level `[B, 16, D_context]` conditioning in [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json) are **provisional CPU-friendly engineering defaults**, not empirically proven optimal hyperparameters (`512` and regional `[B, D_context]` remain scheduled for Phase 4C-2 ablations).
  - Universal daytime photochemical `NO2–O3` anti-correlation regularization (`max(0, Corr + 0.3)`) does **not** hold across Hong Kong monitoring regimes (`35.8%` of `12,026` daytime training windows have $r > -0.3$ and `22.3%` have $r > 0$, especially at roadside stations and during autumn regional PRD co-transport) and is disabled by default (`lambda_photo = 0.0`).
  - All Hong Kong baseline, CTDI, and diffusion models (`src/models/`) and benchmark evaluation metrics (`src/evaluation/metrics.py`) remain **unimplemented** prior to Phase 4C-0; the FastAPI/React application supports verified dataset, station, window, spatial, and leak-free context exploration while returning HTTP `501` for model execution.
- **Traffic Proxy & Archival Reproducibility**: Traffic features in `hk-c` reflect a 6-link Cross-Harbour tunnel IDW proxy (not local street traffic), and full re-extraction from the 36 external monthly TD SpeedMap ZIP archives remains deferred offline (`hk-b` 11-channel default avoids all traffic dependencies).
