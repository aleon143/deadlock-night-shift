import { describe, expect, it } from 'vitest';
import type { ScopeDimensions } from '../src/lib/contracts.gen';
import { filterFacts, lastEventIds, resolveScope, rowInScope, type ScopeKeys } from '../src/lib/scope';

const dimensions: ScopeDimensions = {
  events: [
    { event_id: 'shift06', name: 'Night Shift #06', kind: 'shift', regions: ['APAC'], start_date: '2026-12-11', order: 1 },
    { event_id: 'open1', name: 'Open 1', kind: 'open', regions: ['EU', 'NA'], start_date: '2026-11-28', order: 0 },
    { event_id: 'shift07', name: 'Night Shift #07', kind: 'shift', regions: ['EU', 'NA'], start_date: '2026-12-18', order: 2 },
  ],
  regions: ['APAC', 'EU'],
  stages: ['finals', 'group_stage'],
  patches: [{ patch_id: 'p1', label: 'Patch 1', effective_utc: '2026-12-15T20:00:00Z' }],
};

function row(overrides: Partial<ScopeKeys> = {}): ScopeKeys {
  return { status: 'eligible', event_id: 'shift06', region: 'APAC', stage: 'finals', patch_id: 'p1', side: 'amber', ...overrides };
}

const unfiltered = resolveScope({}, dimensions);

describe('lastEventIds', () => {
  it('orders by the dimensions order, newest first, whatever the array order', () => {
    expect(lastEventIds(dimensions, 1)).toEqual(['shift07']);
    expect(lastEventIds(dimensions, 2)).toEqual(['shift07', 'shift06']);
  });
  it('returns every event when asked for more than exist', () => {
    expect(lastEventIds(dimensions, 9)).toEqual(['shift07', 'shift06', 'open1']);
  });
  it.each([0, -1, 1.5, Number.NaN])('rejects %s as a count', (count) => {
    expect(() => lastEventIds(dimensions, count)).toThrow(RangeError);
  });
});

describe('resolveScope', () => {
  it('leaves last events unresolved when the dimension is absent or null', () => {
    expect(unfiltered.lastEventIds).toBeNull();
    expect(resolveScope({ last_n_events: null }, dimensions).lastEventIds).toBeNull();
  });
  it('resolves last N events to a set of event ids', () => {
    expect(resolveScope({ last_n_events: 2 }, dimensions).lastEventIds).toEqual(new Set(['shift07', 'shift06']));
  });
});

describe('rowInScope', () => {
  it('keeps every row when nothing is filtered', () => {
    expect(rowInScope(row(), unfiltered, 'team')).toBe(true);
    expect(rowInScope(row({ region: null, stage: null, patch_id: null }), unfiltered, 'player_hero')).toBe(true);
  });

  it('treats a page payload scope with null dimensions as unfiltered', () => {
    const scope = resolveScope(
      { event_id: null, region: null, stage: null, patch_id: null, side: null, last_n_events: null },
      dimensions,
    );
    expect(rowInScope(row(), scope, 'team')).toBe(true);
  });

  it.each([
    ['event_id', { event_id: 'shift06' }, { event_id: 'open1' }],
    ['region', { region: 'APAC' }, { region: 'EU' }],
    ['stage', { stage: 'finals' }, { stage: 'playoffs' }],
    ['patch_id', { patch_id: 'p1' }, { patch_id: 'p2' }],
    ['side', { side: 'amber' }, { side: 'sapphire' }],
  ] as const)('filters on %s', (_name, matching, other) => {
    const scope = resolveScope(matching, dimensions);
    expect(rowInScope(row(), scope, 'player_hero')).toBe(true);
    expect(rowInScope(row(other), scope, 'player_hero')).toBe(false);
  });

  it('never matches an unknown (null) key to a filter value', () => {
    expect(rowInScope(row({ region: null }), resolveScope({ region: 'APAC' }, dimensions), 'player_hero')).toBe(false);
    expect(rowInScope(row({ stage: null }), resolveScope({ stage: 'finals' }, dimensions), 'player_hero')).toBe(false);
    expect(rowInScope(row({ patch_id: null }), resolveScope({ patch_id: 'p1' }, dimensions), 'player_hero')).toBe(false);
  });

  it('counts eligible_no_sides rows for player and hero metrics only', () => {
    const noSides = row({ status: 'eligible_no_sides' });
    expect(rowInScope(noSides, unfiltered, 'player_hero')).toBe(true);
    expect(rowInScope(noSides, unfiltered, 'team')).toBe(false);
  });

  it('drops eligible_no_sides rows under a side filter, even on the matching side', () => {
    const amber = resolveScope({ side: 'amber' }, dimensions);
    expect(rowInScope(row({ status: 'eligible_no_sides', side: 'amber' }), amber, 'player_hero')).toBe(false);
    expect(rowInScope(row({ status: 'eligible', side: 'amber' }), amber, 'player_hero')).toBe(true);
  });

  it('applies only the status half of a side filter to scope matches, which have no side', () => {
    const amber = resolveScope({ side: 'amber' }, dimensions);
    expect(rowInScope(row({ side: undefined }), amber, 'player_hero')).toBe(true);
    expect(rowInScope(row({ side: undefined, status: 'eligible_no_sides' }), amber, 'player_hero')).toBe(false);
  });

  it('intersects last N events with the other dimensions', () => {
    const scope = resolveScope({ last_n_events: 1, region: 'EU' }, dimensions);
    expect(rowInScope(row({ event_id: 'shift07', region: 'EU' }), scope, 'team')).toBe(true);
    expect(rowInScope(row({ event_id: 'shift07', region: 'NA' }), scope, 'team')).toBe(false);
    expect(rowInScope(row({ event_id: 'shift06', region: 'EU' }), scope, 'team')).toBe(false);
  });
});

describe('filterFacts', () => {
  it('returns the rows in scope, in order, without changing them', () => {
    const rows = [row({ event_id: 'open1' }), row(), row({ side: 'sapphire' })];
    const kept = filterFacts(rows, resolveScope({ event_id: 'shift06' }, dimensions), 'team');
    expect(kept).toEqual([rows[1], rows[2]]);
    expect(kept[0]).toBe(rows[1]);
  });
});
