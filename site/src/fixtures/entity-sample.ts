/** Sample payload slices for the gallery's entity-page components (contract types). */
import type { PageEvent, GameSummary, PagePlayer, PageTeam, ScopeDimensions, SeriesSummary } from '../lib/contracts.gen';
import { formPoints, type PlayerListRow } from '../lib/entity-tables';
import { kda, rate } from '../lib/metrics';
import type { TableRow } from '../lib/table-types';

const dimensions: ScopeDimensions = {
  events: [
    { event_id: 'ns-week-03', name: 'Night Shift #03', kind: 'week', regions: ['EU', 'NA'], start_date: '2025-08-27', order: 0 },
    { event_id: 'ns-week-04', name: 'Night Shift #04', kind: 'week', regions: ['EU', 'NA'], start_date: '2025-09-03', order: 1 },
    { event_id: 'shift06-apac', name: 'Night Shift #06 APAC', kind: 'shift', regions: ['APAC'], start_date: '2026-12-11', order: 2 },
  ],
  regions: ['APAC', 'EU', 'NA'],
  stages: ['group_stage', 'finals'],
  patches: [],
};

const focus = { team_id: 'team-focus', name: 'Team Focus', logo: null };
const auskr = { team_id: 'auskr', name: 'AUSKR', logo: 'data/teams/auskr/logo.webp' };

const series: SeriesSummary[] = [
  {
    series_id: 'sample-final',
    event: { event_id: 'shift06-apac', name: 'Night Shift #06 APAC' },
    region: 'APAC',
    stage: 'finals',
    format: 'bo3',
    status: 'completed',
    team_a: auskr,
    team_b: focus,
    score: { team_a: 1, team_b: 2 },
    winner: focus,
    result_source: 'inferred',
    mvp: null,
    first_start_time: '2026-12-11T10:31:37Z',
    games: [
      { game_key: 'g1', game_number: 1, match_id: 152324662, status: 'eligible', winning_side: 'sapphire', winner: focus, duration_s: 2591 },
      { game_key: 'g2', game_number: 2, match_id: 152343093, status: 'eligible', winning_side: 'amber', winner: auskr, duration_s: 1984 },
      { game_key: 'g3', game_number: 3, match_id: 39915107, status: 'eligible_no_sides', winning_side: 'amber', winner: null, duration_s: 2210 },
    ],
  },
  {
    series_id: 'sample-groups',
    event: { event_id: 'ns-week-04', name: 'Night Shift #04' },
    region: null,
    stage: 'group_stage',
    format: 'bo3',
    status: 'in_progress',
    team_a: focus,
    team_b: auskr,
    score: { team_a: 1, team_b: 0 },
    winner: null,
    result_source: 'none',
    mvp: null,
    first_start_time: null,
    games: [
      { game_key: 'g1', game_number: 1, match_id: 152324662, status: 'eligible', winning_side: 'amber', winner: focus, duration_s: 2400 },
      { game_key: 'g2', game_number: 2, match_id: null, status: 'forfeit', winning_side: null, winner: null, duration_s: null },
      { game_key: 'g3', game_number: 3, match_id: null, status: 'pending_api', winning_side: null, winner: null, duration_s: null },
    ],
  },
  {
    series_id: 'sample-awarded',
    event: { event_id: 'ns-week-04', name: 'Night Shift #04' },
    region: null,
    stage: 'group_stage',
    format: 'bo3',
    status: 'completed',
    team_a: focus,
    team_b: auskr,
    score: { team_a: 0, team_b: 0 },
    winner: focus,
    result_source: 'awarded',
    mvp: null,
    first_start_time: null,
    games: [],
  },
  {
    series_id: 'sample-no-result',
    event: { event_id: 'ns-week-04', name: 'Night Shift #04' },
    region: null,
    stage: 'group_stage',
    format: 'bo3',
    status: 'completed',
    team_a: auskr,
    team_b: focus,
    score: { team_a: 1, team_b: 1 },
    winner: null,
    result_source: 'none',
    mvp: null,
    first_start_time: null,
    games: [],
  },
];

export const gallerySeries = { dimensions, series };

/** A Series strip with every case: a won game, the current game, a forfeit and a pending one.
 *  Match ids are null except the current game, so the gallery links nowhere it can't reach. */
export const galleryStrip: GameSummary[] = [
  { game_key: 'sample-strip-g1', game_number: 1, match_id: null, status: 'eligible', winning_side: 'sapphire', winner: focus, duration_s: 2591 },
  { game_key: 'sample-strip-g2', game_number: 2, match_id: 152324662, status: 'eligible', winning_side: 'amber', winner: auskr, duration_s: 2037 },
  { game_key: 'sample-strip-g3', game_number: 3, match_id: null, status: 'forfeit', winning_side: null, winner: null, duration_s: null },
  { game_key: 'sample-strip-g4', game_number: 4, match_id: null, status: 'pending_api', winning_side: null, winner: null, duration_s: null },
];

const combat = (kills: number, deaths: number, assists: number) => kda([{ kills, deaths, assists }]);

