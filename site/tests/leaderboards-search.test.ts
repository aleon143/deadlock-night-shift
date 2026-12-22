// @vitest-environment node
/**
 * The leaderboards island recomputes boards and records from the facts with the same rules as
 * the Python exporter (src/dlns/export/leaderboards.py): over the committed fixture's default
 * scope it must reproduce pages/leaderboards.json exactly. The search model must find entities
 * by name, alias and id in the fixture's search index.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { boardsFromRows, recordsFromRows, scopedRows, unrecordedNote, migrateStatQuery, offeredBoards } from '../src/lib/leaderboards-model';
import { buildSearch, entryHref } from '../src/lib/search-index';
import type { FactsPlayerMatch, PageLeaderboards, SearchIndex } from '../src/lib/contracts.gen';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
function must<T>(value: T | undefined): T {
  if (value === undefined) throw new Error('fixture value missing');
  return value;
}
const read = <T>(path: string): T => JSON.parse(readFileSync(DATA + path, 'utf-8')) as T;

const facts = read<FactsPlayerMatch>('facts/player_match.json');
const page = read<PageLeaderboards>('pages/leaderboards.json');
const events = facts.dimensions.events.map((e) => ({ event_id: e.event_id, name: e.name }));

describe('leaderboards model', () => {
  it('reproduces the exported boards for the default scope', () => {
    const boards = boardsFromRows(facts.rows, page.boards, page.players, page.min_games_default, page.top_n);
    expect(boards).toEqual(page.boards);
  });

  it('reproduces the exported records for the default scope', () => {
    const records = recordsFromRows(facts.rows, page.records, page.players, page.heroes, events, page.records_top_n, page.match_swings, page.match_comebacks);
    expect(records).toEqual(page.records);
  });

  it('ranks averages once the threshold is lowered, best first with shared ranks', () => {
    const boards = boardsFromRows(facts.rows, page.boards, page.players, 1, page.top_n);
    const kda = boards.find((b) => b.metric_id === 'kda')?.average;
    expect(kda?.entries.length).toBe(page.top_n);
    const values = kda?.entries.map((e) => e.value) ?? [];
    expect(values).toEqual([...values].sort((a, b) => b - a));
    kda?.entries.forEach((e, i) => {
      const prev = kda.entries[i - 1];
      expect(e.rank).toBe(prev && prev.value === e.value ? prev.rank : i + 1);
    });
  });

  it('flags low samples by the games behind each value, not all games (Codex phase 4 r1)', () => {
    const base = must(facts.rows[0]);
    // Ten games: damage recorded in one, and one abandon (excluded from per-minute rates).
    const rows = Array.from({ length: 10 }, (_, i) => ({
      ...base,
      account_id: 999_000_001,
      match_id: 900_000 + i,
      damage: i === 0 ? 12_000 : null,
      abandoned: (i === 9 ? 1 : 0) as 0 | 1,
    }));
    const boards = boardsFromRows(rows, page.boards, page.players, 10, page.top_n);
    const damage = must(boards.find((b) => b.metric_id === 'damage_per_min'));
    expect(damage.average?.entries[0]).toMatchObject({ games: 10, n: 1, low_sample: true });
    expect(damage.total?.entries[0]).toMatchObject({ games: 10, n: 1, low_sample: true });
    const souls = must(boards.find((b) => b.metric_id === 'souls_per_min'));
    expect(souls.average?.entries[0]).toMatchObject({ games: 10, n: 9, low_sample: true });
    const games = must(boards.find((b) => b.metric_id === 'games'));
    expect(games.total?.entries[0]).toMatchObject({ games: 10, n: 10, low_sample: false });
    const winRate = must(boards.find((b) => b.metric_id === 'win_rate'));
    expect(winRate.average?.entries[0]).toMatchObject({ games: 10, n: 10, low_sample: false });
  });

  it('filters records to the scope', () => {
    const event = must(events[0]);
    const rows = scopedRows(facts.rows, facts.dimensions, { event_id: event.event_id });
    const records = recordsFromRows(rows, page.records, page.players, page.heroes, events, 10, page.match_swings, page.match_comebacks);
    for (const record of records) for (const entry of record.entries) expect(entry.event).toEqual(event);
  });

  it('recomputes the biggest swing from match_swings for a scope (F18)', () => {
    const event = must(events[0]);
    const rows = scopedRows(facts.rows, facts.dimensions, { event_id: event.event_id });
    const swing = must(recordsFromRows(rows, page.records, page.players, page.heroes, events, 10, page.match_swings).find((r) => r.record_id === 'biggest_swing'));
    const values = new Map(page.match_swings.map((s) => [s.match_id, s.value]));
    const scopedMatches = [...new Set(rows.map((r) => r.match_id))];
    const expected = scopedMatches.filter((m) => values.has(m)).sort((a, b) => (values.get(b) ?? 0) - (values.get(a) ?? 0) || a - b);
    expect(swing.entries.map((e) => e.match_id)).toEqual(expected.slice(0, 10));
    for (const entry of swing.entries) expect(entry.value).toBe(values.get(entry.match_id));
    expect(swing.entries.every((e) => e.player === null && e.hero === null)).toBe(true);
    expect(swing.unrecorded).toBe(scopedMatches.length - expected.length);
    // Without match_swings every scoped match is unrecorded, never ranked as 0.
    const none = must(recordsFromRows(rows, page.records, page.players, page.heroes, events, 10).find((r) => r.record_id === 'biggest_swing'));
    expect(none.entries).toEqual([]);
    expect(none.unrecorded).toBe(scopedMatches.length);
  });

  it('recomputes the biggest comeback from match_comebacks for a scope, naming both teams', () => {
    const event = must(events[0]);
    const rows = scopedRows(facts.rows, facts.dimensions, { event_id: event.event_id });
    const comeback = must(
      recordsFromRows(rows, page.records, page.players, page.heroes, events, 10, page.match_swings, page.match_comebacks).find(
        (r) => r.record_id === 'biggest_comeback',
      ),
    );
    const byMatch = new Map(page.match_comebacks.map((c) => [c.match_id, c]));
    const scopedMatches = [...new Set(rows.map((r) => r.match_id))];
    const expected = scopedMatches
      .filter((m) => byMatch.has(m))
      .sort((a, b) => (byMatch.get(b)?.value ?? 0) - (byMatch.get(a)?.value ?? 0) || a - b);
    expect(comeback.entries.map((e) => e.match_id)).toEqual(expected.slice(0, 10));
    for (const entry of comeback.entries) {
      const c = must(byMatch.get(entry.match_id));
      expect(entry.value).toBe(c.value);
      expect(entry.teams).toEqual({ came_back: c.came_back, threw: c.threw });
    }
    expect(comeback.unrecorded).toBe(scopedMatches.length - expected.length);
    // Every other record has no teams.
    const others = recordsFromRows(rows, page.records, page.players, page.heroes, events, 10, page.match_swings, page.match_comebacks);
    for (const r of others) if (r.record_id !== 'biggest_comeback') expect(r.entries.every((e) => e.teams === null)).toBe(true);
    expect(unrecordedNote('biggest_comeback', 2)).toBe('2 matches without this stat are left out, not counted as 0');
  });
});

describe('search model', () => {
  const index = read<SearchIndex>('search/index.json');
  const search = buildSearch(index.entries);

  it('finds a team by a former name and says so', () => {
    const [hit] = search('melee creeps');
    expect(hit?.entry.kind).toBe('team');
    expect(hit?.entry.id).toBe('cloud9');
    expect(hit?.via).toBe('Melee Creeps');
    expect(hit?.href).toBe('/team/cloud9/');
  });

  it('finds a match by id and a player by account id prefix', () => {
    const match = must(index.entries.find((e) => e.kind === 'match'));
    expect(search(match.id)[0]?.entry).toEqual(match);
    const player = must(index.entries.find((e) => e.kind === 'player'));
    expect(search(player.id.slice(0, 6)).map((h) => h.entry.id)).toContain(player.id);
  });

  it('finds nothing for an empty or unknown query', () => {
    expect(search('   ')).toEqual([]);
    expect(search('zzzzqqq')).toEqual([]);
  });

  describe('punctuation-only handles and aliases (Codex phase 4 r1)', () => {
    const player = (id: string, name: string, aliases: string[] = []): SearchIndex['entries'][number] => ({
      kind: 'player',
      id,
      name,
      aliases,
      detail: null,
    });
    const entries = [
      player('101', '???'),
      player('102', '...'),
      player('103', 'Night Owl', ['-_-']),
      player('104', 'Owl Watcher'),
      ...index.entries,
    ];
    const punct = buildSearch(entries);

    it('finds a handle with no letters or digits by its exact text', () => {
      expect(punct('???').map((h) => h.entry.id)).toEqual(['101']);
      expect(punct(' ... ').map((h) => h.entry.id)).toEqual(['102']);
    });

    it('finds a player by a punctuation-only alias and names the alias', () => {
      const [hit] = punct('-_-');
      expect(hit?.entry.id).toBe('103');
      expect(hit?.via).toBe('-_-');
      expect(hit?.href).toBe('/player/103/');
    });

    it('lists exact matches before the limit cuts the fuzzy ones', () => {
      const many = buildSearch([
        ...Array.from({ length: 12 }, (_, i) => player(String(200 + i), `owl ${i}`)),
        player('300', 'OWL'),
      ]);
      const hits = many('owl', 3);
      expect(hits).toHaveLength(3);
      expect(hits[0]?.entry.id).toBe('300');
    });

    it('matches exact names case- and spacing-insensitively', () => {
      expect(punct('night   OWL')[0]?.entry.id).toBe('103');
    });
  });

  it('links each kind to its page', () => {
    expect(entryHref({ kind: 'hero', id: '50' })).toBe('/hero/50/');
    expect(entryHref({ kind: 'event', id: 'ns-week-03' })).toBe('/event/ns-week-03/');
  });
});

describe('unrecordedNote (P4-10)', () => {
  it('counts player performances for player records and matches for duration', () => {
    expect(unrecordedNote('damage', 12)).toBe('12 player performances without this stat are left out, not counted as 0');
    expect(unrecordedNote('damage', 1)).toBe('1 player performance without this stat is left out, not counted as 0');
    expect(unrecordedNote('duration', 2)).toBe('2 matches without this stat are left out, not counted as 0');
    expect(unrecordedNote('biggest_swing', 1)).toBe('1 match without this stat is left out, not counted as 0');
    expect(unrecordedNote('kills', 0)).toBeNull();
  });
});

describe('one Statistic menu (owner report 2026-12-21)', () => {
  const metrics = ['win_rate', 'kda'];
  const records = ['kills', 'biggest_comeback'];
  const migrate = (search: string) => migrateStatQuery(search, metrics, records);

  it('translates links from the separate Metric and Record menus', () => {
    expect(migrate('?record=biggest_comeback&event=ns-week-03')).toBe('?event=ns-week-03&stat=biggest_comeback');
    expect(migrate('?metric=kda&mode=average')).toBe('?mode=average&stat=kda');
    expect(migrate('?metric=kda&record=kills')).toBe('?stat=kills'); // a record link was about the record
    expect(migrate('?metric=kda&record=nope')).toBe('?stat=kda');
    expect(migrate('?metric=kda&stat=win_rate')).toBe('?stat=win_rate');
  });

  it('drops the removed Games board and leaves current links alone', () => {
    expect(migrate('?metric=games')).toBe('');
    expect(migrate('?stat=kda')).toBeNull();
    expect(migrate('')).toBeNull();
    expect(offeredBoards([{ metric_id: 'games' }, { metric_id: 'kda' }] as unknown as Parameters<typeof offeredBoards>[0]).map((b) => b.metric_id)).toEqual(['kda']);
  });
});
