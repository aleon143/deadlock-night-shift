// @vitest-environment node
import { describe, expect, it } from 'vitest';
import { latest, splitVisible } from '../src/lib/disclosure';

const range = (n: number) => Array.from({ length: n }, (_, i) => i + 1);

describe('splitVisible', () => {
  it('handles no items', () => {
    expect(splitVisible([], 6)).toEqual({ shown: [], rest: [] });
  });
  it('has no rest at exactly the visible count', () => {
    const { shown, rest } = splitVisible(range(6), 6);
    expect(shown).toHaveLength(6);
    expect(rest).toEqual([]);
  });
  it('folds one item away at visible + 1', () => {
    expect(splitVisible(range(7), 6)).toEqual({ shown: range(6), rest: [7] });
  });
  it('shows the first 6 of 82 and folds 76', () => {
    const { shown, rest } = splitVisible(range(82), 6);
    expect(shown).toEqual(range(6));
    expect(rest).toHaveLength(76);
    expect(rest[0]).toBe(7);
  });
});

describe('latest', () => {
  it('handles no items and short lists', () => {
    expect(latest([], 5)).toEqual([]);
    expect(latest(range(3), 5)).toEqual([1, 2, 3]);
    expect(latest(range(5), 5)).toEqual(range(5));
  });
  it('takes the last 5 of 6 and of 25, keeping order', () => {
    expect(latest(range(6), 5)).toEqual([2, 3, 4, 5, 6]);
    expect(latest(range(25), 5)).toEqual([21, 22, 23, 24, 25]);
  });
});
