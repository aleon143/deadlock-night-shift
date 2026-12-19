import { describe, expect, it } from 'vitest';
import { barWidth, cellNumber, columnMax, columnMaxima } from '../src/lib/table-bars';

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

describe('columnMaxima', () => {
  it('maps every bar column to its max over the given rows', () => {
    const rows = [
      { id: 'a', cells: { v: 3, w: 0.5, x: 9 } },
      { id: 'b', cells: { v: 7, w: 0.2, x: 1 } },
    ];
    const columns = [
      { key: 'v', label: 'V', bar: {} },
      { key: 'w', label: 'W', bar: { mid: 0.5 } },
      { key: 'x', label: 'X' },
    ];
    expect(columnMaxima(rows, columns)).toEqual({ v: 7, w: 0.5 });
  });
});
