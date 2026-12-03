import React, { useCallback, useEffect, useState } from 'react';
import { ModConfigView } from './components/ModConfigView';
import { AiQueuesView } from './components/AiQueuesView';
import { GameDataView } from './components/GameDataView';
import { ClusterView } from './components/ClusterView';
import type {
  AiPresetInfo,
  ClusterResponse,
  ConfigResponse,
  GameDataResponse,
  ModConfig,
  PlatformSummary,
} from './types';

type ActiveTab = 'config' | 'ai' | 'gamedata' | 'cluster';

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('config');
  const [config, setConfig] = useState<ModConfig | null>(null);
  const [savedConfig, setSavedConfig] = useState<ModConfig | null>(null);
  const [rawModLua, setRawModLua] = useState('');
  const [platformSummary, setPlatformSummary] = useState<PlatformSummary | null>(null);
  const [aiPresets, setAiPresets] = useState<AiPresetInfo[]>([]);
  const [gameData, setGameData] = useState<GameDataResponse | null>(null);
  const [cluster, setCluster] = useState<ClusterResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cfgRes, aiRes] = await Promise.all([
        fetch('/api/config').then((r) => r.json() as Promise<ConfigResponse>),
        fetch('/api/ai-presets').then((r) => r.json() as Promise<{ presets: AiPresetInfo[] }>),
      ]);
      setConfig(cfgRes.config);
      setSavedConfig(cfgRes.config);
      setRawModLua(cfgRes.rawModLua);
      setPlatformSummary(cfgRes.platformSummary);
      setAiPresets(aiRes.presets);
    } catch (err) {
      setError(`Failed to load configuration: ${String(err)}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  useEffect(() => {
    if (activeTab === 'gamedata' && !gameData) {
      fetch('/api/game-data')
        .then((r) => r.json() as Promise<GameDataResponse>)
        .then(setGameData)
        .catch(() => {});
    }
    if (activeTab === 'cluster' && !cluster) {
      fetch('/api/cluster')
        .then((r) => r.json() as Promise<ClusterResponse>)
        .then(setCluster)
        .catch(() => {});
    }
  }, [activeTab, gameData, cluster]);

  const dirty = Boolean(config && savedConfig && JSON.stringify(config) !== JSON.stringify(savedConfig));

  const handleSave = async () => {
    if (!config) return;
    setSaving(true);
    setSaveMessage(null);
    setError(null);
    try {
      const res = await fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      });
      const data = (await res.json()) as ConfigResponse & { error?: string; updatedFiles?: string[] };
      if (!res.ok) {
        throw new Error(data.error || 'Failed to save');
      }
      setConfig(data.config);
      setSavedConfig(data.config);
      setRawModLua(data.rawModLua);
      setPlatformSummary(data.platformSummary);
      setSaveMessage(
        `Saved ${data.updatedFiles?.join(' and ') ?? 'configuration files'} successfully.`
      );
    } catch (err) {
      setError(String(err));
    } finally {
      setSaving(false);
    }
  };

  const handleRevert = () => {
    if (savedConfig) {
      setConfig(savedConfig);
      setSaveMessage(null);
    }
  };

  return (
    <div className="min-h-screen bg-[#090c12] text-slate-100">
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-[#090c12]/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-8 px-6 py-4">
          <a
            href="#config"
            onClick={(e) => {
              e.preventDefault();
              setActiveTab('config');
            }}
            className="font-display text-xl font-bold tracking-wider text-slate-50 whitespace-nowrap shrink-0"
          >
            Star Conflict Configurator
          </a>

          <nav className="flex items-center gap-6 overflow-x-auto text-sm font-medium text-slate-400">
            {(
              [
                ['config', 'Mod Config'],
                ['ai', 'AI & Queues'],
                ['gamedata', 'Ships & Maps'],
                ['cluster', 'Cluster'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`whitespace-nowrap shrink-0 border-b-2 py-1 transition-colors ${
                  activeTab === id
                    ? 'border-amber-500 text-slate-50'
                    : 'border-transparent hover:text-slate-200'
                }`}
              >
                {label}
              </button>
            ))}
          </nav>

          <div className="hidden sm:flex items-center shrink-0">
            <button
              type="button"
              onClick={handleSave}
              disabled={!config || saving}
              className="rounded-md bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-amber-400 disabled:opacity-50 whitespace-nowrap shrink-0"
            >
              {saving ? 'Saving...' : dirty ? 'Save Changes' : 'Save Config'}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        {error ? (
          <div className="mb-6 rounded-md border border-rose-500/40 bg-rose-950/30 px-4 py-3 text-sm text-rose-200">
            {error}
          </div>
        ) : null}

        {loading || !config ? (
          <div className="py-16 text-sm text-slate-400">Loading Star Conflict mod configuration...</div>
        ) : (
          <>
            {activeTab === 'config' ? (
              <ModConfigView
                config={config}
                rawModLua={rawModLua}
                aiPresets={aiPresets}
                dirty={dirty}
                saving={saving}
                saveMessage={saveMessage}
                onChange={(next) => {
                  setSaveMessage(null);
                  setConfig(next);
                }}
                onSave={handleSave}
                onResetFromDisk={handleRevert}
              />
            ) : null}

            {activeTab === 'ai' ? (
              <AiQueuesView aiPresets={aiPresets} platformSummary={platformSummary} />
            ) : null}

            {activeTab === 'gamedata' ? <GameDataView data={gameData} /> : null}

            {activeTab === 'cluster' ? <ClusterView cluster={cluster} /> : null}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
