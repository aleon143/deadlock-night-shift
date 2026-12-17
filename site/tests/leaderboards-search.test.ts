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
import { boardsFromRows, recordsFromRows, scopedRows } from '../src/components/leaderboards-model';
import { buildSearch, entryHref } from '../src/components/search-index';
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
    const records = recordsFromRows(facts.rows, page.records, page.players, page.heroes, events, page.records_top_n);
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

  it('filters records to the scope', () => {
    const event = must(events[0]);
    const rows = scopedRows(facts.rows, facts.dimensions, { event_id: event.event_id });
    const records = recordsFromRows(rows, page.records, page.players, page.heroes, events, 10);
    for (const record of records) for (const entry of record.entries) expect(entry.event).toEqual(event);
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

  it('links each kind to its page', () => {
    expect(entryHref({ kind: 'hero', id: '50' })).toBe('/hero/50/');
    expect(entryHref({ kind: 'event', id: 'ns-week-03' })).toBe('/event/ns-week-03/');
  });
});