export const galleryPlayers: PlayerListRow[] = [
  { player: { account_id: 1, name: 'Vesper', name_source: 'curated' }, current_team: focus, games: 14, wins: 9, win_rate: rate(9, 14), kda: combat(98, 41, 120), souls_per_min: { value: 1210.4, n: 14 }, damage_per_min: { value: 1580.2, n: 13 }, low_sample: false },
  { player: { account_id: 2, name: 'Kestrel', name_source: 'curated' }, current_team: auskr, games: 6, wins: 2, win_rate: rate(2, 6), kda: combat(30, 28, 44), souls_per_min: { value: 1040, n: 6 }, damage_per_min: { value: null, n: 0, unavailable_reason: 'not_recorded' }, low_sample: true },
  { player: { account_id: 3, name: '76561198000000003', name_source: 'account_id' }, current_team: null, games: 3, wins: 0, win_rate: rate(0, 3), kda: combat(4, 19, 9), souls_per_min: { value: 880, n: 3 }, damage_per_min: { value: 905, n: 3 }, low_sample: true },
];

export const galleryForm = formPoints([
  { event: { event_id: 'ns-week-03', name: 'Night Shift #03' }, games: 6, win_rate: rate(4, 6), kda: { value: 3.1, n: 6 } },
  { event: { event_id: 'ns-week-04', name: 'Week 4' }, games: 12, win_rate: rate(5, 12), kda: { value: 2.4, n: 12 } },
  { event: { event_id: 'shift06-apac', name: '#06 APAC' }, games: 0, win_rate: rate(0, 0), kda: { value: null, n: 0, unavailable_reason: 'no_games' } },
]);

const hero = (hero_id: number, name: string) => ({ hero_id, name, portrait: null });

export const galleryHistory: PagePlayer['match_history'] = [
  { match_id: 152324662, start_time: '2026-12-11T10:31:37Z', event: { event_id: 'shift06-apac', name: 'Night Shift #06 APAC' }, team: focus, opponent: auskr, side: 'sapphire', hero: hero(1, 'Infernus'), won: true, kills: 12, deaths: 3, assists: 11, net_worth: 48210, duration_s: 2591 },
  { match_id: 152343093, start_time: '2025-09-03T19:02:00Z', event: { event_id: 'ns-week-04', name: 'Night Shift #04' }, team: focus, opponent: auskr, side: 'amber', hero: hero(2, 'Seven'), won: false, kills: 4, deaths: 8, assists: 6, net_worth: 30120, duration_s: 1984 },
  { match_id: 39915107, start_time: '2025-08-27T19:40:00Z', event: { event_id: 'ns-week-03', name: 'Night Shift #03' }, team: null, opponent: null, side: 'amber', hero: hero(1, 'Infernus'), won: true, kills: 9, deaths: 2, assists: 14, net_worth: 41000, duration_s: 2210 },
];

export const galleryRoster: PageTeam['roster_history'] = [
  { player: { account_id: 1, name: 'Vesper', name_source: 'curated' }, first_start: '2025-08-27T19:40:00Z', last_start: '2026-12-11T10:31:37Z', games: 14 },
  { player: { account_id: 2, name: 'Kestrel', name_source: 'curated' }, first_start: '2025-09-03T19:02:00Z', last_start: '2026-12-11T10:31:37Z', games: 6 },
  { player: { account_id: 3, name: 'Ash', name_source: 'curated' }, first_start: '2025-08-27T19:40:00Z', last_start: '2025-09-03T19:02:00Z', games: 3 },
];

/** Ten sample series: the cases above cloned with distinct ids (the gallery shows the originals too), newest first. */
export const galleryLongSeries: SeriesSummary[] = Array.from({ length: 10 }, (_, i) => ({
  ...series[i % series.length],
  series_id: `sample-series-${String(i + 1).padStart(2, '0')}`,
})) as SeriesSummary[];

/** Eight sample "By patch" rows, oldest first, the last one the unknown patch. */
export const galleryPatchRows: TableRow[] = Array.from({ length: 8 }, (_, i) => {
  const unknown = i === 7;
  const games = 12 + i;
  return {
    id: unknown ? 'unknown' : `sample-patch-${i + 1}`,
    cells: {
      patch: { text: unknown ? 'Unknown patch' : `Sample patch ${i + 1}`, sort: i },
      games,
      win_rate: 0.4 + i * 0.03,
      kda: 2 + i * 0.1,
      spm: 900 + i * 10,
    },
  };
});

/** Event recap with every case: decided with an estimated MVP, awarded without one, undecided. */
export const galleryRecap: PageEvent['recap'] = {
  regions: [
    {
      region: 'APAC',
      final: { series_id: 'sample-final', winner: focus, loser: auskr, score: { winner: 2, loser: 1 } },
      mvp: {
        player: { account_id: 1, name: 'Vesper', name_source: 'curated' },
        team: focus,
        match_mvps: 2,
        games: 3,
        estimated: true,
        heroes: [hero(1, 'Infernus'), hero(2, 'Seven')],
        kills: 31,
        deaths: 9,
        assists: 40,
      },
    },
    { region: 'EU', final: { series_id: 'sample-awarded', winner: auskr, loser: focus, score: null }, mvp: null },
    { region: 'NA', final: null, mvp: null },
  ],
  biggest_comeback: { match_id: 152324662, chance: 6, team: focus, opponent: auskr },
  best_games: [{ record_id: 'kills', value: 18, tied: 1, match_id: 152324662, player: { account_id: 2, name: 'Kestrel', name_source: 'curated' }, hero: hero(1, 'Infernus') }],
};
