/**
 * "By patch" tables on player and team pages (phase 5, per-patch trends): the facts rows of one
 * player or team grouped by `patch_id`, each group summarized with `metrics.ts`. Known patches
 * come oldest first (by `effective_utc`); rows of unknown patch (`patch_id: null`, a match older
 * than every known patch) form their own row, last. Only patches with games are listed.
 */
import type { PatchId, ScopeDimensions } from './contracts.gen';
import { rateCell, statCell } from './entity-tables';
import {
  LOW_SAMPLE_GAMES,
  isLowSample,
  summarizePlayerRows,
  summarizeTeamRows,
  type PlayerMatchRow,
  type TeamMatchRow,
} from './metrics';
import { filterFacts, resolveScope } from './scope';
import type { Column, TableRow } from './table-types';

/** Label of the unknown-patch row. */
export const UNKNOWN_PATCH_LABEL = 'Unknown patch';

export interface PatchGroup<Row> {
  patchId: PatchId | null;
  label: string;
  rows: Row[];
}

/** Rows grouped by patch: known patches oldest first, then the unknown patch. Empty groups are left out. */
export function groupByPatch<Row extends { patch_id: PatchId | null }>(
  rows: readonly Row[],
  patches: ScopeDimensions['patches'],
): PatchGroup<Row>[] {
  const ordered = [...patches].sort(
    (a, b) => a.effective_utc.localeCompare(b.effective_utc) || a.patch_id.localeCompare(b.patch_id),
  );
  const byPatch = new Map<PatchId | null, Row[]>();
  for (const row of rows) {
    const group = byPatch.get(row.patch_id);
    if (group) group.push(row);
    else byPatch.set(row.patch_id, [row]);
  }
  const groups: PatchGroup<Row>[] = [];
  const known = new Set<PatchId>();
  for (const patch of ordered) {
    known.add(patch.patch_id);
    const group = byPatch.get(patch.patch_id);
    if (group) groups.push({ patchId: patch.patch_id, label: patch.label, rows: group });
  }
  // A patch id missing from the dimensions cannot be dated; it is listed by id before "unknown".
  for (const [patchId, group] of byPatch) {
    if (patchId !== null && !known.has(patchId)) groups.push({ patchId, label: patchId, rows: group });
  }
  const unknown = byPatch.get(null);
  if (unknown) groups.push({ patchId: null, label: UNKNOWN_PATCH_LABEL, rows: unknown });
  return groups;
}

export const PATCH_TREND_COLUMNS: Column[] = [
  { key: 'patch', label: 'Patch', sortable: true },
  { key: 'games', label: 'Games', kind: 'int', sortable: true },
  { key: 'win_rate', label: 'Win rate', title: 'Win rate (with 95% Wilson interval)', kind: 'pct', sortable: true },
  { key: 'kda', label: 'KDA', title: 'Kills plus assists per death', kind: 'dec2', sortable: true },
  {
    key: 'spm',
    label: 'Souls/min',
    title: 'Souls per minute (games it uses; abandoned games are left out)',
    kind: 'int',
    sortable: true,
  },
];

interface TrendSummary {
  games: number;
  win_rate: Parameters<typeof rateCell>[0];
  kda: Parameters<typeof statCell>[0];
  souls_per_min: Parameters<typeof statCell>[0];
  low_sample: boolean;
}

/**
 * Souls/min with its own sample. Abandoned games (and games without the stat) count in the
 * Games column but leave per-minute stats (§11), so the cell always shows the games it uses and
 * is flagged low sample on that n when it differs from the row's games (the row flag covers the
 * equal case).
 */
function soulsPerMinCell(stat: TrendSummary['souls_per_min'], games: number): ReturnType<typeof statCell> {
  const cell = statCell(stat, 0);
  if (stat.value === null) return cell;
  const n = `${stat.n} ${stat.n === 1 ? 'game' : 'games'}`;
  const flagged = stat.n !== games && isLowSample(stat.n, LOW_SAMPLE_GAMES);
  return { ...cell, sub: flagged ? `${n} · low sample` : n };
}

function trendRows<Row extends { patch_id: PatchId | null }>(
  groups: PatchGroup<Row>[],
  summarize: (rows: Row[]) => TrendSummary,
): TableRow[] {
  return groups.map((group, index) => {
    const s = summarize(group.rows);
    return {
      id: group.patchId ?? 'unknown',
      lowSample: s.low_sample,
      cells: {
        // Sorting by patch keeps the chronological order (unknown last).
        patch: { text: group.label, sort: index },
        games: s.games,
        win_rate: rateCell(s.win_rate),
        kda: statCell(s.kda, 2),
        spm: soulsPerMinCell(s.souls_per_min, s.games),
      },
    };
  });
}

/**
 * One row per patch for a player: every counted game (eligible and eligible_no_sides), the
 * default scope of the player page.
 */
export function playerPatchRows(
  rows: readonly PlayerMatchRow[],
  dimensions: ScopeDimensions,
  accountId: number,
): TableRow[] {
  const own = filterFacts(rows, resolveScope({}, dimensions), 'player_hero').filter((r) => r.account_id === accountId);
  return trendRows(groupByPatch(own, dimensions.patches), (group) => summarizePlayerRows(group));
}

/** One row per patch for a team: its `eligible` games, the default scope of the team page. */
export function teamPatchRows(rows: readonly TeamMatchRow[], dimensions: ScopeDimensions, teamId: string): TableRow[] {
  const own = filterFacts(rows, resolveScope({}, dimensions), 'team').filter((r) => r.team_id === teamId);
  return trendRows(groupByPatch(own, dimensions.patches), (group) => summarizeTeamRows(group));
}
