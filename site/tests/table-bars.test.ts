import { describe, expect, it } from 'vitest';
import { barWidth, cellNumber, columnMax } from '../src/lib/table-bars';

describe('barWidth', () => {
  it('scales to the max and clamps', () => {
    expect(barWidth(5, 10)).toBe(50);
    expect(barWidth(12, 10)).toBe(100);
  });
  it('is 0 for missing values and empty maxima, never NaN', () => {
    expect(barWidth(0, 0)).toBe(0);
    expect(barWidth(null, 10)).toBe(0);
    expect(barWidth(-3, 10)).toBe(0);
    expect(barWidth(5, 0)).toBe(0);
    expect(barWidth(Number.NaN, 10)).toBe(0);
  });
});

describe('cellNumber and columnMax', () => {
  it('reads numbers and numeric sort keys only', () => {
    expect(cellNumber(2)).toBe(2);
    expect(cellNumber({ text: '7', sort: 7 })).toBe(7);
    expect(cellNumber({ text: 'x', sort: 'x' })).toBeNull();
    expect(cellNumber('3')).toBeNull();
    expect(cellNumber(null)).toBeNull();
  });
  it('takes the max over all rows', () => {
    const rows = [{ id: 'a', cells: { v: 2 } }, { id: 'b', cells: { v: { text: '7', sort: 7 } } }, { id: 'c', cells: { v: null } }];
    expect(columnMax(rows, 'v')).toBe(7);
    expect(columnMax([], 'v')).toBe(0);
  });
});
