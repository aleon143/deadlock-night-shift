import { describe, expect, it } from 'vitest';
import { clampPage, pageInfo, pageItems, pagerItems, type PagerItem } from '../src/lib/paginate';

const labels = (items: PagerItem[]) => items.map((i) => (i.kind === 'gap' ? '…' : String(i.page))).join(' ');

describe('clampPage', () => {
  it('keeps a page inside [1, pages]', () => {
    expect(clampPage(3, 5)).toBe(3);
    expect(clampPage(9, 5)).toBe(5);
    expect(clampPage(0, 5)).toBe(1);
    expect(clampPage(-2, 5)).toBe(1);
  });
  it('sends non-integers to page 1 and treats 0 pages as 1', () => {
    expect(clampPage(2.5, 5)).toBe(1);
    expect(clampPage(Number.NaN, 5)).toBe(1);
    expect(clampPage(4, 0)).toBe(1);
  });
});

describe('pageInfo', () => {
  it('describes a middle page', () => {
    expect(pageInfo(53, 2, 25)).toEqual({ page: 2, pages: 3, offset: 25, first: 26, last: 50, total: 53 });
  });
  it('describes a short last page', () => {
    expect(pageInfo(53, 3, 25)).toMatchObject({ page: 3, first: 51, last: 53 });
  });
  it('clamps a page past the end (e.g. after a filter shrinks the list)', () => {
    expect(pageInfo(10, 4, 25)).toMatchObject({ page: 1, pages: 1, first: 1, last: 10 });
  });
  it('has one empty page for no items', () => {
    expect(pageInfo(0, 1, 25)).toEqual({ page: 1, pages: 1, offset: 0, first: 0, last: 0, total: 0 });
  });
  it('treats page size 0 as a single page', () => {
    expect(pageInfo(40, 3, 0)).toEqual({ page: 1, pages: 1, offset: 0, first: 1, last: 40, total: 40 });
  });
});

describe('pageItems', () => {
  const items = Array.from({ length: 53 }, (_, i) => i + 1);
  it('slices the page', () => {
    expect(pageItems(items, pageInfo(53, 3, 25))).toEqual([51, 52, 53]);
    expect(pageItems(items, pageInfo(53, 1, 25))).toHaveLength(25);
    expect(pageItems(items, pageInfo(53, 1, 0))).toHaveLength(53);
  });
});

describe('pagerItems', () => {
  it('shows every page when there are few', () => {
    expect(labels(pagerItems(1, 1))).toBe('1');
    expect(labels(pagerItems(2, 5))).toBe('1 2 3 4 5');
  });
  it('collapses distant pages into gaps around the current one', () => {
    expect(labels(pagerItems(10, 22))).toBe('1 … 9 10 11 … 22');
    expect(labels(pagerItems(1, 22))).toBe('1 2 … 22');
    expect(labels(pagerItems(22, 22))).toBe('1 … 21 22');
  });
  it('never hides a single page behind a gap', () => {
    expect(labels(pagerItems(4, 22))).toBe('1 2 3 4 5 … 22');
    expect(labels(pagerItems(19, 22))).toBe('1 … 18 19 20 21 22');
  });
  it('clamps the current page and gives gaps unique keys', () => {
    expect(labels(pagerItems(99, 10))).toBe('1 … 9 10');
    const gaps = pagerItems(10, 22).filter((i) => i.kind === 'gap');
    expect(new Set(gaps.map((g) => (g.kind === 'gap' ? g.key : ''))).size).toBe(2);
  });
  it('honours a wider window', () => {
    expect(labels(pagerItems(10, 22, 2))).toBe('1 … 8 9 10 11 12 … 22');
  });
});
