/**
 * Finite scopes (plan §7 "Filtering model"): which facts rows a filter keeps.
 *
 * A scope is a combination of event, region, stage, patch, side and "last N events". Every one
 * of them is a key on the facts rows, so a filtered view is a subset of rows the browser already
 * has, and `metrics.ts` only ever sums rows this module selected.
 */
import type {
  EventId,
  FactStatus,
  PatchId,
  Region,
  Scope,
  ScopeDimensions,
  Side,
  Stage,
} from './contracts.gen';

/**
 * The dimensions of a contract `Scope`, all optional. A missing or null dimension is not
 * filtered, so `{}` is the unfiltered scope and a page payload's `scope` can be passed as is.
 */
export type ScopeFilter = Partial<Omit<Scope, 'label'>>;

/**
 * The scope keys shared by player, hero and team facts rows and by `scope_matches`.
 * `scope_matches` entries describe a whole match, so they have no `side`.
 */
export interface ScopeKeys {
  status: FactStatus;
  event_id: EventId;
  region: Region | null;
  stage: Stage | null;
  patch_id: PatchId | null;
  side?: Side;
}

/**
 * Which status rule applies (plan §11). Team, side, standings and head-to-head metrics need to
 * know who played on which side, so they count `eligible` games only. Player and hero metrics
 * also count `eligible_no_sides` games.
 */
export type MetricFamily = 'team' | 'player_hero';

/** A scope whose "last N events" has been turned into a concrete set of events. */
export interface ResolvedScope {
  filter: ScopeFilter;
  /** Events "last N events" keeps; null when that dimension is not filtered. */
  lastEventIds: ReadonlySet<EventId> | null;
}

/**
 * The ids of the `count` most recent events, newest first. Recency is the event's `order` in
 * the facts `dimensions` block: its position when the pipeline sorts events by start date.
 * Asking for more events than exist returns all of them.
 */
export function lastEventIds(dimensions: ScopeDimensions, count: number): EventId[] {
  if (!Number.isInteger(count) || count < 1) {
    throw new RangeError(`last N events needs a positive whole number, got ${count}`);
  }
  return [...dimensions.events]
    .sort((a, b) => b.order - a.order)
    .slice(0, count)
    .map((event) => event.event_id);
}

/**
 * Binds a filter to the dimensions of the facts file it will be applied to. "Last N events" is
 * resolved once here, against all events, and then intersected with the other dimensions:
 * `{ last_n_events: 2, region: 'EU' }` means EU games of the two latest events, not the two
 * latest events that had EU games.
 */
export function resolveScope(filter: ScopeFilter, dimensions: ScopeDimensions): ResolvedScope {
  const count = filter.last_n_events ?? null;
  return {
    filter,
    lastEventIds: count === null ? null : new Set(lastEventIds(dimensions, count)),
  };
}

/**
 * True when `wanted` is not filtered or equals the row's value. An unknown (null) value on a
 * row never matches a filter: a game of unknown region is not an EU game.
 */
function matches<T>(wanted: T | null | undefined, actual: T | null): boolean {
  return wanted === null || wanted === undefined || wanted === actual;
}

/**
 * Whether a facts row (or scope match) counts for a metric family in a scope.
 *
 * Under a side filter, `eligible_no_sides` rows are dropped for every family, so they leave
 * numerators and denominators alike. A row without a `side` (a scope match) has nothing to
 * compare with the side filter and is kept if its status allows.
 */
export function rowInScope(row: ScopeKeys, scope: ResolvedScope, family: MetricFamily): boolean {
  const { filter, lastEventIds: lastEvents } = scope;
  const side = filter.side ?? null;
  if (row.status !== 'eligible' && (family === 'team' || side !== null)) return false;
  if (side !== null && row.side !== undefined && row.side !== side) return false;
  if (lastEvents !== null && !lastEvents.has(row.event_id)) return false;
  return (
    matches(filter.event_id, row.event_id) &&
    matches(filter.region, row.region) &&
    matches(filter.stage, row.stage) &&
    matches(filter.patch_id, row.patch_id)
  );
}

/** The rows of a facts file that count for a metric family in a scope. */
export function filterFacts<Row extends ScopeKeys>(
  rows: readonly Row[],
  scope: ResolvedScope,
  family: MetricFamily,
): Row[] {
  return rows.filter((row) => rowInScope(row, scope, family));
}
