import { describe, expect, it } from 'vitest';
import { MOON_NAMES, SYNODIC_MONTH, litPath, moonPhase } from '../src/lib/moon';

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

describe('litPath', () => {
  /** Arc sweep flags in path order: limb, terminator. */
  const sweeps = (d: string) => [...d.matchAll(/A[\d.]+ [\d.]+ 0 0 ([01]) /g)].map((m) => Number(m[1]));

  it('lights the right limb while waxing and the left while waning', () => {
    for (const f of [0.1, 0.4]) expect(sweeps(litPath(f, 1, 0, 0))[0]).toBe(1);
    for (const f of [0.6, 0.9]) expect(sweeps(litPath(f, 1, 0, 0))[0]).toBe(0);
  });

  it('keeps a waxing crescent on the right and a waning crescent on the left', () => {
    // Crescent: the terminator bulges toward the lit side, so its sweep is opposite the limb's.
    const right = sweeps(litPath(0.1, 1, 5, 5));
    expect(right).toEqual([1, 0]);
    const left = sweeps(litPath(0.9, 1, 5, 5));
    expect(left).toEqual([0, 1]);
    // Gibbous: the terminator bulges away from the lit side, so it shares the limb's sweep.
    expect(sweeps(litPath(0.4, 1, 5, 5))).toEqual([1, 1]);
    expect(sweeps(litPath(0.6, 1, 5, 5))).toEqual([0, 0]);
  });

  it('scales and offsets to the given disc', () => {
    const d = litPath(0.1, 10, 20, 30);
    expect(d.startsWith('M20.0000 20.0000A10.0000 10.0000')).toBe(true);
    expect(d).toBe('M20.0000 20.0000A10.0000 10.0000 0 0 1 20.0000 40.0000A8.0902 10.0000 0 0 0 20.0000 20.0000Z');
  });

  it('never produces NaN at the quarter points', () => {
    for (const f of [0, 0.25, 0.5, 0.75]) expect(litPath(f, 1, 0, 0)).not.toContain('NaN');
  });
});

describe('moonPhase timezone rule', () => {
  it('treats a bare date as 12:00 UTC exactly', () => {
    expect(must('2026-12-11').age).toBe(must('2026-12-11T12:00:00Z').age);
  });
});
