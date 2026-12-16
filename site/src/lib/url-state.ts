/**
 * URL-state helper: filter state ⇄ query string.
 *
 * A schema lists the known params. Parsing ignores unknown params and values
 * that fail validation (falling back to the default); serializing omits
 * defaults and writes keys in schema order, so equal states give equal URLs.
 */

export type ParamSpec =
  | { type: 'enum'; values: readonly string[]; default: string }
  | { type: 'string'; default: string }
  | { type: 'int'; default: number; min?: number; max?: number };

export type ParamSchema = Record<string, ParamSpec>;

export type StateOf<S extends ParamSchema> = {
  [K in keyof S]: S[K] extends { type: 'int' } ? number : string;
};

export function defaults<S extends ParamSchema>(schema: S): StateOf<S> {
  const out: Record<string, string | number> = {};
  for (const [key, spec] of Object.entries(schema)) out[key] = spec.default;
  return out as StateOf<S>;
}

function parseValue(spec: ParamSpec, raw: string): string | number | undefined {
  switch (spec.type) {
    case 'enum':
      return spec.values.includes(raw) ? raw : undefined;
    case 'string': {
      const v = raw.trim();
      return v.length > 0 && v.length <= 200 ? v : undefined;
    }
    case 'int': {
      if (!/^-?\d+$/.test(raw)) return undefined;
      const n = Number(raw);
      if (spec.min !== undefined && n < spec.min) return undefined;
      if (spec.max !== undefined && n > spec.max) return undefined;
      return n;
    }
  }
}

export function parseQuery<S extends ParamSchema>(
  search: string | URLSearchParams,
  schema: S,
): StateOf<S> {
  const params = typeof search === 'string' ? new URLSearchParams(search) : search;
  const state: Record<string, string | number> = defaults(schema);
  for (const [key, spec] of Object.entries(schema)) {
    const raw = params.get(key);
    if (raw === null) continue;
    const v = parseValue(spec, raw);
    if (v !== undefined) state[key] = v;
  }
  return state as StateOf<S>;
}

/** Returns "" or "?a=1&b=2". */
export function serializeQuery<S extends ParamSchema>(state: Partial<Record<keyof S, string | number>>, schema: S): string {
  const params = new URLSearchParams();
  for (const [key, spec] of Object.entries(schema)) {
    const v = (state as Record<string, string | number | undefined>)[key];
    if (v === undefined || v === spec.default) continue;
    if (parseValue(spec, String(v)) === undefined) continue;
    params.set(key, String(v));
  }
  const s = params.toString();
  return s ? `?${s}` : '';
}

/**
 * Merge state into an existing query string, keeping params the schema does
 * not own (another component on the page may use them).
 */
export function mergeQuery<S extends ParamSchema>(
  current: string,
  state: Partial<Record<keyof S, string | number>>,
  schema: S,
): string {
  const params = new URLSearchParams(current);
  for (const key of Object.keys(schema)) params.delete(key);
  const ours = new URLSearchParams(serializeQuery(state, schema));
  for (const [k, v] of ours) params.set(k, v);
  const s = params.toString();
  return s ? `?${s}` : '';
}
