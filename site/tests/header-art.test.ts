import { describe, expect, it } from 'vitest';
import type { PageHero } from '../src/lib/contracts.gen';
import { headerArt, mostPickedHero, winnerTopKillerHero } from '../src/lib/header-art';

const hero = (background: string | null, accent: string | null, card: string | null = null) => ({ art: { card, background, accent } }) as unknown as PageHero;

describe('mostPickedHero', () => {
  it('is null for no rows', () => {
    expect(mostPickedHero([])).toBeNull();
  });

  it('takes the highest picks, ties to the lower hero id', () => {
    expect(mostPickedHero([{ hero: { hero_id: 7 }, picks: 3 }, { hero: { hero_id: 2 }, picks: 5 }])).toBe(2);
    expect(mostPickedHero([{ hero: { hero_id: 7 }, picks: 5 }, { hero: { hero_id: 2 }, picks: 5 }])).toBe(2);
  });

  it('reads pick_rate.numerator when picks is absent', () => {
    expect(
      mostPickedHero([
        { hero: { hero_id: 1 }, pick_rate: { numerator: 2 } },
        { hero: { hero_id: 9 }, pick_rate: { numerator: 4 } },
      ]),
    ).toBe(9);
  });
});

describe('headerArt', () => {
  it('is null without a hero or a background', () => {
    expect(headerArt(null, () => hero('x', null))).toBeNull();
    expect(headerArt(4, () => hero(null, '#fff000'))).toBeNull();
    expect(headerArt(4, () => null)).toBeNull();
  });

  it('returns the raw background path and unlifted accent', () => {
    const lookup = (id: number) => (id === 1 ? hero('data/heroes/1/background.webp', '#C93C26') : null);
    expect(headerArt(1, lookup)).toEqual({ background: 'data/heroes/1/background.webp', accent: '#C93C26', card: null });
  });

  it('carries the card art when pinned and null when not', () => {
    const withCard = hero('data/heroes/1/background.webp', null, 'data/heroes/1/card.webp');
    expect(headerArt(1, () => withCard)?.card).toBe('data/heroes/1/card.webp');
    expect(headerArt(1, () => hero('data/heroes/1/background.webp', null))?.card).toBeNull();
  });

  it('is null without a background even when a card is pinned', () => {
    expect(headerArt(1, () => hero(null, null, 'data/heroes/1/card.webp'))).toBeNull();
  });
});

describe('winnerTopKillerHero', () => {
  const player = (hero_id: number, kills: number) => ({ hero: { hero_id }, kills });
  it('takes the winning side player with the most kills, ties to the lower hero id', () => {
    const sides = [
      { won: false, players: [player(1, 30)] },
      { won: true, players: [player(9, 5), player(4, 8), player(6, 8)] },
    ];
    expect(winnerTopKillerHero(sides)).toBe(4);
  });
  it('is null without a winner or players', () => {
    expect(winnerTopKillerHero([{ won: false, players: [player(1, 3)] }])).toBeNull();
    expect(winnerTopKillerHero([{ won: true, players: [] }])).toBeNull();
    expect(winnerTopKillerHero([])).toBeNull();
  });
});
