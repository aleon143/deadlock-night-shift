import { describe, expect, it } from 'vitest';
import { shortTick, thinTicks } from '../src/lib/chart';

const labels = Array.from({ length: 25 }, (_, i) => `p${i}`);

describe('thinTicks', () => {
  it('keeps every label when they fit', () => {
    expect(thinTicks(labels.slice(0, 5), 1100)).toEqual(labels.slice(0, 5));
  });
  it('prints at most one label per 110 px, evenly spaced from the first', () => {
    const shown = thinTicks(labels, 1100); // fits 10 → step 3
    expect(shown.length).toBeLessThanOrEqual(10);
    expect(shown).toEqual(['p0', 'p3', 'p6', 'p9', 'p12', 'p15', 'p18', 'p21', 'p24']);
  });
  it('still prints the first label on a very narrow chart', () => {
    expect(thinTicks(labels, 50)).toEqual(['p0']);
  });
  it('handles no labels', () => {
    expect(thinTicks([], 600)).toEqual([]);
  });
});

describe('shortTick', () => {
  it('drops a trailing "Update"', () => {
    expect(shortTick('07-29-2025 Update')).toBe('07-29-2025');
  });
  it('cuts long names with an ellipsis', () => {
    expect(shortTick("Shh... This Won't Hurt a Bit")).toBe('Shh... This…');
    expect(shortTick('Minor Update - 11-30-2025').length).toBeLessThanOrEqual(12);
  });
  it('keeps short labels as they are', () => {
    expect(shortTick('Week 3')).toBe('Week 3');
  });
});
