import express from 'express';
import fs from 'node:fs/promises';
import path from 'node:path';
import { createServer as createViteServer } from 'vite';
import type {
  ActiveMapInfo,
  AiPresetInfo,
  ClusterBinary,
  ClusterConfigFile,
  ModConfig,
  PlatformSummary,
  PveMissionInfo,
  QueueBinding,
  ShipDefInfo,
} from './src/types.js';

const ROOT_DIR = process.cwd();
const MOD_CFG_PATH = path.join(ROOT_DIR, 'data', 'gamedata', 'mod_server_cfg.lua');
const DPC_PATH = path.join(ROOT_DIR, 'cloud', 'data', 'default_platform_config.lua');
const AI_SETTINGS_PATH = path.join(ROOT_DIR, 'data', 'gamedata', 'shared', 'ai_settings.lua');
const SHIPS_DEF_PATH = path.join(ROOT_DIR, 'data', 'gamedata', 'def', 'objects', 'ships.lua');
const ACTIVE_MAPS_PATH = path.join(ROOT_DIR, 'data', 'levels', 'active_maps.list');
const PVE_MISSIONS_DIR = path.join(ROOT_DIR, 'data', 'gamedata', 'shared', 'pve_missions');
const CLOUD_DIR = path.join(ROOT_DIR, 'cloud');
const CLOUD_DATA_DIR = path.join(ROOT_DIR, 'cloud', 'data');

const DEFAULT_CONFIG: ModConfig = {
  pvpBots: 11,
  coopBots: 7,
  practiceBots: 7,
  pveBots: 3,
  brawlBots: 11,
  pvpAllyBots: 5,
  pvpEnemyBots: 6,
  pvpAllyAi: 'Mod_Smart_T3',
  pvpEnemyAi: 'Mod_Smart_T5',
  coopAllyBots: 0,
  coopEnemyBots: 7,
  coopAllyAi: 'Mod_Smart_T3',
  coopEnemyAi: 'Mod_Smart_T5',
  practiceAllyBots: 0,
  practiceEnemyBots: 7,
  practiceAllyAi: 'Mod_Smart_T3',
  practiceEnemyAi: 'Mod_Smart_T5',
  brawlAllyBots: 5,
  brawlEnemyBots: 6,
  brawlAllyAi: 'Mod_Smart_T3',
  brawlEnemyAi: 'Mod_Smart_T5',
  pveTeamBots: 3,
  pveTeamAi: 'Mod_Smart_T5',
  pveEnemyAi: 'Mod_Nightmare_TX',
  bossTeamBots: 7,
  bossTeamAi: 'Mod_Smart_T5',
  bossEnemyAi: 'Mod_Nightmare_TX',
  pvpModePreset: 'ALL',
  pvpDuration: 720,
  pvpDamageCoef: 1.0,
  pvpRespawnSec: 3,
  botAiRankOffs: 0,
  pveWaveScale: 1.0,
  pveLives: 3,
  pveDifficulty: 1,
  pveRandomBoss: false,
  bossUnlock247: true,
  bossHpCoef: 1.0,
  bossDmgCoef: 1.0,
  bossWaveScale: 1.0,
  bossLives: 5,
  bossDiff: 2,
};

function clampInt(val: unknown, min: number, max: number, fallback: number): number {
  const n = typeof val === 'number' ? val : Number(val);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(min, Math.min(max, Math.round(n)));
}

function clampFloat(val: unknown, min: number, max: number, fallback: number): number {
  const n = typeof val === 'number' ? val : Number(val);
  if (!Number.isFinite(n)) return fallback;
  const clamped = Math.max(min, Math.min(max, n));
  return Math.round(clamped * 100) / 100;
}

function sanitizeAiName(val: unknown, fallback: string): string {
  if (typeof val !== 'string') return fallback;
  const cleaned = val.trim().replace(/[^A-Za-z0-9_]/g, '');
  return cleaned || fallback;
}

