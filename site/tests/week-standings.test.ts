import { describe, expect, it } from 'vitest';
import type { PageHome } from '../src/lib/contracts.gen';
import { weekStandingsBlocks } from '../src/lib/week-standings';

type WeekEvent = PageHome['current_events'][number];

const team = (id: string) => ({ team_id: id, name: `Team ${id}` });
const row = (id: string, rank: number) => ({
  rank,
  team: team(id),
  series_wins: 1,
  series_losses: 0,
  game_wins: 2,
  game_losses: 0,
  game_diff: 2,
});
const event = (id: string, name: string, regions: (string | null)[]): WeekEvent =>
  ({
    event: { event_id: id, name },
    standings: regions.map((region, i) => ({ region, rows: [row(`${id}-${i}`, 1)] })),
  }) as WeekEvent;

describe('weekStandingsBlocks', () => {
  it('keeps every event of the week, in export order, with distinct ids', () => {
    const blocks = weekStandingsBlocks([event('b', 'Week B', ['APAC']), event('a', 'Week A', ['EU', 'NA'])]);
    expect(blocks.map((b) => b.name)).toEqual(['Week B', 'Week A']);
    expect(blocks.map((b) => b.path)).toEqual(['event/b/', 'event/a/']);
    expect(blocks[1]?.tables.map((t) => t.caption)).toEqual(['EU standings', 'NA standings']);
    const ids = blocks.flatMap((b) => [b.headingId, ...b.tables.map((t) => t.id)]);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('keeps an event without standings as a block with no tables', () => {
    const blocks = weekStandingsBlocks([event('a', 'Week A', [])]);
    expect(blocks).toHaveLength(1);
    expect(blocks[0]?.tables).toEqual([]);
  });

  it('labels a regionless group "Standings"', () => {
    expect(weekStandingsBlocks([event('a', 'Week A', [null])])[0]?.tables[0]).toMatchObject({ id: 'standings-a-all', caption: 'Standings' });
  });

  it('returns no blocks when the week has no events', () => {
    expect(weekStandingsBlocks([])).toEqual([]);
  });
});
