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
