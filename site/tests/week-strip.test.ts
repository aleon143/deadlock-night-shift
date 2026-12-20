import { describe, expect, it } from 'vitest';
import { shortEventLabel, weekStripCaption, weekStripItems } from '../src/lib/week-strip';

const events = (count: number, undatedAt: number[] = []) =>
  Array.from({ length: count }, (_, i) => ({
    event_id: `ns-${i + 1}`,
    name: `Night Shift #${String(i + 1).padStart(2, '0')}`,
    start_date: undatedAt.includes(i) ? null : `2026-10-${String(i + 1).padStart(2, '0')}`,
    order: i + 1,
  }));
const yes = () => true;
const ref = (id: string) => id;

describe('weekStripItems', () => {
  it('takes the last 8, oldest first, newest latest', () => {
    const items = weekStripItems([...events(10)].reverse(), yes, ref);
    expect(items.map((i) => i.eventId)).toEqual(['ns-3', 'ns-4', 'ns-5', 'ns-6', 'ns-7', 'ns-8', 'ns-9', 'ns-10']);
    expect(items.map((i) => i.latest)).toEqual([false, false, false, false, false, false, false, true]);
    expect(items[0]?.moon.name).toBeTruthy();
  });

  it('skips undated events', () => {
    const items = weekStripItems(events(10, [9, 2]), yes, ref);
    expect(items).toHaveLength(8);
    expect(items.at(-1)?.eventId).toBe('ns-9');
    expect(items.some((i) => i.eventId === 'ns-3')).toBe(false);
  });

  it('returns what exists when fewer than n', () => {
    expect(weekStripItems(events(3), yes, ref)).toHaveLength(3);
    expect(weekStripItems([], yes, ref)).toEqual([]);
  });

  it('has no href when the page is missing, and never links a missing page', () => {
    const items = weekStripItems(events(3), (id) => id !== 'ns-3', (id) => `/event/${id}/`);
    expect(items.map((i) => i.href)).toEqual(['/event/ns-1/', '/event/ns-2/', null]);
    expect(items.at(-1)?.latest).toBe(true);
  });
});

describe('shortEventLabel', () => {
  it('shortens Night Shift names only', () => {
    expect(shortEventLabel('Night Shift #68')).toBe('#68');
    expect(shortEventLabel('Night Shift #06 APAC')).toBe('#06 APAC');
    expect(shortEventLabel('Grand Final')).toBe('Grand Final');
  });
});

describe('weekStripCaption', () => {
  it('says what the moons are, with the count', () => {
    expect(weekStripCaption(8)).toBe('The last 8 weeks, each with the moon on its date');
    expect(weekStripCaption(3)).toBe('The last 3 weeks, each with the moon on its date');
    expect(weekStripCaption(1)).toBe('The latest week, with the moon on its date');
    expect(weekStripCaption(0)).toBe('');
  });
});
