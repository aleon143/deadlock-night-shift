import { describe, expect, it } from 'vitest';
import { defaults, mergeQuery, parseQuery, serializeQuery, type ParamSchema } from '../src/lib/url-state';
import { schemaFromFilters } from '../src/lib/filters';

const schema = {
  event: { type: 'enum', values: ['', 'ns-s1', 'ns-s2'], default: '' },
  side: { type: 'enum', values: ['', 'amber', 'sapphire'], default: '' },
  team: { type: 'string', default: '' },
  last: { type: 'int', default: 0, min: 0, max: 20 },
} as const satisfies ParamSchema;

describe('parseQuery', () => {
  it('returns defaults for an empty query', () => {
    expect(parseQuery('', schema)).toEqual({ event: '', side: '', team: '', last: 0 });
  });

  it('parses known params', () => {
    expect(parseQuery('?event=ns-s1&side=amber&team=auskr&last=3', schema)).toEqual({
      event: 'ns-s1',
      side: 'amber',
      team: 'auskr',
      last: 3,
    });
  });

  it('ignores unknown params', () => {
    const s = parseQuery('?utm_source=x&foo=bar&side=sapphire', schema);
    expect(s).toEqual({ event: '', side: 'sapphire', team: '', last: 0 });
    expect(Object.keys(s)).not.toContain('foo');
  });

  it('falls back to defaults for invalid values', () => {
    expect(parseQuery('?side=purple&last=abc&event=', schema)).toEqual(defaults(schema));
    expect(parseQuery('?last=99', schema).last).toBe(0);
    expect(parseQuery('?last=-1', schema).last).toBe(0);
    expect(parseQuery('?team=%20%20', schema).team).toBe('');
  });

  it('accepts URLSearchParams', () => {
    expect(parseQuery(new URLSearchParams('side=amber'), schema).side).toBe('amber');
  });
});

describe('serializeQuery', () => {
  it('omits defaults and writes schema order', () => {
    expect(serializeQuery({ last: 3, side: 'amber', event: '' }, schema)).toBe('?side=amber&last=3');
    expect(serializeQuery(defaults(schema), schema)).toBe('');
  });

  it('drops invalid values instead of writing them', () => {
    expect(serializeQuery({ side: 'purple', last: 50 }, schema)).toBe('');
  });

  it('encodes values', () => {
    expect(serializeQuery({ team: 'Team Focus & co' }, schema)).toBe('?team=Team+Focus+%26+co');
  });
});

describe('round trip', () => {
  it.each([
    { event: 'ns-s2', side: '', team: '', last: 0 },
    { event: '', side: 'sapphire', team: 'Team Focus', last: 5 },
    { event: 'ns-s1', side: 'amber', team: 'AUSKR', last: 20 },
    defaults(schema),
  ])('parse(serialize(%o)) is identity', (state) => {
    expect(parseQuery(serializeQuery(state, schema), schema)).toEqual(state);
  });

  it('serialize(parse(q)) normalises a query', () => {
    expect(serializeQuery(parseQuery('?last=2&zzz=1&side=amber', schema), schema)).toBe('?side=amber&last=2');
  });
});

describe('mergeQuery', () => {
  it('keeps params owned by others and replaces ours', () => {
    expect(mergeQuery('?page=2&side=amber', { side: 'sapphire' }, schema)).toBe('?page=2&side=sapphire');
    expect(mergeQuery('?page=2&side=amber', { side: '' }, schema)).toBe('?page=2');
  });
});

describe('schemaFromFilters', () => {
  it('builds enum specs with the first option as default', () => {
    const s = schemaFromFilters([{ key: 'region', label: 'Region', options: [{ value: '', label: 'All' }, { value: 'eu', label: 'EU' }] }]);
    expect(s).toEqual({ region: { type: 'enum', values: ['', 'eu'], default: '' } });
  });
});
