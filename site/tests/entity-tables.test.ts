import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { FactsPlayerMatch, GameSummary, PageCoverage, PagePlayer, PagePlayers, SeriesSummary, StandingsGroup } from '../src/lib/contracts.gen';
import {
  latestResultText,
  COVERAGE_EVENTS_ANCHOR,
  EVENT_COLUMNS,
  eventListRows,
  HERO_POOL_COLUMNS,
  PLAYER_COLUMNS,
  TEAM_COLUMNS,
  TEAM_HERO_POOL_COLUMNS,
  playerHeroPoolRows,
  notCountedCell,
  notCountedText,
  filterFacetRows,
  formPoints,
  gameLinks,
  matchHistoryRows,
  playerDirectory,
  playerFilterDefs,
  playerQuery,
  playerRowsFromFacts,
  playerTableRows,
  rateCell,
  rateTile,
  rosterTimeline,
  seriesOutcome,
  seriesView,
  standingsRows,
  statCell,
  statTile,
  withMinGames,
  type FacetRow,
  seriesFraming,
  standingsCaption,
  eventSubtitle,
} from '../src/lib/entity-tables';
import { rate, summarizePlayerRows } from '../src/lib/metrics';
import { href } from '../src/lib/nav';
import { filterFacts, resolveScope } from '../src/lib/scope';
import { moonPhase } from '../src/lib/moon';
import type { RichCell } from '../src/lib/table-types';

const facts = JSON.parse(
  readFileSync(resolve(__dirname, 'fixtures/data/facts/player_match.json'), 'utf-8'),
) as FactsPlayerMatch;
const players = JSON.parse(
  readFileSync(resolve(__dirname, '../../contracts/examples/page-players.json'), 'utf-8'),
) as PagePlayers;

const rich = (cell: unknown) => cell as RichCell;

describe('cells', () => {
  it('formats a rate with its Wilson interval', () => {
    const cell = rateCell(rate(6, 10));
    expect(cell.text).toBe('60.0%');
    expect(cell.sort).toBeCloseTo(0.6);
    expect(cell.sub).toBe('CI 31–83%');
  });
  it('shows the contract reason, never 0, when a rate is unavailable', () => {
    const cell = rateCell(rate(0, 0, { emptyReason: 'not_destroyed' }));
    expect(cell.text).toBe('None destroyed');
    expect(cell.sort).toBeNull(); // sortRows puts null last in both directions
  });
  it('a zero rate is a value, not unavailable', () => {
    expect(rateCell(rate(0, 4)).text).toBe('0.0%');
  });
  it('formats stats and their reasons', () => {
    expect(statCell({ value: 3.456, n: 4 }, 2).text).toBe('3.46');
    expect(statCell({ value: 1234.4, n: 4 }, 0).text).toBe('1,234');
    expect(statCell({ value: null, n: 3, unavailable_reason: 'no_snapshot' }).text).toBe('No snapshot');
  });
  it('tiles carry the percentage, interval and reason', () => {
    const tile = rateTile(rate(3, 4));
    expect(tile.value).toBeCloseTo(75);
    expect(tile.n).toBe(4);
    expect(tile.lowSample).toBe(true);
    expect(tile.interval).not.toBeNull();
    expect(rateTile(rate(0, 0)).unavailableReason).toBe('No games');
    expect(statTile({ value: null, n: 0, unavailable_reason: 'not_recorded' }).unavailableReason).toBe('Not recorded');
    expect(statTile({ value: 2, n: 12 }).lowSample).toBe(false);
  });
});

