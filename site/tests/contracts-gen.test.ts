// @vitest-environment node
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { OUTPUT_PATH, renderContractTypes } from '../scripts/gen-contract-types';

describe('contracts.gen.ts', () => {
  it('matches the JSON Schemas in contracts/ (run `npm run gen:types` if this fails)', () => {
    expect(readFileSync(OUTPUT_PATH, 'utf8')).toBe(renderContractTypes());
  });

  it('types an unavailable value as a union that forbids a reason next to a real value', () => {
    const generated = renderContractTypes();
    const stat = /export type Stat = (\{[^}]*\}) \| (\{[^}]*\});/.exec(generated);
    expect(stat?.[1]).toContain('value: null;');
    expect(stat?.[1]).toContain('unavailable_reason: UnavailableReason;');
    expect(stat?.[2]).toContain('value: number;');
    expect(stat?.[2]).toContain('unavailable_reason?: never;');
  });
});