function parseModConfig(luaText: string): ModConfig {
  const cfg: ModConfig = { ...DEFAULT_CONFIG };
  const blockMatch = luaText.match(/_G\.MOD_CFG\s*=\s*_G\.MOD_CFG\s*or\s*\{([\s\S]*?)\r?\n\}/);
  const target = blockMatch ? blockMatch[1] : luaText;

  for (const key of Object.keys(DEFAULT_CONFIG) as (keyof ModConfig)[]) {
    const re = new RegExp(`(?:^|[,\\s])${key}\\s*=\\s*([^,\\r\\n}]+)`, 'm');
    const m = target.match(re);
    if (!m) continue;
    const rawVal = m[1].replace(/--.*$/, '').trim();
    const defaultVal = DEFAULT_CONFIG[key];

    if (typeof defaultVal === 'boolean') {
      if (rawVal === 'true') (cfg[key] as boolean) = true;
      else if (rawVal === 'false') (cfg[key] as boolean) = false;
    } else if (typeof defaultVal === 'string') {
      const strM = rawVal.match(/^["']([^"']+)["']$/);
      if (strM) {
        if (key === 'pvpModePreset') {
          const upper = strM[1].toUpperCase();
          if (upper === 'ALL' || upper === 'TDM' || upper === 'CONTROL' || upper === 'BEACONS') {
            cfg.pvpModePreset = upper;
          }
        } else {
          (cfg[key] as string) = strM[1];
        }
      }
    } else if (typeof defaultVal === 'number') {
      const num = Number(rawVal);
      if (Number.isFinite(num)) {
        (cfg[key] as number) = num;
      }
    }
  }

  cfg.pvpBots = cfg.pvpAllyBots + cfg.pvpEnemyBots;
  cfg.coopBots = cfg.coopAllyBots + cfg.coopEnemyBots;
  cfg.practiceBots = cfg.practiceAllyBots + cfg.practiceEnemyBots;
  cfg.brawlBots = cfg.brawlAllyBots + cfg.brawlEnemyBots;
  cfg.pveBots = cfg.pveTeamBots;

  return cfg;
}

