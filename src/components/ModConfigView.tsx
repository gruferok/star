import React from 'react';
import { Download, RotateCcw, Save } from 'lucide-react';
import type { AiPresetInfo, ModConfig } from '../types';

interface ModConfigViewProps {
  config: ModConfig;
  rawModLua: string;
  aiPresets: AiPresetInfo[];
  dirty: boolean;
  saving: boolean;
  saveMessage: string | null;
  onChange: (next: ModConfig) => void;
  onSave: () => void;
  onResetFromDisk: () => void;
}

const PRESETS: { id: string; name: string; summary: string; apply: (c: ModConfig) => ModConfig }[] = [
  {
    id: 'P1',
    name: 'P1. Duel (1v1)',
    summary: '1 ally / 1 enemy PvP, solo-friendly PvE & Boss',
    apply: (c) => ({
      ...c,
      pvpAllyBots: 1,
      pvpEnemyBots: 1,
      coopAllyBots: 0,
      coopEnemyBots: 1,
      practiceAllyBots: 1,
      practiceEnemyBots: 1,
      brawlAllyBots: 1,
      brawlEnemyBots: 2,
      pveTeamBots: 1,
      bossTeamBots: 1,
    }),
  },
  {
    id: 'P2',
    name: 'P2. Small Skirmish (3v4)',
    summary: 'Fast mid-size matches across PvP, Coop, and Brawl',
    apply: (c) => ({
      ...c,
      pvpAllyBots: 3,
      pvpEnemyBots: 4,
      coopAllyBots: 2,
      coopEnemyBots: 5,
      practiceAllyBots: 3,
      practiceEnemyBots: 4,
      brawlAllyBots: 3,
      brawlEnemyBots: 4,
      pveTeamBots: 3,
      bossTeamBots: 3,
    }),
  },
  {
    id: 'P3',
    name: 'P3. Solo Boss Raid',
    summary: '0 team bots, scaled-down boss HP (0.7x) & 15 lives',
    apply: (c) => ({
      ...c,
      pveTeamBots: 0,
      bossTeamBots: 0,
      bossHpCoef: 0.7,
      bossDmgCoef: 0.8,
      bossWaveScale: 0.5,
      bossLives: 15,
      pveRandomBoss: true,
    }),
  },
  {
    id: 'P4',
    name: 'P4. Standard (5v6)',
    summary: 'Default GODMODE mod baseline across all modes',
    apply: (c) => ({
      ...c,
      pvpAllyBots: 5,
      pvpEnemyBots: 6,
      coopAllyBots: 0,
      coopEnemyBots: 7,
      practiceAllyBots: 0,
      practiceEnemyBots: 7,
      brawlAllyBots: 5,
      brawlEnemyBots: 6,
      pveTeamBots: 3,
      bossTeamBots: 7,
      pvpModePreset: 'ALL',
      pvpDamageCoef: 1.0,
      pvpDuration: 720,
      botAiRankOffs: 0,
      pveWaveScale: 1.0,
      pveRandomBoss: false,
      bossHpCoef: 1.0,
      bossDmgCoef: 1.0,
      bossWaveScale: 1.0,
      bossLives: 5,
    }),
  },
];

function NumberInput({
  label,
  value,
  min,
  max,
  step = 1,
  unit,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  unit?: string;
  onChange: (val: number) => void;
}) {
  return (
    <label className="block">
      <div className="mb-1.5 flex items-baseline justify-between text-xs text-slate-400">
        <span>{label}</span>
        {unit ? <span className="font-mono text-[11px] text-slate-500">{unit}</span> : null}
      </div>
      <input
        type="number"
        value={value}
        min={min}
        max={max}
        step={step}
        onChange={(e) => {
          const parsed = Number(e.target.value);
          if (!Number.isNaN(parsed)) onChange(parsed);
        }}
        className="w-full rounded-md border border-slate-700/80 bg-[#0b0f18] px-3 py-2 font-mono text-sm text-slate-100 tabular-nums transition-colors focus:border-amber-500 focus:outline-none"
      />
    </label>
  );
}

function AiSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (val: string) => void;
}) {
  const list = options.includes(value) ? options : [value, ...options];
  return (
    <label className="block">
      <div className="mb-1.5 text-xs text-slate-400">{label}</div>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-md border border-slate-700/80 bg-[#0b0f18] px-3 py-2 font-mono text-xs text-slate-100 transition-colors focus:border-amber-500 focus:outline-none"
      >
        {list.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ModConfigView({
  config,
  rawModLua,
  aiPresets,
  dirty,
  saving,
  saveMessage,
  onChange,
  onSave,
  onResetFromDisk,
}: ModConfigViewProps) {
  const aiNames = aiPresets.map((p) => p.name);

  const update = <K extends keyof ModConfig>(key: K, val: ModConfig[K]) => {
    const next = { ...config, [key]: val };
    next.pvpBots = next.pvpAllyBots + next.pvpEnemyBots;
    next.coopBots = next.coopAllyBots + next.coopEnemyBots;
    next.practiceBots = next.practiceAllyBots + next.practiceEnemyBots;
    next.brawlBots = next.brawlAllyBots + next.brawlEnemyBots;
    next.pveBots = next.pveTeamBots;
    onChange(next);
  };

  return (
    <div className="space-y-10">
      <div className="flex flex-col gap-4 border-b border-slate-800/80 pb-6 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="font-display text-3xl font-bold tracking-wide text-slate-50 md:text-4xl">
            Server &amp; Matchmaker Mod Configurator
          </h1>
          <p className="mt-1.5 text-sm text-slate-400">
            Replicates <span className="font-mono text-slate-300">Mod_Configurator.ps1</span> — edits{' '}
            <span className="font-mono text-slate-300">data/gamedata/mod_server_cfg.lua</span> and syncs queue bot
            counts in <span className="font-mono text-slate-300">cloud/data/default_platform_config.lua</span>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <a
            href="/api/export/mod_server_cfg.lua"
            className="inline-flex items-center gap-2 rounded-md border border-slate-700/80 bg-[#111622] px-3.5 py-2 text-xs font-medium text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800/80 whitespace-nowrap"
          >
            <Download className="h-3.5 w-3.5" />
            Export mod_server_cfg.lua
          </a>
          <a
            href="/api/export/default_platform_config.lua"
            className="inline-flex items-center gap-2 rounded-md border border-slate-700/80 bg-[#111622] px-3.5 py-2 text-xs font-medium text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800/80 whitespace-nowrap"
          >
            <Download className="h-3.5 w-3.5" />
            Export platform config
          </a>
          <a
            href="/api/export/GODMODE_MOD_v7.2.patch"
            className="inline-flex items-center gap-2 rounded-md border border-slate-700/80 bg-[#111622] px-3.5 py-2 text-xs font-medium text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800/80 whitespace-nowrap"
          >
            <Download className="h-3.5 w-3.5" />
            Export v7.2 patch
          </a>
          <button
            type="button"
            onClick={onResetFromDisk}
            disabled={!dirty || saving}
            className="inline-flex items-center gap-2 rounded-md border border-slate-700/80 bg-[#111622] px-3.5 py-2 text-xs font-medium text-slate-300 transition-colors hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Revert
          </button>
          <button
            type="button"
            onClick={onSave}
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-md bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-amber-400 disabled:opacity-50 whitespace-nowrap"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? 'Saving...' : dirty ? 'Save Changes' : 'Save Config'}
          </button>
        </div>
      </div>

      {saveMessage ? (
        <div className="rounded-md border border-emerald-500/30 bg-emerald-950/30 px-4 py-3 text-sm text-emerald-200">
          {saveMessage}
        </div>
      ) : null}

      <section>
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="font-display text-xl font-semibold tracking-wide text-slate-100">
            01. Quick Presets
          </h2>
          <span className="text-xs text-slate-500">One-click profiles from Mod_Configurator.ps1</span>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              onClick={() => onChange(preset.apply(config))}
              className="group rounded-lg border border-slate-800 bg-[#111622] p-4 text-left transition-colors hover:border-amber-500/60 hover:bg-[#151c2c] focus-visible:outline-2 focus-visible:outline-amber-500"
            >
              <div className="font-display text-lg font-semibold text-slate-100 group-hover:text-amber-400">
                {preset.name}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">{preset.summary}</p>
            </button>
          ))}
        </div>
      </section>

      <section>
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="font-display text-xl font-semibold tracking-wide text-slate-100">
            02. Bot Roster &amp; AI Presets by Mode
          </h2>
          <span className="font-mono text-xs text-slate-400 tabular-nums">
            PvP {config.pvpBots} · Coop {config.coopBots} · Practice {config.practiceBots} · Brawl {config.brawlBots} · PvE{' '}
            {config.pveBots}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
            <div className="flex items-baseline justify-between border-b border-slate-800/80 pb-3">
              <h3 className="text-sm font-semibold text-slate-100">PvP Arcade</h3>
              <span className="font-mono text-xs text-amber-400 tabular-nums">Total: {config.pvpBots} bots</span>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <NumberInput
                label="Ally Bots"
                value={config.pvpAllyBots}
                min={0}
                max={15}
                onChange={(v) => update('pvpAllyBots', v)}
              />
              <NumberInput
                label="Enemy Bots"
                value={config.pvpEnemyBots}
                min={0}
                max={16}
                onChange={(v) => update('pvpEnemyBots', v)}
              />
              <AiSelect
                label="Ally AI Preset"
                value={config.pvpAllyAi}
                options={aiNames}
                onChange={(v) => update('pvpAllyAi', v)}
              />
              <AiSelect
                label="Enemy AI Preset"
                value={config.pvpEnemyAi}
                options={aiNames}
                onChange={(v) => update('pvpEnemyAi', v)}
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
            <div className="flex items-baseline justify-between border-b border-slate-800/80 pb-3">
              <h3 className="text-sm font-semibold text-slate-100">Co-op vs AI</h3>
              <span className="font-mono text-xs text-amber-400 tabular-nums">Total: {config.coopBots} bots</span>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <NumberInput
                label="Ally Bots"
                value={config.coopAllyBots}
                min={0}
                max={15}
                onChange={(v) => update('coopAllyBots', v)}
              />
              <NumberInput
                label="Enemy Bots"
                value={config.coopEnemyBots}
                min={0}
                max={16}
                onChange={(v) => update('coopEnemyBots', v)}
              />
              <AiSelect
                label="Ally AI Preset"
                value={config.coopAllyAi}
                options={aiNames}
                onChange={(v) => update('coopAllyAi', v)}
              />
              <AiSelect
                label="Enemy AI Preset"
                value={config.coopEnemyAi}
                options={aiNames}
                onChange={(v) => update('coopEnemyAi', v)}
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
            <div className="flex items-baseline justify-between border-b border-slate-800/80 pb-3">
              <h3 className="text-sm font-semibold text-slate-100">Practice / Training</h3>
              <span className="font-mono text-xs text-amber-400 tabular-nums">Total: {config.practiceBots} bots</span>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <NumberInput
                label="Ally Bots"
                value={config.practiceAllyBots}
                min={0}
                max={15}
                onChange={(v) => update('practiceAllyBots', v)}
              />
              <NumberInput
                label="Enemy Bots"
                value={config.practiceEnemyBots}
                min={0}
                max={16}
                onChange={(v) => update('practiceEnemyBots', v)}
              />
              <AiSelect
                label="Ally AI Preset"
                value={config.practiceAllyAi}
                options={aiNames}
                onChange={(v) => update('practiceAllyAi', v)}
              />
              <AiSelect
                label="Enemy AI Preset"
                value={config.practiceEnemyAi}
                options={aiNames}
                onChange={(v) => update('practiceEnemyAi', v)}
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
            <div className="flex items-baseline justify-between border-b border-slate-800/80 pb-3">
              <h3 className="text-sm font-semibold text-slate-100">Brawl &amp; Special Modes</h3>
              <span className="font-mono text-xs text-amber-400 tabular-nums">Total: {config.brawlBots} bots</span>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <NumberInput
                label="Ally Bots"
                value={config.brawlAllyBots}
                min={0}
                max={15}
                onChange={(v) => update('brawlAllyBots', v)}
              />
              <NumberInput
                label="Enemy Bots"
                value={config.brawlEnemyBots}
                min={0}
                max={16}
                onChange={(v) => update('brawlEnemyBots', v)}
              />
              <AiSelect
                label="Ally AI Preset"
                value={config.brawlAllyAi}
                options={aiNames}
                onChange={(v) => update('brawlAllyAi', v)}
              />
              <AiSelect
                label="Enemy AI Preset"
                value={config.brawlEnemyAi}
                options={aiNames}
                onChange={(v) => update('brawlEnemyAi', v)}
              />
            </div>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
          <h3 className="border-b border-slate-800/80 pb-3 text-sm font-semibold text-slate-100">
            03. PvP Combat Rules
          </h3>
          <div>
            <div className="mb-1.5 text-xs text-slate-400">PvP Mode Preset</div>
            <div className="grid grid-cols-4 gap-1 rounded-md bg-[#0b0f18] p-1">
              {(['ALL', 'TDM', 'CONTROL', 'BEACONS'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => update('pvpModePreset', mode)}
                  className={`rounded py-1.5 font-mono text-xs font-medium transition-colors ${
                    config.pvpModePreset === mode
                      ? 'bg-amber-500 text-slate-950'
                      : 'text-slate-400 hover:text-slate-100'
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <NumberInput
              label="Duration"
              value={config.pvpDuration}
              min={60}
              max={7200}
              step={30}
              unit="sec"
              onChange={(v) => update('pvpDuration', v)}
            />
            <NumberInput
              label="Damage Coef"
              value={config.pvpDamageCoef}
              min={0.1}
              max={10}
              step={0.1}
              unit="x"
              onChange={(v) => update('pvpDamageCoef', v)}
            />
            <NumberInput
              label="Respawn Delay"
              value={config.pvpRespawnSec}
              min={0}
              max={60}
              unit="sec"
              onChange={(v) => update('pvpRespawnSec', v)}
            />
            <NumberInput
              label="Bot Rank Offset"
              value={config.botAiRankOffs}
              min={-10}
              max={10}
              onChange={(v) => update('botAiRankOffs', v)}
            />
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
          <h3 className="border-b border-slate-800/80 pb-3 text-sm font-semibold text-slate-100">
            04. PvE Missions
          </h3>
          <div className="grid grid-cols-2 gap-4">
            <NumberInput
              label="Team Bots"
              value={config.pveTeamBots}
              min={0}
              max={11}
              onChange={(v) => update('pveTeamBots', v)}
            />
            <NumberInput
              label="Wave Scale"
              value={config.pveWaveScale}
              min={0.1}
              max={10}
              step={0.1}
              unit="x"
              onChange={(v) => update('pveWaveScale', v)}
            />
            <NumberInput
              label="Lives"
              value={config.pveLives}
              min={1}
              max={99}
              onChange={(v) => update('pveLives', v)}
            />
            <NumberInput
              label="Bot Difficulty"
              value={config.pveDifficulty}
              min={0}
              max={5}
              onChange={(v) => update('pveDifficulty', v)}
            />
            <AiSelect
              label="Team AI"
              value={config.pveTeamAi}
              options={aiNames}
              onChange={(v) => update('pveTeamAi', v)}
            />
            <AiSelect
              label="Enemy AI"
              value={config.pveEnemyAi}
              options={aiNames}
              onChange={(v) => update('pveEnemyAi', v)}
            />
          </div>
          <label className="flex items-center justify-between rounded-md border border-slate-800 bg-[#0b0f18] px-3 py-2.5 text-xs text-slate-300 cursor-pointer">
            <span>Random Boss in PvE Phases</span>
            <input
              type="checkbox"
              checked={config.pveRandomBoss}
              onChange={(e) => update('pveRandomBoss', e.target.checked)}
              className="h-4 w-4 accent-amber-500"
            />
          </label>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#111622] p-5 space-y-4">
          <h3 className="border-b border-slate-800/80 pb-3 text-sm font-semibold text-slate-100">
            05. Bosses &amp; PvE Raids
          </h3>
          <div className="grid grid-cols-2 gap-4">
            <NumberInput
              label="Team Bots"
              value={config.bossTeamBots}
              min={0}
              max={11}
              onChange={(v) => update('bossTeamBots', v)}
            />
            <NumberInput
              label="Boss Lives"
              value={config.bossLives}
              min={1}
              max={99}
              onChange={(v) => update('bossLives', v)}
            />
            <NumberInput
              label="Boss HP Coef"
              value={config.bossHpCoef}
              min={0.1}
              max={20}
              step={0.1}
              unit="x"
              onChange={(v) => update('bossHpCoef', v)}
            />
            <NumberInput
              label="Boss Dmg Coef"
              value={config.bossDmgCoef}
              min={0.1}
              max={20}
              step={0.1}
              unit="x"
              onChange={(v) => update('bossDmgCoef', v)}
            />
            <NumberInput
              label="Guard Wave Scale"
              value={config.bossWaveScale}
              min={0.1}
              max={10}
              step={0.1}
              unit="x"
              onChange={(v) => update('bossWaveScale', v)}
            />
            <NumberInput
              label="Boss Difficulty"
              value={config.bossDiff}
              min={0}
              max={5}
              onChange={(v) => update('bossDiff', v)}
            />
            <AiSelect
              label="Team AI"
              value={config.bossTeamAi}
              options={aiNames}
              onChange={(v) => update('bossTeamAi', v)}
            />
            <AiSelect
              label="Enemy AI"
              value={config.bossEnemyAi}
              options={aiNames}
              onChange={(v) => update('bossEnemyAi', v)}
            />
          </div>
          <label className="flex items-center justify-between rounded-md border border-slate-800 bg-[#0b0f18] px-3 py-2.5 text-xs text-slate-300 cursor-pointer">
            <span>Unlock Raids 24/7 (All Ranks 1–17)</span>
            <input
              type="checkbox"
              checked={config.bossUnlock247}
              onChange={(e) => update('bossUnlock247', e.target.checked)}
              className="h-4 w-4 accent-amber-500"
            />
          </label>
        </div>
      </section>

      <section>
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="font-display text-xl font-semibold tracking-wide text-slate-100">
            06. Live Lua Output Preview
          </h2>
          <span className="font-mono text-xs text-slate-500">data/gamedata/mod_server_cfg.lua</span>
        </div>
        <pre className="max-h-80 overflow-auto rounded-lg border border-slate-800 bg-[#070a0f] p-4 font-mono text-xs leading-relaxed text-slate-300">
          {rawModLua}
        </pre>
      </section>
    </div>
  );
}
