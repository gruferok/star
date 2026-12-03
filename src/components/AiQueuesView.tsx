import React, { useMemo, useState } from 'react';
import type { AiPresetInfo, PlatformSummary } from '../types';

interface AiQueuesViewProps {
  aiPresets: AiPresetInfo[];
  platformSummary: PlatformSummary | null;
}

export function AiQueuesView({ aiPresets, platformSummary }: AiQueuesViewProps) {
  const [filter, setFilter] = useState<'all' | 'mod' | 'lobby'>('all');

  const filteredPresets = useMemo(() => {
    if (filter === 'mod') return aiPresets.filter((p) => p.isModCustom);
    if (filter === 'lobby') return aiPresets.filter((p) => p.useInLobby);
    return aiPresets;
  }, [aiPresets, filter]);

  return (
    <div className="space-y-10">
      <div className="border-b border-slate-800/80 pb-6">
        <h1 className="font-display text-3xl font-bold tracking-wide text-slate-50 md:text-4xl">
          AI Combat Presets &amp; Matchmaker Queues
        </h1>
        <p className="mt-1.5 text-sm text-slate-400">
          Parsed directly from <span className="font-mono text-slate-300">data/gamedata/shared/ai_settings.lua</span> and{' '}
          <span className="font-mono text-slate-300">cloud/data/default_platform_config.lua</span>.
        </p>
      </div>

      <section>
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-display text-xl font-semibold tracking-wide text-slate-100">
              AI Bot Profiles ({filteredPresets.length})
            </h2>
            <p className="text-xs text-slate-400">
              Dispersion, reaction times, module usage rate, and combat speed multipliers
            </p>
          </div>
          <div className="flex items-center gap-1 rounded-md bg-[#111622] p-1 border border-slate-800 self-start">
            <button
              type="button"
              onClick={() => setFilter('all')}
              className={`rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                filter === 'all' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-100'
              }`}
            >
              All Presets ({aiPresets.length})
            </button>
            <button
              type="button"
              onClick={() => setFilter('mod')}
              className={`rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                filter === 'mod' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-100'
              }`}
            >
              Mod Custom
            </button>
            <button
              type="button"
              onClick={() => setFilter('lobby')}
              className={`rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                filter === 'lobby' ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-100'
              }`}
            >
              Lobby Enabled
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#111622]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="px-4 py-3 font-medium">Preset</th>
                <th className="px-4 py-3 font-medium">Attack Delay</th>
                <th className="px-4 py-3 font-medium">Module Use</th>
                <th className="px-4 py-3 font-medium">Avg Dispersion</th>
                <th className="px-4 py-3 font-medium">Combat Speed</th>
                <th className="px-4 py-3 font-medium">Strafe Speed</th>
                <th className="px-4 py-3 font-medium">Ship Pool</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono tabular-nums">
              {filteredPresets.map((p) => (
                <tr key={p.name} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 text-slate-100">
                    <span className={p.isModCustom ? 'text-amber-400 font-semibold' : ''}>{p.name}</span>
                    {p.useInLobby ? <span className="ml-2 font-sans text-[11px] text-slate-500">· lobby</span> : null}
                  </td>
                  <td className="px-4 py-2.5 text-slate-300">{p.attackDelay ?? '—'}s</td>
                  <td className="px-4 py-2.5 text-slate-300">
                    {p.modulesCanUsePct !== null ? `${Math.round(p.modulesCanUsePct * 100)}%` : '—'}
                  </td>
                  <td className="px-4 py-2.5 text-slate-300">{p.dispersionAvg ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-300">{p.speedCombat ?? '—'}x</td>
                  <td className="px-4 py-2.5 text-slate-300">{p.evasionStrafeSpeed ?? '—'}x</td>
                  <td className="px-4 py-2.5 text-slate-400">{p.shipsTable ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {platformSummary ? (
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-[#111622] p-5">
            <h2 className="mb-4 font-display text-xl font-semibold tracking-wide text-slate-100">
              Shard Cvars
            </h2>
            <dl className="space-y-2.5 text-xs">
              {Object.entries(platformSummary.cvars).map(([key, val]) => (
                <div key={key} className="flex items-baseline justify-between gap-4 border-b border-slate-800/50 pb-2">
                  <dt className="font-mono text-slate-400 truncate">{key}</dt>
                  <dd className="font-mono text-slate-100 tabular-nums shrink-0">{String(val)}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 lg:col-span-2">
            <h2 className="mb-4 font-display text-xl font-semibold tracking-wide text-slate-100">
              Matchmaker Queue Bindings ({platformSummary.queues.length})
            </h2>
            <div className="divide-y divide-slate-800/60">
              {platformSummary.queues.map((q) => (
                <div key={`${q.key}-${q.line}`} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-baseline justify-between gap-4">
                    <span className="text-sm font-medium text-slate-100">{q.label}</span>
                    <span className="font-mono text-xs text-amber-400 tabular-nums">
                      botsCount = {q.botsCount} · line {q.line}
                    </span>
                  </div>
                  <div className="mt-1 truncate font-mono text-[11px] text-slate-500">{q.snippet}</div>
                </div>
              ))}
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}
