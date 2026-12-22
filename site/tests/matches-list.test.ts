import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { FactsPlayerMatch, PageMatches } from '../src/lib/contracts.gen';
import { schemaFromFilters } from '../src/lib/filters';
import {
  MATCH_COLUMNS,
  MATCH_FILTER_KEYS,
  differingSample,
  filterMatches,
  formatDateTime,
  formatDay,
  matchFilterDefs,
  matchTableRows,
  matchesOfPlayer,
  readMatchFilter,
  seriesScoreText,
  teamsInRows,
  type MatchFilter,
  type MatchRow,
  stageSuffix,
} from '../src/lib/matches-list';
import { parseQuery } from '../src/lib/url-state';

const fixture = <T>(path: string): T =>
  JSON.parse(readFileSync(resolve(process.cwd(), 'tests/fixtures/data', path), 'utf-8')) as T;

const matches = fixture<PageMatches>('pages/matches.json');
const facts = fixture<FactsPlayerMatch>('facts/player_match.json');
const { rows, dimensions } = matches;

describe('differingSample', () => {
  it('is silent when the count is already shown, and names it when it differs', () => {
    expect(differingSample(2, 2)).toBeNull();
    expect(differingSample(3, 2)).toBe('from 3 games');
    expect(differingSample(1, 2)).toBe('from 1 game');
  });
});

function first<T>(list: readonly T[]): T {
  const item = list[0];
  if (item === undefined) throw new Error('empty list');
  return item;
}

const ids = (list: readonly MatchRow[]) => list.map((r) => r.match_id).sort((a, b) => a - b);
const none: MatchFilter = { scope: {}, team: null, player: null, hero: null };
const extras = {
  players: [
    { account_id: 2, name: 'zeta', name_source: 'curated' as const },
    { account_id: 1, name: 'Alpha', name_source: 'curated' as const },
  ],
  heroes: [
    { hero_id: 67, name: 'Paige' },
    { hero_id: 1, name: 'Infernus' },
  ],
};

describe('matchFilterDefs', () => {
  const defs = matchFilterDefs(matches, extras);
  const byKey = Object.fromEntries(defs.map((d) => [d.key, d]));

  it('offers the §12 filters in order, each starting with an "all" option', () => {
    expect(defs.map((d) => d.key)).toEqual([...MATCH_FILTER_KEYS]);
    for (const d of defs) expect(d.options[0]?.value).toBe('');
  });
  it('lists events newest first and caps "last N events" below the event count', () => {
    expect(byKey.event?.options.slice(1).map((o) => o.value)).toEqual(['shift06-apac', 'ns-week-68', 'ns-week-04', 'ns-week-03']);
    expect(byKey.last?.options.slice(1).map((o) => o.value)).toEqual(['1', '2', '3']);
  });
  it('lists every team of the rows once, by name, and sorts players and heroes by name', () => {
    const teams = byKey.team?.options.slice(1) ?? [];
    expect(teams.map((o) => o.value)).toContain('auskr');
    expect(new Set(teams.map((o) => o.value)).size).toBe(teams.length);
    expect(teams.map((o) => o.label)).toEqual(teamsInRows(rows).map((t) => t.name));
    expect(byKey.player?.options.slice(1).map((o) => o.label)).toEqual(['Alpha', 'zeta']);
    expect(byKey.hero?.options.slice(1).map((o) => o.value)).toEqual(['1', '67']);
  });
});

describe('readMatchFilter', () => {
  it('parses URL state through the filter schema; unknown values fall back to all', () => {
    const schema = schemaFromFilters(matchFilterDefs(matches, extras));
    const state = parseQuery('?event=ns-week-04&team=lil-troops&last=2&hero=67&player=1&region=XX', schema);
    expect(readMatchFilter(state)).toEqual({
      scope: { event_id: 'ns-week-04', region: null, stage: null, patch_id: null, last_n_events: 2 },
      team: 'lil-troops',
      player: 1,
      hero: 67,
    });
  });
  it('reads the defaults as no filter', () => {
    expect(readMatchFilter({ event: '', team: '' })).toEqual({
      scope: { event_id: null, region: null, stage: null, patch_id: null, last_n_events: null },
      team: null,
      player: null,
      hero: null,
    });
  });
});

