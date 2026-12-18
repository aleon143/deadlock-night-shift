// @vitest-environment node
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { FactsPlayerMatch, FactsTeamMatch, PagePlayer, PageTeam, ScopeDimensions } from '../src/lib/contracts.gen';
import type { RichCell } from '../src/lib/table-types';
import { UNKNOWN_PATCH_LABEL, groupByPatch, playerPatchRows, teamPatchRows } from '../src/lib/patch-trends';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
const read = <T>(path: string): T => JSON.parse(readFileSync(DATA + path, 'utf-8')) as T;
const playerFacts = read<FactsPlayerMatch>('facts/player_match.json');
const teamFacts = read<FactsTeamMatch>('facts/team_match.json');

const patches: ScopeDimensions['patches'] = [
  { patch_id: 'p-new', label: 'New', effective_utc: '2026-02-01T00:00:00Z' },
  { patch_id: 'p-old', label: 'Old', effective_utc: '2025-01-01T00:00:00Z' },
  { patch_id: 'p-mid', label: 'Mid', effective_utc: '2025-06-01T00:00:00Z' },
];

function must<T>(value: T | undefined): T {
  if (value === undefined) throw new Error('missing fixture value');
  return value;
}

describe('groupByPatch', () => {
  it('orders known patches oldest first, skips empty ones, puts unknown last', () => {
    const rows = [{ patch_id: null }, { patch_id: 'p-new' }, { patch_id: 'p-old' }, { patch_id: 'p-new' }];
    const groups = groupByPatch(rows, patches);
    expect(groups.map((g) => [g.patchId, g.label, g.rows.length])).toEqual([
      ['p-old', 'Old', 1],
      ['p-new', 'New', 2],
      [null, UNKNOWN_PATCH_LABEL, 1],
    ]);
  });

  it('lists a patch missing from the dimensions by id, before unknown', () => {
    const groups = groupByPatch([{ patch_id: null }, { patch_id: 'p-x' }, { patch_id: 'p-mid' }], patches);
    expect(groups.map((g) => g.label)).toEqual(['Mid', 'p-x', UNKNOWN_PATCH_LABEL]);
  });

  it('is empty without rows', () => {
    expect(groupByPatch([], patches)).toEqual([]);
  });
});

const text = (cell: unknown): string => (cell as RichCell).text;

describe('player and team "By patch" rows from the fixture', () => {
  it('player rows sum to the player page record and carry intervals and low-sample flags', () => {
    for (const file of readdirSync(`${DATA}pages/player`)) {
      const page = read<PagePlayer>(`pages/player/${file}`);
      const rows = playerPatchRows(playerFacts.rows, playerFacts.dimensions, page.player.account_id);
      expect(rows.reduce((n, r) => n + (r.cells.games as number), 0)).toBe(page.record.games);
      for (const r of rows) {
        expect(r.lowSample).toBe((r.cells.games as number) < 10);
        expect(text(r.cells.win_rate)).toMatch(/%$/);
      }
    }
  });

  it('team rows count eligible games only and sum to the team page record', () => {
    for (const file of readdirSync(`${DATA}pages/team`)) {
      const page = read<PageTeam>(`pages/team/${file}`);
      const rows = teamPatchRows(teamFacts.rows, teamFacts.dimensions, page.team.team_id);
      expect(rows.reduce((n, r) => n + (r.cells.games as number), 0)).toBe(page.record.games);
    }
  });

  it('labels rows with the patch label and splits by patch', () => {
    const shift = playerFacts.rows.find((r) => r.event_id === 'shift06-apac') as FactsPlayerMatch['rows'][number];
    const week = playerFacts.rows.find((r) => r.event_id === 'ns-week-03') as FactsPlayerMatch['rows'][number];
    expect(shift.patch_id).not.toBe(week.patch_id);
    const rows = playerPatchRows(playerFacts.rows, playerFacts.dimensions, shift.account_id);
    const labels = new Map(playerFacts.dimensions.patches.map((p) => [p.patch_id, p.label]));
    expect(text(must(rows.at(-1)).cells.patch)).toBe(labels.get(shift.patch_id as string));
  });

  it('an unknown-patch row comes last', () => {
    const first = must(playerFacts.rows[0]);
    const base = playerFacts.rows.filter((r) => r.account_id === first.account_id);
    const withUnknown = [...base, { ...first, match_id: 1, patch_id: null }];
    const rows = playerPatchRows(withUnknown, playerFacts.dimensions, first.account_id);
    const last = must(rows.at(-1));
    expect(last.id).toBe('unknown');
    expect(text(last.cells.patch)).toBe(UNKNOWN_PATCH_LABEL);
    expect(last.cells.games).toBe(1);
  });
});

describe('souls/min sample (abandons leave per-minute stats, §11)', () => {
  // Hand-computed: 10 games on one patch, one abandoned. Games column = 10 (row not low sample);
  // souls/min uses the 9 completed games: Σ net_worth 9 × 30,000 over Σ 9 × 1,800 s = 1,000/min.
  const first = must(playerFacts.rows[0]);
  const make = (i: number, abandoned: 0 | 1) => ({
    ...first,
    match_id: 900_000 + i,
    patch_id: 'p-old',
    net_worth: abandoned ? 5_000 : 30_000,
    duration_s: 1_800,
    abandoned,
  });

  it('shows the souls/min n and flags it low-sample on its own n', () => {
    const rows = Array.from({ length: 10 }, (_, i) => make(i, i === 0 ? 1 : 0));
    const [row] = playerPatchRows(rows, { ...playerFacts.dimensions, patches }, first.account_id);
    const r = must(row);
    expect(r.cells.games).toBe(10);
    expect(r.lowSample).toBe(false);
    const spm = r.cells.spm as RichCell;
    expect(spm.text).toBe('1,000');
    expect(spm.sub).toBe('9 games · low sample');
  });

  it('shows the n without a flag when it matches the games column', () => {
    const rows = Array.from({ length: 10 }, (_, i) => make(i, 0));
    const [row] = playerPatchRows(rows, { ...playerFacts.dimensions, patches }, first.account_id);
    expect((must(row).cells.spm as RichCell).sub).toBe('10 games');
  });
});
