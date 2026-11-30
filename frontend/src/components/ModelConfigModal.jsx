import React from 'react';
import { X, Cpu, ShieldCheck } from 'lucide-react';
import { Button, Chip } from '@heroui/react';

export default function ModelConfigModal({ isOpen, onClose, modelConfig = null }) {
  if (!isOpen) return null;

  const inCh = modelConfig?.input_channels || modelConfig?.in_features || 11;
  const activeCfg = modelConfig?.active_config_id || 'hk-b';

  const configs = [
    { label: 'Target Architecture', value: modelConfig?.architecture || '16-Station Spatial Graph + 24h Temporal Transformer Conditional Diffusion' },
    { label: 'Contract Version', value: modelConfig?.version || 'Hong Kong Architecture Contract v1.0.0' },
    { label: 'Active Dataset Configuration', value: `${activeCfg} (${inCh} input channels)` },
    { label: 'Numerical Input Shape', value: `[B, 16, 24, ${inCh}] + M_observed [B, 16, 24, ${inCh}]` },
    { label: 'Target Pollutant Shape', value: '[B, 16, 24, 5] (pm25, pm10, no2, so2, o3)' },
    { label: 'Native SLM Dim (d_slm)', value: `Model-dependent (reported ${modelConfig?.d_slm_candidate || 896} for Qwen2.5-0.5B; unverified locally)` },
    { label: 'Projected Context Dim (d_context)', value: `${modelConfig?.d_context_provisional || 128} provisional default (512 experimental alternative)` },
    { label: 'Spatial Conditioning', value: modelConfig?.conditioning_granularity || 'station_level [B, 16, D_context] (provisional default)' },
    { label: 'Denoiser Hidden Dim (d_model)', value: `${modelConfig?.d_model || 128} dimensions (${modelConfig?.n_heads || 4} heads, d_head=${modelConfig?.d_head || 32})` },
    { label: 'Objective & Physical Constraints', value: modelConfig?.loss_function || 'Masked Denoising on M_target==1 + Differentiable Physical Non-Negativity' },
    { label: 'Photochemical NO2–O3 Penalty', value: 'Disabled by default (heuristic experimental hypothesis only)' },
    { label: 'Runtime Framework', value: modelConfig?.framework || 'Unavailable' },
    { label: 'Execution Device', value: String(modelConfig?.device || 'unavailable').toUpperCase() },
    { label: 'Implementation Status', value: 'Not Implemented — Scheduled for Phase 4C-0 / 4C-1 / 4C-2' },
    { label: 'Loaded Checkpoint', value: modelConfig?.checkpoint_path || 'None (No models trained yet)' }
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 select-none motion-modal-backdrop"
      style={{
        backgroundColor: 'rgba(0, 0, 0, 0.55)',
        backdropFilter: 'blur(8px)'
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-white dark:bg-zinc-900 w-full max-w-xl rounded-3xl border border-slate-200/90 dark:border-zinc-800 shadow-2xl overflow-hidden p-6 space-y-5 motion-modal-content">
        <div className="flex items-center justify-between border-b border-slate-100 dark:border-zinc-800 pb-3">
          <div className="flex items-center gap-2.5">
            <div className="p-2 bg-indigo-50 dark:bg-indigo-950/50 text-indigo-600 rounded-xl">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-slate-900 dark:text-zinc-100 text-base">Architecture Contract & Specifications</h3>
                <Chip color="warning" variant="soft" size="sm" className="h-5 text-[10px] font-bold">
                  <Chip.Label>Specification Only</Chip.Label>
                </Chip>
              </div>
              <p className="text-xs text-slate-400 dark:text-zinc-500">Reconciled Hong Kong Phase 4B-R.6 Contract (Models Unimplemented)</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close model configuration"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-zinc-200 hover:bg-slate-100 dark:hover:bg-zinc-800 transition cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="divide-y divide-slate-100 dark:divide-zinc-800 max-h-96 overflow-y-auto pr-1 text-xs">
          {configs.map((c, i) => (
            <div key={i} className="py-2.5 flex items-center justify-between gap-4">
              <span className="text-slate-500 dark:text-zinc-400 font-medium shrink-0">{c.label}</span>
              <span className="font-mono font-semibold text-slate-800 dark:text-zinc-200 text-right">{c.value}</span>
            </div>
          ))}
        </div>

        <div className="p-3.5 bg-emerald-50/70 dark:bg-emerald-950/30 rounded-2xl border border-emerald-200/60 dark:border-emerald-800/40 flex items-center gap-2.5 text-xs text-emerald-800 dark:text-emerald-300">
          <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>Zero leakage: Normalization statistics fitted strictly on train split across 16 Hong Kong stations.</span>
        </div>

        <div className="flex justify-end pt-1">
          <Button
            size="sm"
            variant="primary"
            onPress={onClose}
            className="bg-indigo-600 hover:bg-indigo-700 text-white font-bold px-6 cursor-pointer"
          >
            Close
          </Button>
        </div>
      </div>
    </div>
  );
}
