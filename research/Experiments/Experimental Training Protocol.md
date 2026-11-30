# Experimental Training & Evaluation Protocol

> [!IMPORTANT]
> **Phase 4B-R.4B Protocol Reconciliation (Decisions D01, D08, D09, D12):**
> Section 1 & Section 2 below reflect an early Phase 0/1 conceptual draft (`18,412 / 3,946 / 3,946`, `[32, 16, 24, 13]`, seeds `[42, 123, 999]`) and are **superseded** by the authoritative frozen Dataset v1.0 + `configs/hong_kong_dataset_contract.json` & `configs/experiment_masking.yaml` contracts:
> - **Chronological Purge-Buffered Splits**: Train `294,160` windows (`18,385` groups, `2019-01-01 00:00`–`2021-02-05 23:00`), Buffer 1 (`752` windows, `2021-02-06`), Val `62,608` windows (`3,913` groups, `2021-02-07 00:00`–`2021-07-20 23:00`), Buffer 2 (`752` windows, `2021-07-21`), Test `62,224` windows (`3,889` groups, `2021-07-22 00:00`–`2021-12-31 23:00`). Total: `418,992` active / `420,496` calendar windows.
> - **Default Feature Tensor Geometry**: Synchronized **`[B, 16, 24, 11]`** under **`hk-b`** (5 pollutants + 6 ERA5 met, `m/s` wind speed), or `[B, 16, 24, 5]` (`hk-a`) / `[B, 16, 24, 13]` (`hk-c` ablation).
> - **Experiment Seeds (`configs/experiment_masking.yaml`)**: `[42, 123, 2026]`.
> - **Phase 4B-R.6 Target, Loss & Fairness Reconciliation (`2026-11-29`)**:
>   - Numerical model input is `[B, 16, 24, C]` (`C = 11` default under `hk-b`), whereas supervised targets and diffusion states are strictly **`[B, 16, 24, 5]`** (`PM2.5`, `PM10`, `NO2`, `SO2`, `O3` in `ug/m3`) evaluated exclusively on `M_target = M_natural AND M_hide AND target_selector` per [hk_architecture_contract_v1.json](../../configs/hk_architecture_contract_v1.json).
>   - Provisional conditioning defaults (`d_context = 128`, station-level `[B, 16, D_context]`) are CPU-friendly engineering defaults subject to Phase 4C empirical validation (`512` and regional `[B, D_context]` retained as ablations).
>   - Execution follows the roadmap strictly: **Phase 4C-0** (evaluation harness + baselines + HK CTDI) $\to$ **Phase 4C-1** (numerical spatial-temporal diffusion) $\to$ **Phase 4C-2** (SLM-conditioned diffusion & controls). Zero models are trained in Phase 4B-R.6.

---

## 1. Dataset Partitioning

- **Study Period**: `2019-01-01 00:00` to `2021-12-31 23:00` ($26,304$ hours across 16 stations).
- **Training Set (70%)**: $18,412$ hours (`2019-01-01 00:00` to `2021-02-05 03:00`).
- **Validation Set (15%)**: $3,946$ hours (`2021-02-05 04:00` to `2021-07-18 13:00`).
- **Test Set (15%)**: $3,946$ hours (`2021-07-18 14:00` to `2021-12-31 23:00`).

---

## 2. Training Hyperparameters

| Hyperparameter | Value | Description |
| :--- | :---: | :--- |
| **Batch Size** ($B$) | $32$ | 24-hour multi-modal windows $[32, 16, 24, 13]$ |
| **Diffusion Steps** ($N$) | $50$ | Forward noise injection steps (cosine schedule) |
| **Optimizer** | AdamW | Weight decay: $10^{-4}$ |
| **Learning Rate** | $1 \times 10^{-4}$ | Cosine annealing with 5-epoch warmup |
| **Max Epochs** | $100$ | Early stopping on validation loss (patience: 15 epochs) |
| **Random Seeds** | `[42, 123, 999]` | All experiments repeated across 3 seeds |
| **Sampling Count** | $50$ | Number of reverse diffusion trajectories per test sample |
