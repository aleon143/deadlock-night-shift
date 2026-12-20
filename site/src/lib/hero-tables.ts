/**
 * Table and chart models for the heroes list and the hero page (plan §12, F9).
 *
 * Rows come from `pages/heroes.json` / `pages/hero/{id}.json` or, for filtered list views, from
 * `facts/hero_match.json` summed by `summarizeHeroes` (metrics.ts), which applies the pick-rate
 * side rule (PLAN-13). Nothing here computes a statistic: it picks fields and formats them.
 */
import type { FactsHeroMatch, HeroRef, PageHero, PageHeroes, ScopeDimensions } from './contracts.gen';
import {
  eventHref,
  type HeroColours,
  formatDate,
  heroHref,
  matchHref,
  playerFilterDefs,
  playerHref,
  rateCell,
  reasonText,
  statCell,
  type FormPoint,
} from './entity-tables';
import type { FilterDef } from './filters';
import { LOW_SAMPLE_GAMES, summarizeHeroes } from './metrics';
import { assetHref } from './nav';
import type { ScopeFilter } from './scope';
import type { Column, TableRow } from './table-types';

const rateColumn = (key: string, label: string, title: string, bar?: Column['bar']): Column => ({
  key,
  label,
  title: `${title} (with 95% Wilson interval)`,
  kind: 'pct',
  sortable: true,
  ...(bar ? { bar } : {}),
});

// ── Heroes list ─────────────────────────────────────────────────────────────

export type HeroListRow = PageHeroes['rows'][number];

export const HERO_COLUMNS: Column[] = [
  { key: 'hero', label: 'Hero', kind: 'entity', sortable: true, priority: 'primary', portraitSize: 'lg' },
  { key: 'picks', label: 'Picks', title: 'Matches with the hero', kind: 'int', sortable: true, priority: 'primary' },
  rateColumn('pick_rate', 'Pick rate', 'Matches with the hero over matches in scope', { hue: 'row' }),
  rateColumn('ban_rate', 'Ban rate', 'Games where the hero was banned over games with a recorded draft in scope', { hue: 'row' }),
  rateColumn('win_rate', 'Win rate', 'Wins over picks', { mid: 0.5, hue: 'row' }),
  { key: 'kda', label: 'KDA', title: 'Kills plus assists per death', kind: 'dec2', sortable: true },
  { key: 'spm', label: 'Souls/min', title: 'Souls per minute', kind: 'int', sortable: true, priority: 'secondary' },
  { key: 'dpm', label: 'Dmg/min', title: 'Damage per minute', kind: 'int', sortable: true, priority: 'secondary' },
];

export function heroTableRows(rows: readonly HeroListRow[], colours?: HeroColours): TableRow[] {
  return rows.map((row) => {
    const hue = colours?.get(row.hero.hero_id);
    return {
      id: String(row.hero.hero_id),
      lowSample: row.low_sample,
      ...(hue ? { hue } : {}),
      cells: {
        hero: { text: row.hero.name, href: heroHref(row.hero.hero_id), portrait: assetHref(row.hero.portrait), ...(hue ? { hue } : {}) },
        picks: row.picks,
        matches: row.pick_rate.denominator,
        pick_rate: rateCell(row.pick_rate),
        ban_rate: rateCell(row.ban_rate),
        win_rate: rateCell(row.win_rate),
        kda: statCell(row.kda, 2),
        spm: statCell(row.souls_per_min, 0),
        dpm: statCell(row.damage_per_min, 0),
      },
    };
  });
}

/** Hero names and portraits by id, from the default payload. */
export type HeroDirectory = Record<string, HeroRef>;

export function heroDirectory(rows: readonly HeroListRow[]): HeroDirectory {
  const out: HeroDirectory = {};
  for (const row of rows) out[String(row.hero.hero_id)] = row.hero;
  return out;
}

/**
 * The heroes list for another scope: `summarizeHeroes` over the facts file (pick rate uses the
 * same scope's `scope_matches`, ban rate its drafted ones, and a side filter counts picks and
 * bans on that side only). A hero
 * missing from the directory is shown by id.
 */
export function heroRowsFromFacts(
  facts: Pick<FactsHeroMatch, 'dimensions' | 'rows' | 'scope_matches' | 'ban_rows'>,
  filter: ScopeFilter,
  directory: HeroDirectory,
  lowSampleThreshold = LOW_SAMPLE_GAMES,
): HeroListRow[] {
  return summarizeHeroes(facts, filter, { lowSampleThreshold }).map((s) => ({
    hero: directory[String(s.hero_id)] ?? { hero_id: s.hero_id, name: `Hero ${s.hero_id}`, portrait: null },
    picks: s.picks,
    wins: s.wins,
    bans: s.bans,
    pick_rate: s.pick_rate,
    ban_rate: s.ban_rate,
    win_rate: s.win_rate,
    kda: s.kda,
    souls_per_min: s.souls_per_min,
    damage_per_min: s.damage_per_min,
    low_sample: s.low_sample,
  }));
}

