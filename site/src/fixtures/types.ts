/**
 * Fixture types for the component gallery.
 *
 * These mirror the planned JSON data contract by hand. When the JSON Schemas
 * land (phase 1, data agent), replace this file with the generated types and
 * keep the exported names, so components and fixtures need no other change.
 */

export type Side = 'amber' | 'sapphire';

export interface TeamRef {
  id: string;
  name: string;
  /** Short text badge, e.g. "AUS". Teams never get logos (no AI imagery). */
  tag: string;
}

export interface HeroRef {
  id: number;
  name: string;
  /** Site-relative path of the pinned official portrait (resolve with assetHref); null → text fallback. */
  portrait: string | null;
}

export interface PlayerRef {
  accountId: number;
  handle: string;
}

export interface PlayerMatchLine {
  player: PlayerRef;
  hero: HeroRef;
  side: Side;
  kills: number;
  deaths: number;
  assists: number;
  souls: number;
  soulsPerMin: number;
  damage: number;
  healing: number;
  lastHits: number;
  denies: number;
  level: number;
}

export type ObjectiveKind = 'guardian' | 'walker' | 'base-guardian' | 'shrine' | 'patron' | 'mid-boss';

export interface ObjectiveEvent {
  /** Seconds from match start. */
  t: number;
  kind: ObjectiveKind;
  lane: 'yellow' | 'green' | 'blue' | 'purple' | 'mid' | 'base';
  /** Side that destroyed or took the objective. */
  side: Side;
  label: string;
}

export interface SoulLeadPoint {
  /** Seconds from match start. */
  t: number;
  /** Amber net worth minus Sapphire net worth; positive = Amber ahead. */
  lead: number;
}

export interface MatchDetail {
  matchId: number;
  event: string;
  stage: string;
  seriesLabel: string;
  game: number;
  startTime: string; // ISO 8601
  durationS: number;
  patch: string;
  winner: Side;
  teams: Record<Side, TeamRef>;
  players: PlayerMatchLine[];
  objectives: ObjectiveEvent[];
  soulLead: SoulLeadPoint[];
}

/** One row of the Players list (aggregated over the default scope). */
export interface PlayerSummary {
  player: PlayerRef;
  team: TeamRef | null;
  games: number;
  wins: number;
  kills: number;
  deaths: number;
  assists: number;
  soulsPerMin: number | null;
  damagePerMin: number | null;
  mainHero: HeroRef;
}

export interface StatValue {
  /** null = unavailable (not recorded / not computable). 0 is a real zero. */
  value: number | null;
  unit?: string;
  /** Sample size the value is computed from. */
  n?: number;
  /** Lower and upper bounds of a Wilson 95% interval, as proportions. */
  interval?: [number, number] | null;
}
