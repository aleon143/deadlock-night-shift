/**
 * Layout of a match's draft strip (SLMN.GG bans and picks): one row per team, in draft order.
 * Ordered drafts keep the step order and number each step; unordered ones show each team's bans
 * and then its picks, with no numbers. Headless: the component only renders it.
 */
import type { HeroRef, PageMatch, Side } from './contracts.gen';

type Draft = NonNullable<PageMatch['draft']>;
type Entry = Draft['entries'][number];

export interface DraftStep {
  key: string;
  kind: 'ban' | 'pick';
  /** Step number, only for ordered drafts. */
  order: number | null;
  hero: HeroRef;
  /** Accessible name: never relies on colour for the ban/pick meaning. */
  label: string;
}

export interface DraftRow {
  side: Side;
  teamName: string;
  steps: DraftStep[];
}

export interface DraftStripModel {
  ordered: boolean;
  rows: DraftRow[];
}

const SIDE_NAME: Record<Side, string> = { amber: 'Amber', sapphire: 'Sapphire' };
const KIND_RANK = { ban: 0, pick: 1 } as const;

export function buildDraftStrip(draft: Draft | null, teamNames: Record<Side, string | null>): DraftStripModel | null {
  if (draft === null) return null;
  const sorted = [...draft.entries].sort((a, b) =>
    draft.ordered
      ? (a.order ?? Number.MAX_SAFE_INTEGER) - (b.order ?? Number.MAX_SAFE_INTEGER) || a.hero.hero_id - b.hero.hero_id
      : KIND_RANK[a.kind] - KIND_RANK[b.kind] || a.hero.hero_id - b.hero.hero_id,
  );
  const step = (e: Entry, i: number): DraftStep => ({
    key: `${e.side}-${e.kind}-${e.hero.hero_id}-${i}`,
    kind: e.kind,
    order: draft.ordered ? e.order : null,
    hero: e.hero,
    label: `${draft.ordered && e.order !== null ? `${e.order}. ` : ''}${e.kind === 'ban' ? 'Banned' : 'Picked'}: ${e.hero.name}`,
  });
  const rows: DraftRow[] = [];
  for (const side of ['amber', 'sapphire'] as const) {
    const mine = sorted.filter((e) => e.side === side);
    if (mine.length === 0) continue;
    rows.push({ side, teamName: teamNames[side] ?? `${SIDE_NAME[side]} side`, steps: mine.map(step) });
  }
  if (draft.ordered) {
    // The team that acted first leads.
    const first = (r: DraftRow) => r.steps[0]?.order ?? Number.MAX_SAFE_INTEGER;
    rows.sort((a, b) => first(a) - first(b));
  }
  return { ordered: draft.ordered, rows };
}
