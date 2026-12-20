import { describe, expect, it } from 'vitest';
import { shortTick, shortTicks, thinTicks } from '../src/lib/chart';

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
  it('uses the usable plotting width, not the full width (narrow chart)', () => {
    // width 268 - 60 margins = 208; step = 208 / 2.4 = 86.7 < 95, so only one label fits.
    expect(thinTicks(['a', 'b'], 268, 95)).toEqual(['a']);
    expect(thinTicks(['a', 'b'], 400, 95)).toEqual(['a', 'b']);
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
  it('uses the date in a dated update name', () => {
    expect(shortTick('Minor Update - 11-30-2025')).toBe('11-30-2025');
    expect(shortTick('Major update 01-22-2026 (notes not in the feed)')).toBe('01-22-2026');
  });
  it('keeps short labels as they are', () => {
    expect(shortTick('Week 3')).toBe('Week 3');
  });
});

describe('shortTicks', () => {
  it('gives distinct labels to two minor updates', () => {
    const m = shortTicks(['Minor Update - 11-04-2025', 'Minor Update - 11-30-2025']);
    expect(m.get('Minor Update - 11-04-2025')).toBe('11-04-2025');
    expect(m.get('Minor Update - 11-30-2025')).toBe('11-30-2025');
  });
  it('falls back to the full label when short forms collide', () => {
    const a = 'Some Long Patch Name One';
    const b = 'Some Long Patch Name Two';
    const m = shortTicks([a, b, 'Week 3']);
    expect(m.get(a)).toBe(a);
    expect(m.get(b)).toBe(b);
    expect(m.get('Week 3')).toBe('Week 3');
  });
});