describe('players list', () => {
  const directory = playerDirectory(players.rows);

  it('recomputes each player with summarizePlayerRows over the same scope', () => {
    const filter = { side: 'amber' as const };
    const rows = playerRowsFromFacts(facts, filter, directory);
    const scoped = filterFacts(facts.rows, resolveScope(filter, facts.dimensions), 'player_hero');
    expect(rows.length).toBe(new Set(scoped.map((r) => r.account_id)).size);
    for (const row of rows) {
      const expected = summarizePlayerRows(scoped.filter((r) => r.account_id === row.player.account_id));
      expect(row.games).toBe(expected.games);
      expect(row.wins).toBe(expected.wins);
      expect(row.win_rate).toEqual(expected.win_rate);
      expect(row.kda).toEqual(expected.kda);
      expect(row.souls_per_min).toEqual(expected.souls_per_min);
      expect(row.damage_per_min).toEqual(expected.damage_per_min);
      expect(row.low_sample).toBe(expected.low_sample);
    }
  });

  it('names players from the directory and falls back to the account id', () => {
    const [first] = facts.rows;
    if (!first) throw new Error('fixture has no rows');
    const known = { [String(first.account_id)]: { player: { account_id: first.account_id, name: 'Known', name_source: 'curated' as const }, current_team: null } };
    const rows = playerRowsFromFacts(facts, {}, known);
    expect(rows.find((r) => r.player.account_id === first.account_id)?.player.name).toBe('Known');
    const other = rows.find((r) => r.player.account_id !== first.account_id);
    expect(other?.player).toEqual({ account_id: other?.player.account_id, name: String(other?.player.account_id), name_source: 'account_id' });
  });

  it('an empty scope gives no rows', () => {
    expect(playerRowsFromFacts(facts, { event_id: 'no-such-event' }, directory)).toEqual([]);
  });

  it('applies the games threshold', () => {
    const rows = playerRowsFromFacts(facts, {}, directory);
    const kept = withMinGames(rows, 3);
    expect(kept.every((r) => r.games >= 3)).toBe(true);
    expect(kept.length).toBe(rows.filter((r) => r.games >= 3).length);
  });

  it('builds linked table rows with the low-sample flag', () => {
    const [row] = playerTableRows(players.rows);
    const source = players.rows[0];
    if (!row || !source) throw new Error('example has no rows');
    expect(rich(row.cells.player).href).toBe(`/player/${source.player.account_id}/`);
    expect(row.lowSample).toBe(source.low_sample);
    expect(row.cells.games).toBe(source.games);
  });

  it('turns filter state into a scope and threshold', () => {
    expect(playerQuery({ min: '10', event: '', region: '', stage: '', patch: '', side: '', last: '' }, 10)).toEqual({
      filter: {},
      minGames: 10,
      isDefaultScope: true,
    });
    expect(playerQuery({ min: '3', event: 'shift06', region: 'APAC', side: 'amber', last: '2', stage: '', patch: '' }, 10)).toEqual({
      filter: { event_id: 'shift06', region: 'APAC', side: 'amber', last_n_events: 2 },
      minGames: 3,
      isDefaultScope: false,
    });
  });

  it('offers the default threshold first so it is the absent URL value', () => {
    const defs = playerFilterDefs(facts.dimensions, 7);
    const min = defs.find((d) => d.key === 'min');
    expect(min?.options[0]?.value).toBe('7');
    expect(min?.options.map((o) => o.value)).toContain('1');
    expect(defs.map((d) => d.key)).toEqual(['min', 'event', 'last', 'region', 'stage', 'patch', 'side']);
  });
});

