/**
 * Long list pages (matches, players) put only their first rows in the HTML, so the page paints
 * fast with the full dataset; the island fetches the whole page payload after it mounts
 * (owner decision 2026-12-18, phase 6 performance).
 */

/** Rows rendered into the HTML; the first table page always fits in it. */
export const INITIAL_ROWS = 100;

/** The first `n` rows in descending `key` order: the table's default sort, so page one is final. */
export function headRows<T>(rows: readonly T[], n: number, key: (row: T) => string | number): T[] {
  return [...rows]
    .sort((a, b) => {
      const ka = key(a);
      const kb = key(b);
      return ka < kb ? 1 : ka > kb ? -1 : 0;
    })
    .slice(0, n);
}

/** Fetch a page payload and return its rows. */
export async function fetchRows<T>(url: string, fetcher: typeof fetch = fetch): Promise<T[]> {
  const response = await fetcher(url);
  if (!response.ok) throw new Error(`GET ${url} → ${response.status}`);
  const body = (await response.json()) as { rows?: unknown };
  if (!Array.isArray(body.rows)) throw new Error(`GET ${url}: no rows`);
  return body.rows as T[];
}
