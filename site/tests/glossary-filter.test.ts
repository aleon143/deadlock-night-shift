import { describe, expect, it } from 'vitest';
import { isRatingTerm } from '../src/lib/glossary-filter';

describe('isRatingTerm', () => {
  it('flags the Elo entry', () => {
    expect(isRatingTerm({ term: 'Team rating (Elo)', id: 'elo' })).toBe(true);
    expect(isRatingTerm({ term: 'Elo' })).toBe(true);
    expect(isRatingTerm({ term: 'Team rating' })).toBe(true);
  });
  it('keeps unrelated terms', () => {
    expect(isRatingTerm({ term: 'KDA', id: 'kda' })).toBe(false);
    expect(isRatingTerm({ term: 'Win rate', id: 'win_rate' })).toBe(false);
    expect(isRatingTerm({ term: 'Pick rate' })).toBe(false);
  });
});
