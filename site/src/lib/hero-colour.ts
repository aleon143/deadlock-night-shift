/** Hero accent colours lifted to be visible on --surface-1. Pure: safe for client code. */
import { contrastRatio, parseColor } from './contrast';

const SURFACE_1 = '#111a22';
const MIN_CONTRAST = 3;

function toHsl(r: number, g: number, b: number): [number, number, number] {
  const [rn, gn, bn] = [r / 255, g / 255, b / 255] as const;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const l = (max + min) / 2;
  const d = max - min;
  if (d === 0) return [0, 0, l];
  const s = d / (1 - Math.abs(2 * l - 1));
  let h: number;
  if (max === rn) h = ((gn - bn) / d) % 6;
  else if (max === gn) h = (bn - rn) / d + 2;
  else h = (rn - gn) / d + 4;
  return [(h * 60 + 360) % 360, s, l];
}

function fromHsl(h: number, s: number, l: number): string {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
  const m = l - c / 2;
  const sector = Math.floor(h / 60) % 6;
  const [r, g, b] = (
    [
      [c, x, 0],
      [x, c, 0],
      [0, c, x],
      [0, x, c],
      [x, 0, c],
      [c, 0, x],
    ] as const
  )[sector] as readonly [number, number, number];
  return (
    '#' +
    [r, g, b]
      .map((v) =>
        Math.round((v + m) * 255)
          .toString(16)
          .padStart(2, '0'),
      )
      .join('')
  );
}

/** Lighten `hex` (HSL lightness steps) until it has >= 3:1 contrast with --surface-1. */
export function liftHeroColour(hex: string | null): string | null {
  if (hex === null) return null;
  const [r, g, b] = parseColor(hex);
  const base = '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('');
  if (contrastRatio(base, SURFACE_1) >= MIN_CONTRAST) return base;
  const [h, s, l] = toHsl(r, g, b);
  for (let step = 1; step <= 100; step++) {
    const candidate = fromHsl(h, s, Math.min(1, l + step * 0.01));
    if (contrastRatio(candidate, SURFACE_1) >= MIN_CONTRAST) return candidate;
  }
  return '#ffffff';
}