describe('events list', () => {
  const coverage: PageCoverage['events'] = [
    {
      event: { event_id: 'ns-week-03', name: 'Night Shift #03' },
      counts: { pending_api: 1, eligible: 4, eligible_no_sides: 2, forfeit: 1, unavailable: 0, rejected: 1 },
      diagnostics: [],
    },
  ];
  it('lists events newest first with coverage counts and links only to built pages', () => {
    const rows = eventListRows(facts.dimensions, coverage, (id) => id === 'ns-week-03');
    expect(rows.map((r) => r.id)).toEqual(['shift06-apac', 'ns-week-04', 'ns-week-03']);
    const week3 = rows.find((r) => r.id === 'ns-week-03');
    expect(week3?.cells.counted).toBe(6);
    expect(rich(week3?.cells.not_counted).text).toBe('2 without sides · 1 pending · 2 not in stats');
    expect(rich(week3?.cells.not_counted).sort).toBe(5);
    expect(rich(week3?.cells.event).href).toBe('/event/ns-week-03/');
    expect(rich(rows[0]?.cells.event).href).toBeUndefined();
    expect(rows[0]?.cells.counted).toBeNull();
    expect(rows[0]?.cells.not_counted).toBeNull();
  });

  it('gives each dated event the moon phase of its start date, and none when undated', () => {
    const rows = eventListRows(facts.dimensions, coverage, () => true);
    const dated = facts.dimensions.events.filter((e) => e.start_date);
    expect(dated.length).toBeGreaterThan(0);
    for (const e of dated) {
      expect(rich(rows.find((r) => r.id === e.event_id)?.cells.date).moon).toEqual(moonPhase(e.start_date));
    }
    const undated = {
      ...facts.dimensions,
      events: facts.dimensions.events.map((e) => ({ ...e, start_date: null })),
    };
    for (const row of eventListRows(undated, coverage, () => true)) {
      expect('moon' in rich(row.cells.date)).toBe(false);
    }
  });

  describe('"Not counted" cell', () => {
    const zero = { pending_api: 0, eligible: 0, eligible_no_sides: 0, forfeit: 0, unavailable: 0, rejected: 0 };
    it('is a dash without a link when every game is fully counted', () => {
      expect(notCountedText({ ...zero, eligible: 12 })).toBe('—');
      expect(notCountedCell({ ...zero, eligible: 12 })).toEqual({ text: '—', sort: 0 });
    });
    it('names a single non-zero part', () => {
      expect(notCountedText({ ...zero, eligible_no_sides: 48 })).toBe('48 without sides');
      expect(notCountedText({ ...zero, pending_api: 3 })).toBe('3 pending');
      expect(notCountedText({ ...zero, forfeit: 1, unavailable: 2, rejected: 3 })).toBe('6 not in stats');
    });
    it('lists several parts in a fixed order and leaves out the zero ones', () => {
      expect(notCountedText({ ...zero, pending_api: 1, forfeit: 2 })).toBe('1 pending · 2 not in stats');
      expect(notCountedText({ ...zero, eligible_no_sides: 4, rejected: 1 })).toBe('4 without sides · 1 not in stats');
      expect(notCountedText({ ...zero, eligible_no_sides: 2, pending_api: 1, unavailable: 2 })).toBe('2 without sides · 1 pending · 2 not in stats');
    });
    it('reads correctly for one game and for many', () => {
      expect(notCountedText({ ...zero, eligible_no_sides: 1 })).toBe('1 without sides');
      expect(notCountedText({ ...zero, pending_api: 1 })).toBe('1 pending');
      expect(notCountedText({ ...zero, rejected: 1 })).toBe('1 not in stats');
      expect(notCountedText({ ...zero, eligible_no_sides: 1200 })).toBe('1,200 without sides');
    });
    it('sorts by the total, links to the coverage page and is absent without coverage', () => {
      const cell = notCountedCell({ ...zero, eligible: 5, eligible_no_sides: 2, pending_api: 1, forfeit: 1, unavailable: 1, rejected: 1 });
      expect(cell?.sort).toBe(6);
      expect(cell?.href).toBe(`/${COVERAGE_EVENTS_ANCHOR}`);
      expect(notCountedCell(undefined)).toBeNull();
    });
    it('replaces the three count columns and explains each part in its title', () => {
      expect(EVENT_COLUMNS.map((c) => c.key)).toEqual(['event', 'date', 'regions', 'counted', 'not_counted']);
      const column = EVENT_COLUMNS.find((c) => c.key === 'not_counted');
      expect(column?.sortable).toBe(true);
      expect(column?.title).toMatch(/sides unknown.*match API.*forfeit, unavailable or rejected/i);
    });
  });
});

