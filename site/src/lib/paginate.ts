/**
 * Pagination helpers for long tables (matches list, match history). Pure functions so the
 * pager's arithmetic is unit-tested once and every table shows the same range text.
 */
import { pageCount } from './sort';

export interface PageInfo {
  /** Current page, 1-based and clamped to [1, pages]. */
  page: number;
  /** Number of pages; at least 1, so an empty list still has a page to show. */
  pages: number;
  /** 0-based index of the first item on the page (slice start). */
  offset: number;
  /** 1-based position of the first and last item shown; both 0 when there are no items. */
  first: number;
  last: number;
  total: number;
}

/** Clamps a requested page into [1, pages]; anything not a whole number goes to page 1. */
export function clampPage(page: number, pages: number): number {
  if (!Number.isInteger(page) || page < 1) return 1;
  return Math.min(page, Math.max(1, pages));
}

/** Where a page starts and ends in a list of `total` items. `pageSize` 0 means one page. */
export function pageInfo(total: number, page: number, pageSize: number): PageInfo {
  if (pageSize <= 0) {
    return { page: 1, pages: 1, offset: 0, first: total === 0 ? 0 : 1, last: total, total };
  }
  const pages = pageCount(total, pageSize);
  const current = clampPage(page, pages);
  const offset = (current - 1) * pageSize;
  const first = total === 0 ? 0 : offset + 1;
  const last = Math.min(total, offset + pageSize);
  return { page: current, pages, offset, first, last, total };
}

/** The items of one page. */
export function pageItems<T>(items: readonly T[], info: PageInfo): T[] {
  return items.slice(info.offset, info.last);
}

/** A page number to render as a button, or a gap ("…") between non-adjacent numbers. */
export type PagerItem = { kind: 'page'; page: number } | { kind: 'gap'; key: string };

/**
 * The page buttons to show: always the first and last page, the current page and `siblings`
 * pages on each side of it, with a gap wherever numbers are skipped. A gap that would hide a
 * single page shows that page instead, so the pager never reads "1 … 3".
 */
export function pagerItems(page: number, pages: number, siblings = 1): PagerItem[] {
  const total = Math.max(1, pages);
  const current = clampPage(page, total);
  const shown = new Set<number>([1, total]);
  for (let p = current - siblings; p <= current + siblings; p += 1) {
    if (p >= 1 && p <= total) shown.add(p);
  }
  const sorted = [...shown].sort((a, b) => a - b);
  const out: PagerItem[] = [];
  let prev = 0;
  for (const p of sorted) {
    if (p - prev === 2) out.push({ kind: 'page', page: p - 1 });
    else if (p - prev > 2) out.push({ kind: 'gap', key: `gap-${prev}-${p}` });
    out.push({ kind: 'page', page: p });
    prev = p;
  }
  return out;
}
