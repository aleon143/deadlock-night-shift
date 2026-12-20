import { describe, expect, it } from 'vitest';
import { isGrandFinal, regionChips } from '../src/lib/stage-region';

describe('isGrandFinal', () => {
  it('is true only for the finals stage', () => {
    expect(isGrandFinal('finals')).toBe(true);
    for (const stage of ['qualifier', 'group_stage', 'challenger', 'on_stream', 'playoffs', 'other'] as const) {
      expect(isGrandFinal(stage)).toBe(false);
    }
  });
  it('never highlights a missing stage', () => {
    expect(isGrandFinal(null)).toBe(false);
    expect(isGrandFinal(undefined)).toBe(false);
  });
});

describe('regionChips', () => {
  it('keeps first-seen order and drops duplicates and nulls', () => {
    expect(regionChips(['NA', null, 'EU', 'NA', undefined])).toEqual(['NA', 'EU']);
  });
  it('is empty when no region is known', () => {
    expect(regionChips([])).toEqual([]);
    expect(regionChips([null])).toEqual([]);
  });
});