describe('event page', () => {
  it('keeps the payload rank order', () => {
    const group: StandingsGroup = {
      region: 'EU',
      rows: [
        { rank: 1, team: { team_id: 'b', name: 'B', logo: null }, series_wins: 2, series_losses: 0, game_wins: 4, game_losses: 1, game_diff: 3 },
        { rank: 2, team: { team_id: 'a', name: 'A', logo: null }, series_wins: 1, series_losses: 1, game_wins: 3, game_losses: 3, game_diff: 0 },
      ],
    };
    const rows = standingsRows(group);
    expect(rows.map((r) => r.id)).toEqual(['b', 'a']);
    expect(rows[0]?.cells.series).toBe('2–0');
    expect(rows[0]?.cells.diff).toBe(3);
  });

  const game = (over: Partial<GameSummary>): GameSummary => ({
    game_key: 'g',
    game_number: 1,
    match_id: 1,
    status: 'eligible',
    winning_side: 'amber',
    winner: { team_id: 'a', name: 'A', logo: null },
    duration_s: 1800,
    ...over,
  });

  it('links counted games to their match and explains the others', () => {
    const links = gameLinks([
      game({}),
      game({ game_number: 2, match_id: null, status: 'forfeit', winner: null, winning_side: null, duration_s: null }),
      game({ game_number: null, match_id: 7, status: 'eligible_no_sides', winner: null, winning_side: 'sapphire' }),
    ]);
    expect(links[0]).toEqual({ label: 'Game 1', href: '/match/1/', detail: 'A won · 30:00', side: 'amber', winner: 'A won', rest: '30:00' });
    expect(links[1]).toMatchObject({ label: 'Game 2', href: null, detail: 'Forfeit' });
    expect(links[2]).toMatchObject({ label: 'Game 3', href: '/match/7/', detail: 'Sapphire won · 30:00' });
    expect(links[1]).toMatchObject({ winner: null, rest: 'Forfeit' });
    expect(links[2]).toMatchObject({ winner: 'Sapphire won', rest: '30:00' });
    expect(gameLinks([game({ winner: { team_id: 'l', name: 'Leviathan', logo: null }, duration_s: 1787 })])[0]).toMatchObject({
      winner: 'Leviathan won',
      rest: '29:47',
    });
    expect(gameLinks([game({ status: 'eligible_no_sides', winner: null, winning_side: 'amber' })])[0]).toMatchObject({ winner: 'Amber won' });
  });

  describe('seriesOutcome', () => {
    const base = {
      team_a: { team_id: 'a', name: 'A', logo: null },
      team_b: { team_id: 'b', name: 'B', logo: null },
    };
    const winB = { team_id: 'b', name: 'B', logo: null };
    it('marks winner and loser', () => {
      expect(seriesOutcome({ ...base, winner: winB, result_source: 'inferred' })).toEqual({ a: 'lost', b: 'won', awarded: false });
    });
    it('flags awarded results, including 0-0', () => {
      expect(seriesOutcome({ ...base, winner: winB, result_source: 'awarded' })).toEqual({ a: 'lost', b: 'won', awarded: true });
    });
    it('gives no outcome without a counted result', () => {
      expect(seriesOutcome({ ...base, winner: winB, result_source: 'none' })).toEqual({ a: 'none', b: 'none', awarded: false });
      expect(seriesOutcome({ ...base, winner: null, result_source: 'none' })).toEqual({ a: 'none', b: 'none', awarded: false });
    });
  });

  it('summarises a series with its result source', () => {
    const series: SeriesSummary = {
      series_id: 's1',
      event: { event_id: 'e', name: 'Event' },
      region: null,
      stage: 'finals',
      format: 'bo3',
      status: 'completed',
      team_a: { team_id: 'a', name: 'A', logo: null },
      team_b: { team_id: 'b', name: 'B', logo: null },
      score: { team_a: 2, team_b: 1 },
      winner: { team_id: 'a', name: 'A', logo: null },
      result_source: 'awarded',
      first_start_time: '2026-12-11T10:00:00Z',
      games: [game({})],
    };
    const view = seriesView(series, null);
    expect(view.score).toBe('2–1');
    expect(view.result).toBe('A won (awarded)');
    expect(view.teamA.won).toBe(true);
    expect(view.teamB.won).toBe(false);
    expect(view.moon).toBeNull();
    expect(view.teamA.outcome).toBe('won');
    expect(view.teamB.outcome).toBe('lost');
    expect(view.awarded).toBe(true);
    expect(view.teamA.logo).toBeNull();
    const withLogo = seriesView({ ...series, team_a: { ...series.team_a, logo: 'data/teams/a/logo.webp' } }, null);
    expect(withLogo.teamA.logo).toBe(href('data/teams/a/logo.webp'));
    expect(withLogo.teamB.logo).toBeNull();
    // One week, one moon: the series gets its event's start_date moon, whatever its own timestamp says.
    const starts = new Map([[series.event.event_id, '2026-12-11']]);
    const late = { ...series, first_start_time: '2026-12-20T10:00:00Z' };
    expect(moonPhase('2026-12-20T10:00:00Z')?.index).not.toBe(moonPhase('2026-12-11')?.index);
    expect(seriesView(late, starts).moon).toEqual(moonPhase('2026-12-11'));
    expect(seriesView({ ...late, first_start_time: null }, starts).moon).toEqual(moonPhase('2026-12-11'));
    expect(seriesView(late, new Map()).moon).toBeNull();
    const awarded00 = seriesView({ ...series, score: { team_a: 0, team_b: 0 } }, null);
    expect(awarded00.teamA.outcome).toBe('won');
    expect(awarded00.awarded).toBe(true);
    const noResult = seriesView({ ...series, result_source: 'none' }, null);
    expect(noResult.teamA).toMatchObject({ outcome: 'none', won: false });
    expect(noResult.awarded).toBe(false);
    expect(view.meta).toBe('Event · Finals · No region · BO3 · 11 Dec 2026');
    expect([view.scoreA, view.scoreB]).toEqual([2, 1]);
    expect(seriesView({ ...series, winner: null, result_source: 'none', status: 'in_progress' }, null).result).toBe('In progress');
    // The home card's result line says "won" only for a counted result (Codex winners r1).
    expect(latestResultText(series)).toBe('A won');
    expect(latestResultText({ ...series, result_source: 'inferred' })).toBe('A won');
    expect(latestResultText({ ...series, result_source: 'none' })).toBe('Completed, no counted result');
    expect(latestResultText({ ...series, winner: null, result_source: 'none', status: 'in_progress' })).toBe('In progress');
    expect(latestResultText({ ...series, winner: null, result_source: 'none', status: 'unresolved' })).toBe('Unresolved');
  });
});

