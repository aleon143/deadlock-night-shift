import { describe, expect, it } from 'vitest';
import { contrastRatio } from '../src/lib/contrast';
import { liftHeroColour } from '../src/lib/hero-colour';

const SURFACE = '#111a22';

function hue(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [
    number,
    number,
    number,
  ];
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  let h = 0;
  if (d > 0) {
    if (max === r) h = ((g - b) / d) % 6;
    else if (max === g) h = (b - r) / d + 2;
    else h = (r - g) / d + 4;
  }
  return (h * 60 + 360) % 360;
}

describe('liftHeroColour', () => {
  it('lifts a dark colour to at least 3:1 on surface-1', () => {
    const out = liftHeroColour('#23549D');
    expect(out).not.toBeNull();
    expect(contrastRatio(out as string, SURFACE)).toBeGreaterThanOrEqual(3);
  });
  it('keeps the hue when lifting', () => {
    const out = liftHeroColour('#23549D') as string;
    expect(Math.abs(hue(out) - hue('#23549d'))).toBeLessThanOrEqual(2);
    const red = liftHeroColour('#C93C26') as string;
    expect(Math.abs(hue(red) - hue('#c93c26'))).toBeLessThanOrEqual(2);
    expect(contrastRatio(red, SURFACE)).toBeGreaterThanOrEqual(3);
  });
  it('returns an already-light colour unchanged (lowercase)', () => {
    expect(liftHeroColour('#6ee7e0')).toBe('#6ee7e0');
    expect(liftHeroColour('#6EE7E0')).toBe('#6ee7e0');
  });
  it('maps null to null', () => {
    expect(liftHeroColour(null)).toBeNull();
  });
});
