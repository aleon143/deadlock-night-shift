import { describe, expect, it } from 'vitest';
import { eventStartDates, seriesMoon } from '../src/lib/entity-tables';
import { moonPhase } from '../src/lib/moon';

// seriesMoon decides the header moon of match and series pages ("one week, one moon").
describe('header moon of a dated page', () => {
  const dates = eventStartDates({
    events: [
      { event_id: 'a', start_date: '2026-12-09' },
      { event_id: 'b', start_date: null },
    ],
  });

  it('is the moon of the event start date', () => {
    expect(seriesMoon('a', dates)).toEqual(moonPhase('2026-12-09'));
  });

  it('is null (no MoonCity) when the event has no date, is unknown, or no dates are loaded', () => {
    expect(seriesMoon('b', dates)).toBeNull();
    expect(seriesMoon('zzz', dates)).toBeNull();
    expect(seriesMoon('a', null)).toBeNull();
    expect(seriesMoon('a', new Map([['a', null]]))).toBeNull();
  });
});