describe('filterMatches', () => {
  it('keeps everything without a filter', () => {
    expect(filterMatches(rows, dimensions, none)).toHaveLength(24);
  });
  it('filters by event and team together (J2)', () => {
    const kept = filterMatches(rows, dimensions, { ...none, scope: { event_id: 'ns-week-04' }, team: 'lil-troops' });
    expect(ids(kept)).toEqual([40961317, 40968590, 40973442]);
  });
  it('resolves "last N events" by event order, then intersects other dimensions', () => {
    expect(filterMatches(rows, dimensions, { ...none, scope: { last_n_events: 1 } }).map((r) => r.event.event_id)).toEqual([
      'shift06-apac',
      'shift06-apac',
      'shift06-apac',
    ]);
    // Last 3 events (shift06-apac, ns-week-68, ns-week-04) ∩ NA: shift06-apac has no NA games, week 3 is out.
    const naLast3 = filterMatches(rows, dimensions, { ...none, scope: { last_n_events: 3, region: 'NA' } });
    expect(ids(naLast3)).toEqual([40961317, 40968590, 40973442, 150631450, 150654016, 151593353, 151622057, 151652821]);
  });
  it('filters by stage and patch', () => {
    expect(filterMatches(rows, dimensions, { ...none, scope: { stage: 'challenger' } })).toHaveLength(5);
    expect(filterMatches(rows, dimensions, { ...none, scope: { patch_id: '2026-11-30-6890' } })).toHaveLength(11);
  });
  it('filters by hero on either side', () => {
    expect(ids(filterMatches(rows, dimensions, { ...none, hero: 67 }))).toEqual([
      39955841, 40948993, 40968590, 150631450, 151593353, 151622057, 152306952, 152324662, 152343093,
    ]);
  });
  it('filters by player through the player facts', () => {
    const played = matchesOfPlayer(facts.rows, 130143991);
    expect([...played].sort()).toEqual([39915107, 40937186]);
    expect(ids(filterMatches(rows, dimensions, { ...none, player: 130143991 }, played))).toEqual([39915107, 40937186]);
  });
  it('refuses a player filter without the facts', () => {
    expect(() => filterMatches(rows, dimensions, { ...none, player: 1 })).toThrow(/player facts/);
  });
  it('returns nothing for a combination no match has (J3 empty state)', () => {
    expect(filterMatches(rows, dimensions, { ...none, scope: { event_id: 'shift06-apac' }, team: 'lotos' })).toEqual([]);
  });
  it('drops a game whose team is only known from its series only when that team did not play', () => {
    const noSides: MatchRow = { ...first(rows), amber: null, sapphire: null, status: 'eligible_no_sides' };
    expect(filterMatches([noSides], dimensions, { ...none, team: 'auskr' })).toHaveLength(1);
    expect(filterMatches([noSides], dimensions, { ...none, team: 'lotos' })).toHaveLength(0);
  });
});

describe('matchTableRows', () => {
  const row = first(matchTableRows(rows.filter((r) => r.match_id === 152343093)));
  it('has a cell for every column', () => {
    expect(Object.keys(row.cells).sort()).toEqual(MATCH_COLUMNS.map((c) => c.key).sort());
  });
  it('links the match, event and teams and sorts the date by timestamp', () => {
    expect(row.cells.date).toMatchObject({ text: '2026-12-11', href: '/match/152343093/', sort: '2026-12-11T11:45:38Z' });
    expect(row.cells.event).toMatchObject({ href: '/event/shift06-apac/' });
    expect(row.cells.amber).toMatchObject({ text: 'AUSKR', href: '/team/auskr/', side: 'amber' });
  });
  it('marks each side team cell won or lost from the winning side', () => {
    expect(row.cells.sapphire).toMatchObject({ outcome: 'won' });
    expect(row.cells.amber).toMatchObject({ outcome: 'lost' });
  });
  it('names the winner by team, with its side as colour, and shows the series score and game', () => {
    expect(row.cells.winner).toMatchObject({ text: 'Team Focus', side: 'sapphire' });
    expect(row.cells.winner).not.toHaveProperty('sub', 'Sapphire');
    expect(row.cells.series).toMatchObject({ text: '0–2', sub: 'G2' });
    expect(row.cells.duration).toBe(2037);
    expect(row.cells.patch).toBe('Minor Update - 11-30-2026');
  });
  it('shows reasons, not blanks, for missing sides and patch', () => {
    const bare = first(matchTableRows([
      { ...first(rows), amber: null, sapphire: null, series: null, patch: { value: null, unavailable_reason: 'patch_unknown' } },
    ]));
    expect(bare.cells.amber).toMatchObject({ text: 'Sides unknown' });
    expect(bare.cells.winner).toMatchObject({ text: 'Sapphire' });
    expect(bare.cells.series).toBe('No series');
    expect(bare.cells.patch).toBe('Patch unknown');
  });
  it('badges grand-final games and edges their row; other stages keep plain text (owner 2026-12-20)', () => {
    const final = first(matchTableRows([{ ...first(rows), stage: 'finals' }]));
    expect(final.cells.stage).toEqual({ text: 'Finals', badge: 'final' });
    expect(final.highlight).toBe('final');
    for (const stage of ['challenger', 'other', null] as const) {
      const plain = first(matchTableRows([{ ...first(rows), stage }]));
      expect(typeof plain.cells.stage).toBe('string');
      expect(plain.highlight).toBeUndefined();
    }
  });
});

describe('dates', () => {
  it('formats UTC days and times', () => {
    expect(formatDay('2026-12-11T11:45:38Z')).toBe('2026-12-11');
    expect(formatDateTime('2026-12-11T11:45:38Z')).toBe('2026-12-11 11:45 UTC');
    expect(formatDateTime('not a date')).toBe('not a date');
  });
});

describe('seriesScoreText (Codex P1: scores were in registry order, not column order)', () => {
  const a = { team_id: 'leviathan', name: 'Leviathan', logo: null };
  const b = { team_id: 'buff-enjoyers', name: 'Buff Enjoyers', logo: null };
  const series = {
    series_id: 's',
    game_number: 1,
    team_a: b,
    team_b: a,
    score: { team_a: 1, team_b: 2 },
  } as unknown as NonNullable<MatchRow['series']>;

  it('swaps to Amber–Sapphire order when amber is team B', () => {
    expect(seriesScoreText(series, a)).toBe('2–1');
  });
  it('keeps the order when amber is team A', () => {
    expect(seriesScoreText(series, b)).toBe('1–2');
  });
  it('labels each score with its team when sides are unknown', () => {
    expect(seriesScoreText(series, null)).toBe('Buff Enjoyers 1–2 Leviathan');
  });
});

describe('stageSuffix', () => {
  it('labels real stages and drops other / missing', () => {
    expect(stageSuffix('finals')).toBe(' · Finals');
    expect(stageSuffix('other')).toBe('');
    expect(stageSuffix(null)).toBe('');
  });
});