function normalizeConfig(input: Partial<ModConfig>): ModConfig {
  const pvpAllyBots = clampInt(input.pvpAllyBots, 0, 15, DEFAULT_CONFIG.pvpAllyBots);
  const pvpEnemyBots = clampInt(input.pvpEnemyBots, 0, 16, DEFAULT_CONFIG.pvpEnemyBots);
  const coopAllyBots = clampInt(input.coopAllyBots, 0, 15, DEFAULT_CONFIG.coopAllyBots);
  const coopEnemyBots = clampInt(input.coopEnemyBots, 0, 16, DEFAULT_CONFIG.coopEnemyBots);
  const practiceAllyBots = clampInt(input.practiceAllyBots, 0, 15, DEFAULT_CONFIG.practiceAllyBots);
  const practiceEnemyBots = clampInt(input.practiceEnemyBots, 0, 16, DEFAULT_CONFIG.practiceEnemyBots);
  const brawlAllyBots = clampInt(input.brawlAllyBots, 0, 15, DEFAULT_CONFIG.brawlAllyBots);
  const brawlEnemyBots = clampInt(input.brawlEnemyBots, 0, 16, DEFAULT_CONFIG.brawlEnemyBots);
  const pveTeamBots = clampInt(input.pveTeamBots, 0, 11, DEFAULT_CONFIG.pveTeamBots);
  const bossTeamBots = clampInt(input.bossTeamBots, 0, 11, DEFAULT_CONFIG.bossTeamBots);

  const modeRaw = typeof input.pvpModePreset === 'string' ? input.pvpModePreset.toUpperCase() : 'ALL';
  const pvpModePreset: ModConfig['pvpModePreset'] =
    modeRaw === 'TDM' || modeRaw === 'CONTROL' || modeRaw === 'BEACONS' ? modeRaw : 'ALL';

  return {
    pvpBots: pvpAllyBots + pvpEnemyBots,
    coopBots: coopAllyBots + coopEnemyBots,
    practiceBots: practiceAllyBots + practiceEnemyBots,
    pveBots: pveTeamBots,
    brawlBots: brawlAllyBots + brawlEnemyBots,

    pvpAllyBots,
    pvpEnemyBots,
    pvpAllyAi: sanitizeAiName(input.pvpAllyAi, DEFAULT_CONFIG.pvpAllyAi),
    pvpEnemyAi: sanitizeAiName(input.pvpEnemyAi, DEFAULT_CONFIG.pvpEnemyAi),

    coopAllyBots,
    coopEnemyBots,
    coopAllyAi: sanitizeAiName(input.coopAllyAi, DEFAULT_CONFIG.coopAllyAi),
    coopEnemyAi: sanitizeAiName(input.coopEnemyAi, DEFAULT_CONFIG.coopEnemyAi),

    practiceAllyBots,
    practiceEnemyBots,
    practiceAllyAi: sanitizeAiName(input.practiceAllyAi, DEFAULT_CONFIG.practiceAllyAi),
    practiceEnemyAi: sanitizeAiName(input.practiceEnemyAi, DEFAULT_CONFIG.practiceEnemyAi),

    brawlAllyBots,
    brawlEnemyBots,
    brawlAllyAi: sanitizeAiName(input.brawlAllyAi, DEFAULT_CONFIG.brawlAllyAi),
    brawlEnemyAi: sanitizeAiName(input.brawlEnemyAi, DEFAULT_CONFIG.brawlEnemyAi),

    pveTeamBots,
    pveTeamAi: sanitizeAiName(input.pveTeamAi, DEFAULT_CONFIG.pveTeamAi),
    pveEnemyAi: sanitizeAiName(input.pveEnemyAi, DEFAULT_CONFIG.pveEnemyAi),

    bossTeamBots,
    bossTeamAi: sanitizeAiName(input.bossTeamAi, DEFAULT_CONFIG.bossTeamAi),
    bossEnemyAi: sanitizeAiName(input.bossEnemyAi, DEFAULT_CONFIG.bossEnemyAi),

    pvpModePreset,
    pvpDuration: clampInt(input.pvpDuration, 60, 7200, DEFAULT_CONFIG.pvpDuration),
    pvpDamageCoef: clampFloat(input.pvpDamageCoef, 0.1, 10.0, DEFAULT_CONFIG.pvpDamageCoef),
    pvpRespawnSec: clampInt(input.pvpRespawnSec, 0, 60, DEFAULT_CONFIG.pvpRespawnSec),
    botAiRankOffs: clampInt(input.botAiRankOffs, -10, 10, DEFAULT_CONFIG.botAiRankOffs),

    pveWaveScale: clampFloat(input.pveWaveScale, 0.1, 10.0, DEFAULT_CONFIG.pveWaveScale),
    pveLives: clampInt(input.pveLives, 1, 99, DEFAULT_CONFIG.pveLives),
    pveDifficulty: clampInt(input.pveDifficulty, 0, 5, DEFAULT_CONFIG.pveDifficulty),
    pveRandomBoss: Boolean(input.pveRandomBoss),

    bossUnlock247: Boolean(input.bossUnlock247),
    bossHpCoef: clampFloat(input.bossHpCoef, 0.1, 20.0, DEFAULT_CONFIG.bossHpCoef),
    bossDmgCoef: clampFloat(input.bossDmgCoef, 0.1, 20.0, DEFAULT_CONFIG.bossDmgCoef),
    bossWaveScale: clampFloat(input.bossWaveScale, 0.1, 10.0, DEFAULT_CONFIG.bossWaveScale),
    bossLives: clampInt(input.bossLives, 1, 99, DEFAULT_CONFIG.bossLives),
    bossDiff: clampInt(input.bossDiff, 0, 5, DEFAULT_CONFIG.bossDiff),
  };
}