/** The players list's scope filters without its minimum-games control. */
export function heroFilterDefs(dimensions: ScopeDimensions): FilterDef[] {
  return playerFilterDefs(dimensions, LOW_SAMPLE_GAMES).filter((f) => f.key !== 'min');
}

// ── Hero page: trends ───────────────────────────────────────────────────────

export type HeroTrendRow = PageHero['by_event'][number] | PageHero['by_patch'][number];

/** Event name, patch label, or the unknown-patch reason. */
export function trendLabel(row: HeroTrendRow): string {
  if ('event' in row) return row.event.name;
  return row.patch.value === null ? reasonText(row.patch.unavailable_reason ?? 'patch_unknown') : row.patch.value.label;
}

/** Win rate per trend row for FormChart (payload order: oldest first). */
export function trendPoints(rows: readonly HeroTrendRow[]): FormPoint[] {
  return rows.map((row) => ({
    label: trendLabel(row),
    games: row.picks,
    winRate: row.win_rate.value,
    low: row.win_rate.interval?.low ?? null,
    high: row.win_rate.interval?.high ?? null,
    kda: statCell(row.kda, 2).text,
    reason: row.win_rate.value === null ? reasonText(row.win_rate.unavailable_reason) : null,
    lowSample: row.win_rate.low_sample,
  }));
}

export const TREND_COLUMNS = (label: string): Column[] => [
  { key: 'label', label, kind: 'entity' },
  { key: 'picks', label: 'Picks', kind: 'int' },
  // Each row's pick-rate denominator differs, so it is shown (plan §11; Codex phase 4 r1).
  { key: 'matches', label: 'Matches', title: 'Counted matches in that ' + label.toLowerCase() + ' (pick-rate denominator)', kind: 'int' },
  rateColumn('pick_rate', 'Pick rate', 'Matches with the hero over matches in that ' + label.toLowerCase()),
  rateColumn('win_rate', 'Win rate', 'Wins over picks'),
];

export function trendRows(rows: readonly HeroTrendRow[]): TableRow[] {
  return rows.map((row, index) => ({
    id: 'event' in row ? row.event.event_id : (row.patch.value?.patch_id ?? `unknown-${index}`),
    lowSample: row.win_rate.low_sample,
    cells: {
      label: 'event' in row ? { text: row.event.name, href: eventHref(row.event.event_id) } : { text: trendLabel(row) },
      picks: row.picks,
      matches: row.pick_rate.denominator,
      pick_rate: rateCell(row.pick_rate),
      win_rate: rateCell(row.win_rate),
    },
  }));
}

// ── Hero page: players and matches ─────────────────────────────────────────

export const TOP_PLAYER_COLUMNS: Column[] = [
  { key: 'player', label: 'Player', kind: 'entity', sortable: true },
  { key: 'games', label: 'Games', title: 'Games on this hero', kind: 'int', sortable: true },
  rateColumn('win_rate', 'Win rate', 'Win rate on this hero'),
  { key: 'kda', label: 'KDA', title: 'Kills plus assists per death', kind: 'dec2', sortable: true },
  { key: 'spm', label: 'Souls/min', title: 'Souls per minute', kind: 'int', sortable: true },
];

export function topPlayerRows(rows: PageHero['top_players']): TableRow[] {
  return rows.map((row) => ({
    id: String(row.player.account_id),
    lowSample: row.low_sample,
    cells: {
      player: { text: row.player.name, href: playerHref(row.player.account_id) },
      games: row.games,
      win_rate: rateCell(row.win_rate),
      kda: statCell(row.kda, 2),
      spm: statCell(row.souls_per_min, 0),
    },
  }));
}

export const RECENT_MATCH_COLUMNS: Column[] = [
  { key: 'date', label: 'Date', kind: 'entity', sortable: true, defaultDirection: 'descending' },
  { key: 'event', label: 'Event', kind: 'entity', sortable: true, priority: 'secondary' },
  { key: 'player', label: 'Player', kind: 'entity', sortable: true },
  { key: 'result', label: 'Result', kind: 'text', sortable: true },
  { key: 'k', label: 'K', title: 'Kills', kind: 'int', sortable: true },
  { key: 'd', label: 'D', title: 'Deaths', kind: 'int', sortable: true },
  { key: 'a', label: 'A', title: 'Assists', kind: 'int', sortable: true },
  { key: 'souls', label: 'Souls', kind: 'souls', sortable: true, priority: 'secondary' },
  { key: 'duration', label: 'Duration', kind: 'duration', sortable: true, priority: 'secondary' },
];

export function recentMatchRows(rows: PageHero['recent_matches']): TableRow[] {
  return rows.map((row) => ({
    id: String(row.match_id),
    side: row.side,
    cells: {
      date: { text: formatDate(row.start_time), href: matchHref(row.match_id), sort: row.start_time },
      event: { text: row.event.name, href: eventHref(row.event.event_id) },
      player: { text: row.player.name, href: playerHref(row.player.account_id) },
      result: { text: row.won ? 'Win' : 'Loss', outcome: row.won ? 'won' : 'lost' },
      k: row.kills,
      d: row.deaths,
      a: row.assists,
      souls: row.net_worth,
      duration: row.duration_s,
    },
  }));
}
