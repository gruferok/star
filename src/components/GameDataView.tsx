import React, { useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import type { GameDataResponse } from '../types';

interface GameDataViewProps {
  data: GameDataResponse | null;
}

export function GameDataView({ data }: GameDataViewProps) {
  const [subTab, setSubTab] = useState<'ships' | 'maps' | 'missions'>('ships');
  const [query, setQuery] = useState('');

  const q = query.trim().toLowerCase();

  const ships = useMemo(() => {
    if (!data) return [];
    const list = q
      ? data.ships.filter(
          (s) =>
            s.name.toLowerCase().includes(q) ||
            (s.inherit && s.inherit.toLowerCase().includes(q)) ||
            (s.signature && s.signature.toLowerCase().includes(q))
        )
      : data.ships;
    return list.slice(0, 120);
  }, [data, q]);

  const maps = useMemo(() => {
    if (!data) return [];
    return q
      ? data.maps.filter((m) => m.path.toLowerCase().includes(q) || m.area.toLowerCase().includes(q))
      : data.maps;
  }, [data, q]);

  const missions = useMemo(() => {
    if (!data) return [];
    return q
      ? data.missions.filter((m) => m.id.toLowerCase().includes(q) || m.file.toLowerCase().includes(q))
      : data.missions;
  }, [data, q]);

  if (!data) {
    return <div className="py-12 text-sm text-slate-400">Loading Star Conflict definitions...</div>;
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 border-b border-slate-800/80 pb-6 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="font-display text-3xl font-bold tracking-wide text-slate-50 md:text-4xl">
            Ships, Active Maps &amp; PvE Missions
          </h1>
          <p className="mt-1.5 text-sm text-slate-400">
            {data.ships.length} ship definitions · {data.maps.length} active maps · {data.missions.length} PvE &amp;
            raid scenarios
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter definitions..."
              className="w-60 rounded-md border border-slate-700/80 bg-[#111622] py-2 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-amber-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1 rounded-md border border-slate-800 bg-[#111622] p-1">
            {(['ships', 'maps', 'missions'] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setSubTab(tab)}
                className={`rounded px-3 py-1.5 text-xs font-medium capitalize transition-colors ${
                  subTab === tab ? 'bg-amber-500 text-slate-950' : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                {tab}
              </button>
            ))}
          </div>
        </div>
      </div>

      {subTab === 'ships' ? (
        <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#111622]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="px-4 py-3 font-medium">Def Name</th>
                <th className="px-4 py-3 font-medium">Inherits</th>
                <th className="px-4 py-3 font-medium">Tier</th>
                <th className="px-4 py-3 font-medium">Signature</th>
                <th className="px-4 py-3 font-medium">Weapon Slots</th>
                <th className="px-4 py-3 font-medium">Pitch Speed</th>
                <th className="px-4 py-3 font-medium">Line</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono tabular-nums">
              {ships.map((s) => (
                <tr key={`${s.name}-${s.line}`} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 text-slate-100">{s.name}</td>
                  <td className="px-4 py-2.5 text-slate-400">{s.inherit ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-300">{s.tier ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-300">{s.signature ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-300">{s.weaponSlots ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-300">{s.rotMaxSpeed ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-500">{s.line}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {subTab === 'maps' ? (
        <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#111622]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="px-4 py-3 font-medium">Map Identifier</th>
                <th className="px-4 py-3 font-medium">Sector / Area</th>
                <th className="px-4 py-3 font-medium">Full Path</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {maps.map((m) => (
                <tr key={m.path} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 text-slate-100">{m.name}</td>
                  <td className="px-4 py-2.5 text-amber-400/90">{m.area}</td>
                  <td className="px-4 py-2.5 text-slate-400">{m.path}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {subTab === 'missions' ? (
        <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#111622]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="px-4 py-3 font-medium">Mission ID</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Min Players</th>
                <th className="px-4 py-3 font-medium">Rank Range</th>
                <th className="px-4 py-3 font-medium">Script File</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono tabular-nums">
              {missions.map((m) => (
                <tr key={`${m.file}-${m.id}`} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 text-slate-100">{m.id}</td>
                  <td className="px-4 py-2.5 font-sans text-slate-300">
                    {m.isRaid ? 'Raid' : m.isBoss ? 'Boss' : 'PvE Mission'}
                  </td>
                  <td className="px-4 py-2.5 text-slate-300">{m.minPlayers ?? '—'}</td>
                  <td className="px-4 py-2.5 text-slate-300">
                    {m.rank !== null || m.rankMax !== null ? `${m.rank ?? 1}–${m.rankMax ?? 17}` : '—'}
                  </td>
                  <td className="px-4 py-2.5 text-slate-500">{m.file}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
