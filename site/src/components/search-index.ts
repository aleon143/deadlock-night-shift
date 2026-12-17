/**
 * The global search over `search/index.json` (contract `search-index`), shared by the shell's
 * search box and the /search/ results page. MiniSearch indexes each entry's name, aliases and
 * id; prefix matching finds a match id or a handle from its first characters, and a light
 * fuzziness tolerates a typo in longer words. Links come from `kind` and `id` only.
 */
import MiniSearch from 'minisearch';
import type { SearchIndex } from '../lib/contracts.gen';
import { href } from '../lib/nav';

export type SearchEntry = SearchIndex['entries'][number];
export type SearchKind = SearchEntry['kind'];

export const KIND_LABEL: Record<SearchKind, string> = {
  player: 'Player',
  team: 'Team',
  hero: 'Hero',
  event: 'Event',
  match: 'Match',
};

/** Site path of an entry's page. */
export function entryHref(entry: Pick<SearchEntry, 'kind' | 'id'>): string {
  return href(`${entry.kind}/${encodeURIComponent(entry.id)}/`);
}

export interface SearchHit {
  key: string;
  entry: SearchEntry;
  href: string;
  /** Alias that matched when the name did not, shown as "also known as". */
  via: string | null;
}

interface Doc {
  key: string;
  name: string;
  aliases: string;
  id: string;
}

/** A search function over the index entries; an empty query finds nothing. */
export function buildSearch(entries: readonly SearchEntry[]): (query: string, limit?: number) => SearchHit[] {
  const byKey = new Map<string, SearchEntry>();
  const docs: Doc[] = entries.map((entry) => {
    const key = `${entry.kind}:${entry.id}`;
    byKey.set(key, entry);
    return { key, name: entry.name, aliases: entry.aliases.join(' | '), id: entry.id };
  });
  const index = new MiniSearch<Doc>({
    idField: 'key',
    fields: ['name', 'aliases', 'id'],
    searchOptions: {
      prefix: true,
      fuzzy: (term) => (term.length > 4 ? 0.2 : false),
      boost: { name: 2, id: 2 },
      combineWith: 'AND',
    },
  });
  index.addAll(docs);
  return (query, limit = 8) => {
    const q = query.trim();
    if (q === '') return [];
    return index.search(q).slice(0, limit).flatMap((result) => {
      const entry = byKey.get(String(result.id));
      if (!entry) return [];
      const lower = q.toLowerCase();
      const nameHit = entry.name.toLowerCase().includes(lower) || entry.id.toLowerCase().includes(lower);
      const via = nameHit ? null : (entry.aliases.find((a) => a.toLowerCase().includes(lower)) ?? null);
      return [{ key: String(result.id), entry, href: entryHref(entry), via }];
    });
  };
}

const cache = new Map<string, Promise<SearchEntry[]>>();

/** Fetch the index once per URL and page view. */
export function loadEntries(url: string): Promise<SearchEntry[]> {
  let pending = cache.get(url);
  if (!pending) {
    pending = fetch(url).then(async (response) => {
      if (!response.ok) throw new Error(`GET ${url} → ${response.status}`);
      return ((await response.json()) as SearchIndex).entries;
    });
    pending.catch(() => cache.delete(url));
    cache.set(url, pending);
  }
  return pending;
}
