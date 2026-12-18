/**
 * The global search over `search/index.json` (contract `search-index`), shared by the shell's
 * search box and the /search/ results page. MiniSearch indexes each entry's name, aliases and
 * id; prefix matching finds a match id or a handle from its first characters, and a light
 * fuzziness tolerates a typo in longer words. Links come from `kind` and `id` only.
 */
import MiniSearch from 'minisearch';
import type { SearchIndex } from './contracts.gen';
import { href } from './nav';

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

/** Case-, width- and spacing-insensitive form used for exact name and alias matches. */
export function normalizeName(text: string): string {
  return text.normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase();
}

/**
 * Display labels that tell apart entries sharing a name: when two or more entries have the same
 * normalized name, each of them is labelled "Name (id)"; any other entry keeps its name. Player
 * handles are not unique (two accounts are both "Mayonese"), so the comparison and its picker
 * label colliding players by account id (Codex phase 5 r1).
 */
export function disambiguateNames(entries: readonly { id: string; name: string }[]): Map<string, string> {
  const ids = new Map<string, Set<string>>();
  for (const e of entries) {
    const key = normalizeName(e.name);
    const set = ids.get(key) ?? new Set<string>();
    set.add(e.id);
    ids.set(key, set);
  }
  const labels = new Map<string, string>();
  for (const e of entries) {
    const shared = (ids.get(normalizeName(e.name))?.size ?? 0) > 1;
    labels.set(e.id, shared ? `${e.name.trim()} (${e.id})` : e.name);
  }
  return labels;
}

/**
 * A search function over the index entries; an empty query finds nothing.
 *
 * MiniSearch's tokenizer drops punctuation, so a handle such as `???` or `-_-` has no tokens
 * and could never match (Codex phase 4 r1). Exact normalized matches on a name, alias or id
 * are therefore looked up separately and listed first, before the result limit applies.
 */
export function buildSearch(entries: readonly SearchEntry[]): (query: string, limit?: number) => SearchHit[] {
  const byKey = new Map<string, SearchEntry>();
  const exact = new Map<string, string[]>();
  const addExact = (text: string, key: string) => {
    const norm = normalizeName(text);
    if (norm === '') return;
    const keys = exact.get(norm) ?? [];
    if (!keys.includes(key)) keys.push(key);
    exact.set(norm, keys);
  };
  const docs: Doc[] = entries.map((entry) => {
    const key = `${entry.kind}:${entry.id}`;
    byKey.set(key, entry);
    for (const text of [entry.name, entry.id, ...entry.aliases]) addExact(text, key);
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
    const norm = normalizeName(q);
    const keys = [...(exact.get(norm) ?? [])];
    for (const result of index.search(q)) {
      const key = String(result.id);
      if (!keys.includes(key)) keys.push(key);
    }
    return keys.slice(0, limit).flatMap((key) => {
      const entry = byKey.get(key);
      if (!entry) return [];
      const includes = (text: string) => normalizeName(text).includes(norm);
      const nameHit = includes(entry.name) || includes(entry.id);
      const via = nameHit ? null : (entry.aliases.find(includes) ?? null);
      return [{ key, entry, href: entryHref(entry), via }];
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