describe('player and team pages', () => {
  it('form points keep the interval and the reason', () => {
    const points = formPoints([
      { event: { event_id: 'e1', name: 'E1' }, games: 4, win_rate: rate(3, 4), kda: { value: 2.5, n: 4 } },
      { event: { event_id: 'e2', name: 'E2' }, games: 0, win_rate: rate(0, 0), kda: { value: null, n: 0, unavailable_reason: 'no_games' } },
    ]);
    expect(points[0]).toMatchObject({ label: 'E1', winRate: 0.75, kda: '2.50', reason: null, lowSample: true });
    expect(points[0]?.low).toBeGreaterThan(0);
    expect(points[1]).toMatchObject({ winRate: null, low: null, reason: 'No games', kda: 'No games' });
  });

  it('match history hero cells carry the portrait resolved under the site base, or null', () => {
    const page = JSON.parse(
      readFileSync(resolve(__dirname, 'fixtures/data/pages/player/1009703898.json'), 'utf-8'),
    ) as PagePlayer;
    const history = page.match_history;
    const withArt = history.filter((row) => row.hero.portrait !== null);
    expect(withArt.length).toBeGreaterThan(0);
    const cells = matchHistoryRows(history).map((row) => rich(row.cells.hero));
    expect(cells.map((c) => c.portrait)).toEqual(history.map((row) => (row.hero.portrait === null ? null : href(row.hero.portrait))));
    const first = withArt[0] as (typeof history)[number];
    const [cell] = matchHistoryRows([first]).map((row) => rich(row.cells.hero));
    expect(cell?.portrait).toBe(href(`data/heroes/${first.hero.hero_id}/portrait.webp`));
    expect(cell?.portrait).toMatch(/^\/.*data\/heroes\/\d+\/portrait\.webp$/);
    expect(cell).toMatchObject({ text: first.hero.name, href: `/hero/${first.hero.hero_id}/` });
    // A hero without exported art keeps the key, as null: the table shows the initials fallback.
    const [textOnly] = matchHistoryRows([{ ...first, hero: { hero_id: 1, name: 'X', portrait: null } }]);
    expect(rich(textOnly?.cells.hero)).toHaveProperty('portrait', null);
  });

  it('hero pool rows carry the hero colour and the games column has a row-hued bar', () => {
    const pool = [
      { hero: { hero_id: 5, name: 'Five', portrait: null }, games: 4, win_rate: rate(2, 4), kda: { value: 2, n: 4 }, souls_per_min: { value: 500, n: 4 } },
    ] as unknown as PagePlayer['hero_pool'];
    const [row] = playerHeroPoolRows(pool, new Map([[5, '#112233']]));
    expect(row?.hue).toBe('#112233');
    expect(rich(row?.cells.hero).hue).toBe('#112233');
    expect(HERO_POOL_COLUMNS.find((c) => c.key === 'games')?.bar).toEqual({ hue: 'row' });
    expect(TEAM_HERO_POOL_COLUMNS.find((c) => c.key === 'picks')?.bar).toEqual({ hue: 'row' });
    expect(playerHeroPoolRows(pool)[0]?.hue).toBeUndefined();
    expect(PLAYER_COLUMNS.find((c) => c.key === 'games')?.bar).toBeDefined();
    expect(TEAM_COLUMNS.find((c) => c.key === 'games')?.bar).toBeDefined();
  });

  it('filters history rows by prefixed facets', () => {
    const rows: FacetRow[] = [
      { id: '1', cells: {}, facets: { event: 'e1', result: 'win' } },
      { id: '2', cells: {}, facets: { event: 'e1', result: 'loss' } },
      { id: '3', cells: {}, facets: { event: 'e2', result: 'win' } },
    ];
    expect(filterFacetRows(rows, { h_event: 'e1', h_result: '' }, 'h_').map((r) => r.id)).toEqual(['1', '2']);
    expect(filterFacetRows(rows, { h_event: 'e1', h_result: 'win', other: 'x' }, 'h_').map((r) => r.id)).toEqual(['1']);
    expect(filterFacetRows(rows, {}, 'h_')).toHaveLength(3);
  });

  it('places roster spells on a shared axis', () => {
    const bars = rosterTimeline([
      { player: { account_id: 1, name: 'P1', name_source: 'curated' }, first_start: '2026-01-01T00:00:00Z', last_start: '2026-01-11T00:00:00Z', games: 5 },
      { player: { account_id: 2, name: 'P2', name_source: 'curated' }, first_start: '2026-01-06T00:00:00Z', last_start: '2026-01-06T00:00:00Z', games: 1 },
    ]);
    expect(bars[0]).toMatchObject({ start: 0, width: 1 });
    expect(bars[1]?.start).toBeCloseTo(0.5);
    expect(bars[1]?.width).toBe(0);
    const single = rosterTimeline([
      { player: { account_id: 1, name: 'P1', name_source: 'curated' }, first_start: '2026-01-01T00:00:00Z', last_start: '2026-01-01T00:00:00Z', games: 1 },
    ]);
    expect(single[0]).toMatchObject({ start: 0, width: 1 });
  });
});

