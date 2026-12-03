export interface ModConfig {
  pvpBots: number;
  coopBots: number;
  practiceBots: number;
  pveBots: number;
  brawlBots: number;

  pvpAllyBots: number;
  pvpEnemyBots: number;
  pvpAllyAi: string;
  pvpEnemyAi: string;

  coopAllyBots: number;
  coopEnemyBots: number;
  coopAllyAi: string;
  coopEnemyAi: string;

  practiceAllyBots: number;
  practiceEnemyBots: number;
  practiceAllyAi: string;
  practiceEnemyAi: string;

  brawlAllyBots: number;
  brawlEnemyBots: number;
  brawlAllyAi: string;
  brawlEnemyAi: string;

  pveTeamBots: number;
  pveTeamAi: string;
  pveEnemyAi: string;

  bossTeamBots: number;
  bossTeamAi: string;
  bossEnemyAi: string;

  pvpModePreset: 'ALL' | 'TDM' | 'CONTROL' | 'BEACONS';
  pvpDuration: number;
  pvpDamageCoef: number;
  pvpRespawnSec: number;
  botAiRankOffs: number;

  pveWaveScale: number;
  pveLives: number;
  pveDifficulty: number;
  pveRandomBoss: boolean;

  bossUnlock247: boolean;
  bossHpCoef: number;
  bossDmgCoef: number;
  bossWaveScale: number;
  bossLives: number;
  bossDiff: number;
}

export interface QueueBinding {
  label: string;
  key: string;
  botsCount: number;
  line: number;
  snippet: string;
}

export interface PlatformSummary {
  mmBotsCount: number | null;
  cvars: Record<string, string | number>;
  queues: QueueBinding[];
}

export interface ConfigResponse {
  config: ModConfig;
  rawModLua: string;
  platformSummary: PlatformSummary;
}

export interface AiPresetInfo {
  name: string;
  useInLobby: boolean;
  isModCustom: boolean;
  attackDelay: number | null;
  moduleUseDelay: number | null;
  modulesCanUsePct: number | null;
  shieldReactionTime: number | null;
  useRockets: boolean | null;
  rocketTimeout: number | null;
  useEvasion: boolean | null;
  speedCombat: number | null;
  evasionStrafeSpeed: number | null;
  shipsTable: string | null;
  dispersionAvg: number | null;
}

export interface ShipDefInfo {
  name: string;
  inherit: string | null;
  tier: number | null;
  signature: string | null;
  weaponSlots: number | null;
  rotMaxSpeed: number | null;
  line: number;
}

export interface ActiveMapInfo {
  path: string;
  area: string;
  name: string;
}

export interface PveMissionInfo {
  id: string;
  file: string;
  isRaid: boolean;
  isBoss: boolean;
  minPlayers: number | null;
  rank: number | null;
  rankMax: number | null;
}

export interface GameDataResponse {
  ships: ShipDefInfo[];
  maps: ActiveMapInfo[];
  missions: PveMissionInfo[];
}

export interface ClusterBinary {
  name: string;
  sizeBytes: number;
  runtime: 'Windows x64 (unsupported in Linux container)';
}

export interface ClusterConfigFile {
  name: string;
  type: 'cfg' | 'xml' | 'lua';
  sizeBytes: number;
  preview: string;
}

export interface ClusterResponse {
  binaries: ClusterBinary[];
  configs: ClusterConfigFile[];
  totalXmlCount: number;
  totalCfgCount: number;
}
