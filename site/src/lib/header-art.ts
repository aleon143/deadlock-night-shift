/**
 * Which hero's art dresses a page header. Pure choices only: the page passes a lookup, so this
 * file has no I/O. `headerArt` returns the raw accent; whoever draws it as a ring, bar or edge
 * lifts it first (hero-colour.ts).
 */
import type { PageHero } from './contracts.gen';

export interface HeaderArt {
  /** Site-relative path, resolved with `assetHref` by PageHeader. */
  background: string;
  accent: string | null;
  /** Site-relative card art (character, head and shoulders on the right); null when none is pinned. */
  card: string | null;
}

interface PickRow {
  hero: { hero_id: number };
  picks?: number;
  pick_rate?: { numerator: number };
}

/** The hero with the most picks; ties go to the lower hero id; null for no rows. */
export function mostPickedHero(picks: readonly PickRow[]): number | null {
  let best: { id: number; count: number } | null = null;
  for (const row of picks) {
    const count = row.picks ?? row.pick_rate?.numerator ?? 0;
    const id = row.hero.hero_id;
    if (best === null || count > best.count || (count === best.count && id < best.id)) best = { id, count };
  }
  return best?.id ?? null;
}

/** Header art for a hero; null when there is no hero or it has no pinned background. */
export function headerArt(heroId: number | null, hero: (id: number) => PageHero | null): HeaderArt | null {
  if (heroId === null) return null;
  const art = hero(heroId)?.art;
  if (!art?.background) return null;
  return { background: art.background, accent: art.accent, card: art.card ?? null };
}

interface SideRows {
  won: boolean;
  players: readonly { hero: { hero_id: number }; kills: number }[];
}

/** The hero of the winning side's player with the most kills (ties to the lower hero id); null without a winner or players. */
export function winnerTopKillerHero(sides: readonly SideRows[]): number | null {
  const winner = sides.find((s) => s.won);
  if (!winner) return null;
  return mostPickedHero(winner.players.map((p) => ({ hero: p.hero, picks: p.kills })));
}
