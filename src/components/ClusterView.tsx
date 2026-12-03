import React from 'react';
import type { ClusterResponse } from '../types';

interface ClusterViewProps {
  cluster: ClusterResponse | null;
}

export function ClusterView({ cluster }: ClusterViewProps) {
  if (!cluster) {
    return <div className="py-12 text-sm text-slate-400">Inspecting cloud server files...</div>;
  }

  return (
    <div className="space-y-10">
      <div className="border-b border-slate-800/80 pb-6">
        <h1 className="font-display text-3xl font-bold tracking-wide text-slate-50 md:text-4xl">
          Cloud Cluster Inventory &amp; Configs
        </h1>
        <p className="mt-1.5 text-sm text-slate-400">
          {cluster.binaries.length} Windows server executables · {cluster.totalCfgCount} service configs ·{' '}
          {cluster.totalXmlCount} XML data tables
        </p>
      </div>

      <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-5 text-sm leading-relaxed text-slate-200">
        <div className="font-semibold text-amber-300">Runtime Migration Note</div>
        <p className="mt-1 text-xs text-slate-300">
          The native Star Conflict cloud executables (<span className="font-mono">Shard.exe</span>,{' '}
          <span className="font-mono">MatchMaker.exe</span>, <span className="font-mono">Hub.exe</span>, etc.) and{' '}
          <span className="font-mono">Mod_Configurator.ps1</span> target Windows x64 and cannot execute inside this
          Linux Node.js container. All Lua and CFG configuration files remain editable and exportable from this web
          interface.
        </p>
      </div>

      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-[#111622] p-5">
          <h2 className="mb-4 font-display text-xl font-semibold tracking-wide text-slate-100">
            Windows Server Binaries (cloud/)
          </h2>
          <div className="divide-y divide-slate-800/60 font-mono text-xs">
            {cluster.binaries.map((bin) => (
              <div key={bin.name} className="flex items-baseline justify-between gap-4 py-2">
                <span className="text-slate-100">{bin.name}</span>
                <span className="text-slate-400 tabular-nums">{(bin.sizeBytes / 1024).toFixed(0)} KB</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
          <h2 className="font-display text-xl font-semibold tracking-wide text-slate-100">
            Service Configurations (cloud/data/*.cfg)
          </h2>
          <div className="space-y-4 max-h-[540px] overflow-auto pr-1">
            {cluster.configs.map((cfg) => (
              <div key={cfg.name} className="border-b border-slate-800/60 pb-4 last:border-b-0 last:pb-0">
                <div className="mb-1.5 flex items-baseline justify-between font-mono text-xs">
                  <span className="text-amber-400">{cfg.name}</span>
                  <span className="text-slate-500 tabular-nums">{cfg.sizeBytes} bytes</span>
                </div>
                <pre className="overflow-x-auto rounded bg-[#070a0f] p-3 font-mono text-[11px] leading-relaxed text-slate-300">
                  {cfg.preview}
                </pre>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