function formatModCfgBlock(c: ModConfig): string {
  const fmtNum = (n: number) => (Number.isInteger(n) ? String(n) : String(Number(n.toFixed(2))));
  return [
    '_G.MOD_CFG = _G.MOD_CFG or {',
    `    pvpBots       = ${c.pvpBots},`,
    `    coopBots      = ${c.coopBots},`,
    `    practiceBots  = ${c.practiceBots},`,
    `    pveBots       = ${c.pveBots},`,
    `    brawlBots     = ${c.brawlBots},`,
    `    pvpAllyBots      = ${c.pvpAllyBots},  pvpEnemyBots      = ${c.pvpEnemyBots},  pvpAllyAi      = "${c.pvpAllyAi}", pvpEnemyAi      = "${c.pvpEnemyAi}",`,
    `    coopAllyBots     = ${c.coopAllyBots},  coopEnemyBots     = ${c.coopEnemyBots},  coopAllyAi     = "${c.coopAllyAi}", coopEnemyAi     = "${c.coopEnemyAi}",`,
    `    practiceAllyBots = ${c.practiceAllyBots},  practiceEnemyBots = ${c.practiceEnemyBots},  practiceAllyAi = "${c.practiceAllyAi}", practiceEnemyAi = "${c.practiceEnemyAi}",`,
    `    brawlAllyBots    = ${c.brawlAllyBots},  brawlEnemyBots    = ${c.brawlEnemyBots},  brawlAllyAi    = "${c.brawlAllyAi}", brawlEnemyAi    = "${c.brawlEnemyAi}",`,
    `    pveTeamBots      = ${c.pveTeamBots},  pveTeamAi         = "${c.pveTeamAi}", pveEnemyAi      = "${c.pveEnemyAi}",`,
    `    bossTeamBots     = ${c.bossTeamBots},  bossTeamAi        = "${c.bossTeamAi}", bossEnemyAi     = "${c.bossEnemyAi}",`,
    `    pvpModePreset = "${c.pvpModePreset}",`,
    `    pvpDuration   = ${c.pvpDuration},`,
    `    pvpDamageCoef = ${fmtNum(c.pvpDamageCoef)},`,
    `    pvpRespawnSec = ${c.pvpRespawnSec},`,
    `    botAiRankOffs = ${c.botAiRankOffs},`,
    `    pveWaveScale  = ${fmtNum(c.pveWaveScale)},`,
    `    pveLives      = ${c.pveLives},`,
    `    pveDifficulty = ${c.pveDifficulty},`,
    `    pveRandomBoss = ${c.pveRandomBoss ? 'true' : 'false'},`,
    `    bossUnlock247 = ${c.bossUnlock247 ? 'true' : 'false'},`,
    `    bossHpCoef    = ${fmtNum(c.bossHpCoef)},`,
    `    bossDmgCoef   = ${fmtNum(c.bossDmgCoef)},`,
    `    bossWaveScale = ${fmtNum(c.bossWaveScale)},`,
    `    bossLives     = ${c.bossLives},`,
    `    bossDiff      = ${c.bossDiff},`,
    '}',
  ].join('\n');
}

function applyConfigToPlatformLua(dpc: string, c: ModConfig): string {
  let out = dpc;
  out = out.replace(/cvars\.mm_botsCount\s*=\s*\d+/g, `cvars.mm_botsCount = ${c.pvpBots}`);
  out = out.replace(
    /special\s*=\s*\{\s*gameMode\s*=\s*5\s*,\s*botsCount\s*=\s*\d+\s*\}/g,
    `special = { gameMode = 5, botsCount = ${c.practiceBots} }`
  );
  out = out.replace(
    /special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*pve\s*=\s*1\s*,\s*gameMode\s*=\s*7\s*\}/g,
    `special = { botsCount = ${c.pveBots}, pve = 1, gameMode = 7 }`
  );
  out = out.replace(
    /special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*pve_raid\s*=\s*1\s*,\s*gameMode\s*=\s*7\s*\}/g,
    `special = { botsCount = ${c.bossTeamBots}, pve_raid = 1, gameMode = 7 }`
  );
  out = out.replace(
    /special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*arcade\s*=\s*1\s*\}/g,
    `special = { botsCount = ${c.pvpBots}, arcade = 1 }`
  );
  out = out.replace(
    /special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*coop_vs_ai\s*=\s*1\s*\}/g,
    `special = { botsCount = ${c.coopBots}, coop_vs_ai = 1 }`
  );
  out = out.replace(
    /special\s*=\s*\{\s*botsCount\s*=\s*\d+\s*,\s*(brawl|hunger_games|zombie|close_distance|three_teams_dm)\s*=\s*1\s*\}/g,
    `special = { botsCount = ${c.brawlBots}, $1 = 1 }`
  );
  out = out.replace(
    /special\s*=\s*\{\s*one_against_all\s*=\s*1\s*,\s*botsCount\s*=\s*\d+\s*\}/g,
    `special = { one_against_all = 1, botsCount = ${c.brawlBots} }`
  );
  return out;
}

