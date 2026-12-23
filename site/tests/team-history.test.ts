import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { PageTeam, SeriesSummary } from '../src/lib/contracts.gen';
import { teamSeriesRows } from '../src/lib/team-history';

const team = JSON.parse(
  readFileSync(resolve(process.cwd(), 'tests/fixtures/data/pages/team/abrahams.json'), 'utf-8'),
) as PageTeam;
const [newest] = team.series;
if (!newest) throw new Error('fixture team has no series');
const at = (day: number, over: Partial<SeriesSummary> = {}): SeriesSummary => ({
  ...newest,
  series_id: `s${day}`,
  first_start_time: `2026-12-${String(day).padStart(2, '0')}T20:00:00Z`,
  ...over,
});

describe('teamSeriesRows', () => {
  it('scores each series from the team\'s point of view, whichever side it is listed on', () => {
    // Buff Enjoyers 1, Abrahams 2.
    expect(teamSeriesRows([newest], 'abrahams')[0]?.cells).toMatchObject({ result: { text: 'Won', sub: '2–1', outcome: 'won' }, opponent: { text: 'Buff Enjoyers' } });
    expect(teamSeriesRows([newest], 'buff-enjoyers')[0]?.cells).toMatchObject({ result: { text: 'Lost', sub: '1–2', outcome: 'lost' }, opponent: { text: 'Abrahams' } });
  });

  it('lists every series newest first, those without a date last', () => {
    const rows = teamSeriesRows([at(3), at(9), at(1), at(5), at(7), at(8), at(20, { first_start_time: null })], 'abrahams');
    expect(rows.map((r) => r.id)).toEqual(['s9', 's8', 's7', 's5', 's3', 's1', 's20']);
    expect(rows.at(-1)?.cells.date).toMatchObject({ text: 'No date', href: '/series/s20/' });
  });

  it('a series without a counted result is neither a win nor a loss', () => {
    const [row] = teamSeriesRows([at(2, { winner: null, result_source: 'none', status: 'unresolved' })], 'abrahams');
    expect(row?.cells.result).toEqual({ text: 'No result', sub: '2–1' });
  });

  it('an upcoming or running series says so instead of "No result"', () => {
    for (const [status, text] of [['scheduled', 'Scheduled'], ['in_progress', 'In progress']] as const) {
      const [row] = teamSeriesRows([at(2, { winner: null, result_source: 'none', status })], 'abrahams');
      expect(row?.cells.result).toEqual({ text });
    }
  });

  it('says an awarded series was awarded instead of a score that does not decide it', () => {
    const [row] = teamSeriesRows([at(2, { result_source: 'awarded', score: { team_a: 0, team_b: 0 } })], 'abrahams');
    expect(row?.cells.result).toEqual({ text: 'Won', sub: 'awarded', outcome: 'won' });
  });

  it('names the series MVP, and marks an estimated one', () => {
    const mvp = { player: { account_id: 7, name: 'Seven', name_source: 'steam' }, games: 2, match_mvps: 1, estimated: true } as unknown as SeriesSummary['mvp'];
    expect(teamSeriesRows([at(2, { mvp })], 'abrahams')[0]?.cells.mvp).toEqual({ text: 'Seven', href: '/player/7/', sub: 'est.' });
    expect(teamSeriesRows([at(2, { mvp: null })], 'abrahams')[0]?.cells.mvp).toBeNull();
  });

  it('links the series, and leaves out the stage label "Other"', () => {
    const [row] = teamSeriesRows([at(2, { stage: 'other' })], 'abrahams');
    expect(row?.cells.date).toMatchObject({ href: '/series/s2/' });
    expect(row?.cells.event).not.toHaveProperty('sub');
  });
});
