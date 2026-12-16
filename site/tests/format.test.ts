import { describe, expect, it } from 'vitest';
import { formatDuration, formatPercent, formatSigned, formatSouls } from '../src/lib/format';
import { wilson } from '../src/lib/metrics';
import { splitAtZero } from '../src/lib/chart';

describe('format', () => {
  it('formats durations', () => {
    expect(formatDuration(43 * 60 + 11)).toBe('43:11');
    expect(formatDuration(442)).toBe('7:22');
    expect(formatDuration(3725)).toBe('1:02:05');
    expect(formatDuration(null)).toBe('—');
  });
  it('formats numbers with units and signs', () => {
    expect(formatPercent(0.5734)).toBe('57.3%');
    expect(formatSouls(32450)).toBe('32.5k');
    expect(formatSigned(1240)).toBe('+1,240');
    expect(formatSigned(-860)).toBe('−860');
    expect(formatSigned(0)).toBe('0');
  });
});

describe('wilson', () => {
  it('matches a known interval', () => {
    const ci = wilson(26, 38);
    expect(ci?.[0]).toBeCloseTo(0.5254, 3);
    expect(ci?.[1]).toBeCloseTo(0.8091, 3);
  });
  it('returns null for no games', () => {
    expect(wilson(0, 0)).toBeNull();
  });
});

describe('splitAtZero', () => {
  it('inserts a zero crossing between sign changes', () => {
    const out = splitAtZero([
      { t: 0, lead: 100 },
      { t: 60, lead: -300 },
    ]);
    expect(out).toEqual([
      { t: 0, lead: 100 },
      { t: 15, lead: 0 },
      { t: 60, lead: -300 },
    ]);
  });
});