function parsePlatformSummary(dpc: string): PlatformSummary {
  const cvars: Record<string, string | number> = {};
  const interestingCvars = [
    'mm_botsCount',
    'gold_on_start',
    'premium_on_start',
    'credits_on_start',
    'store_vesselPriceMod',
    'store_modulePriceMod',
    'store_munitionPriceMod',
    'squad_maxNonWingSize',
    'squad_maxWingSize',
    'mm_enablePveRaids',
    'mm_notArcadeSquadRankDiff',
    'store_allowAllItemsForBying',
  ];

  for (const key of interestingCvars) {
    const m = dpc.match(new RegExp(`cvars\\.${key}\\s*=\\s*([^\\r\\n-]+)`));
    if (m) {
      const val = m[1].trim().replace(/^["']|["']$/g, '');
      const num = Number(val);
      cvars[key] = Number.isFinite(num) && val !== '' ? num : val;
    }
  }

  const mmBotsCount = typeof cvars.mm_botsCount === 'number' ? cvars.mm_botsCount : null;
  const queues: QueueBinding[] = [];
  const lines = dpc.split(/\r?\n/);

  lines.forEach((lineText, idx) => {
    const botsMatch = lineText.match(/botsCount\s*=\s*(\d+)/);
    if (!botsMatch) return;
    const botsCount = Number(botsMatch[1]);
    let label = 'Special Queue';
    let key = 'special';
    if (/gameMode\s*=\s*5/.test(lineText)) {
      label = 'Practice / Training';
      key = 'practice';
    } else if (/pve_raid\s*=\s*1/.test(lineText)) {
      label = 'PvE Raid / Boss';
      key = 'pve_raid';
    } else if (/pve\s*=\s*1/.test(lineText)) {
      label = 'PvE Mission';
      key = 'pve';
    } else if (/arcade\s*=\s*1/.test(lineText)) {
      label = 'PvP Arcade';
      key = 'arcade';
    } else if (/coop_vs_ai\s*=\s*1/.test(lineText)) {
      label = 'Co-op vs AI';
      key = 'coop_vs_ai';
    } else if (/one_against_all\s*=\s*1/.test(lineText)) {
      label = 'Brawl: One Against All';
      key = 'one_against_all';
    } else if (/hunger_games\s*=\s*1/.test(lineText)) {
      label = 'Brawl: Hunger Games';
      key = 'hunger_games';
    } else if (/zombie\s*=\s*1/.test(lineText)) {
      label = 'Brawl: Zombie Mode';
      key = 'zombie';
    } else if (/close_distance\s*=\s*1/.test(lineText)) {
      label = 'Brawl: Close Distance';
      key = 'close_distance';
    } else if (/three_teams_dm\s*=\s*1/.test(lineText)) {
      label = 'Brawl: 3-Team Deathmatch';
      key = 'three_teams_dm';
    } else if (/brawl\s*=\s*1/.test(lineText)) {
      label = 'Brawl Rotation';
      key = 'brawl';
    }

    queues.push({
      label,
      key,
      botsCount,
      line: idx + 1,
      snippet: lineText.trim().slice(0, 140),
    });
  });

  return { mmBotsCount, cvars, queues };
}

function parseAiPresets(luaText: string): AiPresetInfo[] {
  const presets: AiPresetInfo[] = [];
  const headerRegex = /^AiPreset\.([A-Za-z0-9_]+)\s*=\s*\{/gm;
  const matches: { name: string; startIdx: number }[] = [];

  let m: RegExpExecArray | null;
  while ((m = headerRegex.exec(luaText)) !== null) {
    matches.push({ name: m[1], startIdx: m.index });
  }

  for (let i = 0; i < matches.length; i++) {
    const start = matches[i].startIdx;
    const end = i + 1 < matches.length ? matches[i + 1].startIdx : luaText.length;
    const block = luaText.slice(start, end);

    const numField = (field: string): number | null => {
      const fm = block.match(new RegExp(`\\b${field}\\s*=\\s*(-?\\d+(?:\\.\\d+)?)`));
      return fm ? Number(fm[1]) : null;
    };
    const boolField = (field: string): boolean | null => {
      const fm = block.match(new RegExp(`\\b${field}\\s*=\\s*(true|false)`));
      return fm ? fm[1] === 'true' : null;
    };
    const strField = (field: string): string | null => {
      const fm = block.match(new RegExp(`\\b${field}\\s*=\\s*([A-Za-z0-9_ ]+)`));
      return fm ? fm[1].trim().split(/\s+or\s+/)[0].trim() : null;
    };

    const dispMatches = [...block.matchAll(/\[ai\.AIShipWeaponType\.[A-Za-z0-9_]+\]\s*=\s*(\d+(?:\.\d+)?)/g)];
    const dispValues = dispMatches.map((dm) => Number(dm[1])).filter((n) => Number.isFinite(n));
    const dispersionAvg =
      dispValues.length > 0
        ? Math.round((dispValues.reduce((a, b) => a + b, 0) / dispValues.length) * 100) / 100
        : null;

    presets.push({
      name: matches[i].name,
      useInLobby:
        boolField('use_in_lobby') === true ||
        luaText.includes(`"${matches[i].name}"`),
      isModCustom: matches[i].name.startsWith('Mod_'),
      attackDelay: numField('attack_delay'),
      moduleUseDelay: numField('module_use_delay'),
      modulesCanUsePct: numField('modules_can_use_percentage'),
      shieldReactionTime: numField('shield_defence_reaction_time'),
      useRockets: boolField('use_rockets'),
      rocketTimeout: numField('rocket_timeout'),
      useEvasion: boolField('use_evasion_on_damage'),
      speedCombat: numField('speed_combat'),
      evasionStrafeSpeed: numField('evasion_strafe_speed'),
      shipsTable: strField('ships'),
      dispersionAvg,
    });
  }

  return presets;
}

function parseShipDefs(luaText: string): ShipDefInfo[] {
  const lines = luaText.split(/\r?\n/);
  const headers: { name: string; line: number; offset: number }[] = [];
  let runningOffset = 0;

  for (let i = 0; i < lines.length; i++) {
    const m = lines[i].match(/^Def\.([A-Za-z0-9_]+)\s*=/);
    if (m) {
      headers.push({ name: m[1], line: i + 1, offset: runningOffset });
    }
    runningOffset += lines[i].length + 1;
  }

  const ships: ShipDefInfo[] = [];
  for (let i = 0; i < headers.length; i++) {
    const start = headers[i].offset;
    const end = i + 1 < headers.length ? headers[i + 1].offset : luaText.length;
    const block = luaText.slice(start, Math.min(end, start + 3500));

    const inheritM = block.match(/\binherit\s*=\s*"([^"]+)"/);
    const tierM = block.match(/\bship_tier\s*=\s*(\d+)/);
    const sigM = block.match(/\bsignature\s*=\s*ai\.Signature\.([A-Za-z0-9_]+)/);
    const slotsM = block.match(/\bweapon_slots\s*=\s*(\d+)/);
    const rotM = block.match(/\brot_xmaxspeed\s*=\s*(\d+(?:\.\d+)?)/);

    ships.push({
      name: headers[i].name,
      inherit: inheritM ? inheritM[1] : null,
      tier: tierM ? Number(tierM[1]) : null,
      signature: sigM ? sigM[1] : null,
      weaponSlots: slotsM ? Number(slotsM[1]) : null,
      rotMaxSpeed: rotM ? Number(rotM[1]) : null,
      line: headers[i].line,
    });
  }
  return ships;
}

function parseActiveMaps(text: string): ActiveMapInfo[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((rawPath) => {
      const norm = rawPath.replace(/\\/g, '/');
      const parts = norm.split('/');
      const area = parts.length > 1 ? parts.slice(0, -1).join('/') : 'core';
      const name = parts[parts.length - 1];
      return { path: norm, area, name };
    });
}

async function parsePveMissions(): Promise<PveMissionInfo[]> {
  const entries = await fs.readdir(PVE_MISSIONS_DIR);
  const luaFiles = entries.filter((f) => f.endsWith('.lua')).sort();
  const missions: PveMissionInfo[] = [];

  for (const file of luaFiles) {
    const buf = await fs.readFile(path.join(PVE_MISSIONS_DIR, file));
    const text = buf.toString('latin1');
    const regex = /PvE_Missions\.([A-Za-z0-9_]+)\s*=\s*\{/g;
    const matches: { id: string; idx: number }[] = [];
    let m: RegExpExecArray | null;
    while ((m = regex.exec(text)) !== null) {
      matches.push({ id: m[1], idx: m.index });
    }
    for (let i = 0; i < matches.length; i++) {
      const start = matches[i].idx;
      const end = i + 1 < matches.length ? matches[i + 1].idx : text.length;
      const block = text.slice(start, Math.min(end, start + 2500));
      const isRaid = /\bis_raid\s*=\s*true/.test(block) || matches[i].id.toLowerCase().includes('raid');
      const isBoss = /\bis_boss\s*=\s*true/.test(block);
      const minPlayersM = block.match(/\bmin_players\s*=\s*(\d+)/);
      const rankM = block.match(/\brank\s*=\s*(\d+)/);
      const rankMaxM = block.match(/\brank_max\s*=\s*(\d+)/);

      missions.push({
        id: matches[i].id,
        file,
        isRaid,
        isBoss,
        minPlayers: minPlayersM ? Number(minPlayersM[1]) : null,
        rank: rankM ? Number(rankM[1]) : null,
        rankMax: rankMaxM ? Number(rankMaxM[1]) : null,
      });
    }
  }
  return missions;
}

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  app.get('/api/config', async (_req, res) => {
    try {
      const [rawModLua, rawDpc] = await Promise.all([
        fs.readFile(MOD_CFG_PATH, 'utf-8'),
        fs.readFile(DPC_PATH, 'utf-8'),
      ]);
      const config = parseModConfig(rawModLua);
      const platformSummary = parsePlatformSummary(rawDpc);
      res.json({ config, rawModLua, platformSummary });
    } catch (err) {
      res.status(500).json({ error: 'Failed to read configuration files', detail: String(err) });
    }
  });

  app.post('/api/config', async (req, res) => {
    try {
      if (!req.body || typeof req.body !== 'object') {
        return res.status(400).json({ error: 'Invalid JSON body' });
      }
      const nextCfg = normalizeConfig(req.body as Partial<ModConfig>);
      const [rawModLua, rawDpc] = await Promise.all([
        fs.readFile(MOD_CFG_PATH, 'utf-8'),
        fs.readFile(DPC_PATH, 'utf-8'),
      ]);

      const cfgBlock = formatModCfgBlock(nextCfg);
      const modBlockRegex = /_G\.MOD_CFG\s*=\s*_G\.MOD_CFG\s*or\s*\{[\s\S]*?\r?\n\}/;
      const updatedModLua = modBlockRegex.test(rawModLua)
        ? rawModLua.replace(modBlockRegex, cfgBlock)
        : `${cfgBlock}\n\n${rawModLua}`;

      const updatedDpc = applyConfigToPlatformLua(rawDpc, nextCfg);

      await Promise.all([
        fs.writeFile(MOD_CFG_PATH, updatedModLua, 'utf-8'),
        fs.writeFile(DPC_PATH, updatedDpc, 'utf-8'),
      ]);

      const platformSummary = parsePlatformSummary(updatedDpc);
      res.json({
        config: nextCfg,
        rawModLua: updatedModLua,
        platformSummary,
        updatedFiles: [
          'data/gamedata/mod_server_cfg.lua',
          'cloud/data/default_platform_config.lua',
        ],
      });
    } catch (err) {
      res.status(500).json({ error: 'Failed to save configuration', detail: String(err) });
    }
  });

  const PATCH_PATH = path.join(ROOT_DIR, 'patches', 'GODMODE_MOD_v7.2.patch');
  const PATCH_PS1_PATH = path.join(ROOT_DIR, 'patches', 'Apply_Godmode_Patch.ps1');

  app.get('/api/export/:file', async (req, res) => {
    const file = req.params.file;
    const allowlist: Record<string, string> = {
      'mod_server_cfg.lua': MOD_CFG_PATH,
      'default_platform_config.lua': DPC_PATH,
      'GODMODE_MOD_v7.2.patch': PATCH_PATH,
      'Apply_Godmode_Patch.ps1': PATCH_PS1_PATH,
    };
    const targetPath = allowlist[file];
    if (!targetPath) {
      return res.status(404).json({ error: 'File not exportable' });
    }
    try {
      const content = await fs.readFile(targetPath, 'utf-8');
      res.setHeader('Content-Disposition', `attachment; filename="${file}"`);
      res.type('text/plain; charset=utf-8').send(content);
    } catch (err) {
      res.status(500).json({ error: 'Failed to export file', detail: String(err) });
    }
  });

  app.get('/api/ai-presets', async (_req, res) => {
    try {
      const raw = await fs.readFile(AI_SETTINGS_PATH, 'utf-8');
      const presets = parseAiPresets(raw);
      res.json({ presets });
    } catch (err) {
      res.status(500).json({ error: 'Failed to read AI presets', detail: String(err) });
    }
  });

  app.get('/api/game-data', async (_req, res) => {
    try {
      const [shipsRaw, mapsRaw, missions] = await Promise.all([
        fs.readFile(SHIPS_DEF_PATH, 'utf-8'),
        fs.readFile(ACTIVE_MAPS_PATH, 'utf-8'),
        parsePveMissions(),
      ]);
      const ships = parseShipDefs(shipsRaw);
      const maps = parseActiveMaps(mapsRaw);
      res.json({ ships, maps, missions });
    } catch (err) {
      res.status(500).json({ error: 'Failed to parse game data', detail: String(err) });
    }
  });

  app.get('/api/cluster', async (_req, res) => {
    try {
      const cloudEntries = await fs.readdir(CLOUD_DIR, { withFileTypes: true });
      const binaries: ClusterBinary[] = [];
      for (const entry of cloudEntries) {
        if (entry.isFile() && entry.name.toLowerCase().endsWith('.exe')) {
          const stat = await fs.stat(path.join(CLOUD_DIR, entry.name));
          binaries.push({
            name: entry.name,
            sizeBytes: stat.size,
            runtime: 'Windows x64 (unsupported in Linux container)',
          });
        }
      }
      binaries.sort((a, b) => a.name.localeCompare(b.name));

      const dataEntries = await fs.readdir(CLOUD_DATA_DIR, { withFileTypes: true });
      let totalXmlCount = 0;
      let totalCfgCount = 0;
      const configs: ClusterConfigFile[] = [];

      for (const entry of dataEntries) {
        if (!entry.isFile()) continue;
        const lower = entry.name.toLowerCase();
        if (lower.endsWith('.xml')) totalXmlCount++;
        if (lower.endsWith('.cfg')) totalCfgCount++;
        if (lower.endsWith('.cfg') || entry.name === 'default_platform_config.lua') {
          const full = path.join(CLOUD_DATA_DIR, entry.name);
          const stat = await fs.stat(full);
          const text = await fs.readFile(full, 'utf-8');
          configs.push({
            name: entry.name,
            type: lower.endsWith('.cfg') ? 'cfg' : 'lua',
            sizeBytes: stat.size,
            preview: text.split(/\r?\n/).slice(0, 14).join('\n'),
          });
        }
      }
      configs.sort((a, b) => a.name.localeCompare(b.name));

      res.json({ binaries, configs, totalXmlCount, totalCfgCount });
    } catch (err) {
      res.status(500).json({ error: 'Failed to inspect cloud cluster', detail: String(err) });
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.join(ROOT_DIR, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(3000, '0.0.0.0', () => {
    console.log('Star Conflict Mod Configurator running on http://0.0.0.0:3000');
  });
}

startServer();