describe('seriesFraming (P4-11, P4-12)', () => {
  it('a series is a result when it has games or an award, whatever its cutoff', () => {
    const preview = seriesFraming(0, '2025-10-01T18:00:00Z', 'none');
    expect([preview.eyebrow, preview.going, preview.played, preview.emptyGames.title]).toEqual(['Series preview', 'before 1 Oct 2025', false, 'Not played yet']);
    expect(seriesFraming(2, '2025-10-01T18:00:00Z', 'inferred').eyebrow).toBe('Series result');
    expect(seriesFraming(0, null, 'none').going).toBe('to date');
    const awarded = seriesFraming(0, '2025-10-01T18:00:00Z', 'awarded');
    expect([awarded.eyebrow, awarded.played, awarded.emptyGames.title]).toEqual(['Series result', false, 'No games registered']);
  });
});

describe('standingsCaption (phase 6 QA)', () => {
  it('names the region, or says just "Standings" when none is known', () => {
    expect(standingsCaption('EU')).toBe('EU standings');
    expect(standingsCaption(null)).toBe('Standings');
  });
});

describe('eventSubtitle (Codex phase 6 r1)', () => {
  it('adds the regions, or keeps only the dates for a regionless event', () => {
    expect(eventSubtitle('4 Dec 2026', ['EU', 'NA'])).toBe('4 Dec 2026 · EU, NA');
    expect(eventSubtitle('4 Dec 2026', [])).toBe('4 Dec 2026');
  });

  it('a regionless caption still matches the J4 standings pattern', () => {
    expect(standingsCaption(null)).toMatch(/standings$/i);
  });
});
