import { describe, expect, it } from 'vitest';
import { MOON_NAMES, SYNODIC_MONTH, moonPhase } from '../src/lib/moon';

const must = (d: string) => {
  const m = moonPhase(d);
  if (!m) throw new Error(`no phase for ${d}`);
  return m;
};

describe('moonPhase', () => {
  it('finds the published full moons', () => {
    for (const d of ['2026-01-03', '2026-12-24']) {
      const m = must(d);
      expect(m.index).toBe(4);
      expect(m.name).toBe('Full moon');
      expect(Math.abs(m.age - SYNODIC_MONTH / 2)).toBeLessThanOrEqual(1);
    }
  });

  it('finds the published new moons', () => {
    for (const d of ['2026-01-18', '2026-12-09']) {
      const m = must(d);
      expect(m.index).toBe(0);
      expect(m.name).toBe('New moon');
      expect(m.age <= 1 || m.age >= 28.53).toBe(true);
    }
  });

  it('finds the last quarter', () => {
    const m = must('2026-01-11');
    expect(m.index).toBe(6);
    expect(m.name).toBe('Last quarter');
  });

  it('a timestamp and a bare date agree within half a day', () => {
    const a = must('2026-12-11T10:31:37Z').age;
    const b = must('2026-12-11').age;
    expect(Math.abs(a - b)).toBeLessThan(0.5);
  });

  it('returns null for missing or unparsable input', () => {
    expect(moonPhase(null)).toBeNull();
    expect(moonPhase(undefined)).toBeNull();
    expect(moonPhase('')).toBeNull();
    expect(moonPhase('not a date')).toBeNull();
  });

  it('covers all eight phases and wraps twice over 60 days', () => {
    const seen = new Set<number>();
    let wraps = 0;
    let prev = -1;
    const start = Date.UTC(2026, 0, 1, 12);
    for (let i = 0; i < 60; i++) {
      const d = new Date(start + i * 86_400_000).toISOString().slice(0, 10);
      const m = must(d);
      seen.add(m.index);
      expect(m.age).toBeGreaterThanOrEqual(0);
      expect(m.age).toBeLessThan(SYNODIC_MONTH);
      if (prev > 20 && m.age < 10) wraps++;
      prev = m.age;
    }
    expect([...seen].sort()).toEqual([0, 1, 2, 3, 4, 5, 6, 7]);
    expect(wraps).toBe(2);
  });

  it('names are in order', () => {
    expect(MOON_NAMES).toHaveLength(8);
    expect(MOON_NAMES[0]).toBe('New moon');
    expect(MOON_NAMES[4]).toBe('Full moon');
  });
});
