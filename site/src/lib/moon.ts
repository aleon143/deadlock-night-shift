/** Moon phase of a date, from the mean synodic month. Accurate to well under a day. */

export const SYNODIC_MONTH = 29.530588853;
/** A known new moon: 2000-01-06 18:14 UTC. */
const NEW_MOON_EPOCH_MS = Date.UTC(2000, 0, 6, 18, 14);
const DAY_MS = 86_400_000;

export const MOON_NAMES = [
  'New moon',
  'Waxing crescent',
  'First quarter',
  'Waxing gibbous',
  'Full moon',
  'Waning gibbous',
  'Last quarter',
  'Waning crescent',
] as const;

export interface MoonInfo {
  /** Days since the new moon, 0 <= age < 29.530588853. */
  age: number;
  /** age / synodic month. */
  fraction: number;
  index: 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;
  name: string;
}

const BARE_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** A bare YYYY-MM-DD counts as 12:00 UTC so the result never depends on the machine's timezone. */
export function moonPhase(date: string | null | undefined): MoonInfo | null {
  if (!date) return null;
  const t = Date.parse(BARE_DATE.test(date) ? `${date}T12:00:00Z` : date);
  if (!Number.isFinite(t)) return null;
  const raw = ((t - NEW_MOON_EPOCH_MS) / DAY_MS) % SYNODIC_MONTH;
  let age = raw < 0 ? raw + SYNODIC_MONTH : raw;
  if (age >= SYNODIC_MONTH) age = 0;
  const fraction = age / SYNODIC_MONTH;
  const index = (Math.floor(fraction * 8 + 0.5) % 8) as MoonInfo['index'];
  return { age, fraction, index, name: MOON_NAMES[index] };
}

/**
 * SVG path of the lit part of a moon drawn on a disc of radius `r` centred at (cx, cy). The lit
 * part is the outer limb (right half while waxing, left while waning) closed by the terminator,
 * an elliptical arc with x-radius r * |cos(2*pi*fraction)|.
 */
export function litPath(fraction: number, r: number, cx: number, cy: number): string {
  const c = Math.cos(2 * Math.PI * fraction);
  const rx = Math.abs(c) * r;
  const waxing = fraction < 0.5;
  const crescent = c >= 0;
  // Limb runs top to bottom, then the terminator returns bottom to top.
  // Waxing: limb clockwise (sweep 1). The terminator bulges right for a crescent (counter-clockwise,
  // sweep 0) and left for a gibbous (clockwise, sweep 1). Waning mirrors both.
  const limbSweep = waxing ? 1 : 0;
  const termSweep = waxing === crescent ? 0 : 1;
  const n = (v: number) => v.toFixed(4);
  return `M${n(cx)} ${n(cy - r)}A${n(r)} ${n(r)} 0 0 ${limbSweep} ${n(cx)} ${n(cy + r)}A${n(rx)} ${n(r)} 0 0 ${termSweep} ${n(cx)} ${n(cy - r)}Z`;
}
