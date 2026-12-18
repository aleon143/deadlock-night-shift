import { describe, expect, it } from 'vitest';
import { fetchRows, headRows, INITIAL_ROWS } from '../src/lib/initial-rows';

describe('headRows', () => {
  it('keeps the first n rows in descending key order without touching the input', () => {
    const rows = [{ d: '2026-01-02' }, { d: '2026-03-01' }, { d: '2025-12-31' }, { d: '2026-02-10' }];
    const copy = [...rows];
    expect(headRows(rows, 2, (r) => r.d).map((r) => r.d)).toEqual(['2026-03-01', '2026-02-10']);
    expect(rows).toEqual(copy);
  });

  it('returns every row when there are fewer than n', () => {
    expect(headRows([{ g: 3 }, { g: 9 }], INITIAL_ROWS, (r) => r.g)).toEqual([{ g: 9 }, { g: 3 }]);
  });
});

describe('fetchRows', () => {
  const respond = (status: number, body: unknown) => (async () => new Response(JSON.stringify(body), { status })) as typeof fetch;

  it('returns the payload rows', async () => {
    await expect(fetchRows('/x.json', respond(200, { rows: [1, 2] }))).resolves.toEqual([1, 2]);
  });

  it('rejects on an HTTP error or a payload without rows', async () => {
    await expect(fetchRows('/x.json', respond(404, {}))).rejects.toThrow('404');
    await expect(fetchRows('/x.json', respond(200, { data: [] }))).rejects.toThrow('no rows');
  });
});
