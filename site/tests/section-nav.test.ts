import { describe, expect, it } from 'vitest';
import { currentSection, sectionLinks } from '../src/lib/section-nav';

const tops = (...t: number[]) => t.map((top, i) => ({ id: `s${i + 1}`, top }));

describe('currentSection', () => {
  it('is the last section whose heading passed the line, and none above the first', () => {
    expect(currentSection(tops(300, 900, 1500), 160, false, null)).toBeNull();
    expect(currentSection(tops(160, 900, 1500), 160, false, null)).toBe('s1');
    expect(currentSection(tops(-900, -100, 700), 160, false, null)).toBe('s2');
  });
  it('side by side, takes the first unless the other was asked for', () => {
    expect(currentSection(tops(-500, 100, 100), 160, false, null)).toBe('s2');
    expect(currentSection(tops(-500, 100, 100), 160, false, 's3')).toBe('s3');
  });
  it('forgets the asked-for section once the reader scrolls on', () => {
    expect(currentSection(tops(-900, -100, 700), 160, false, 's1')).toBe('s2');
    expect(currentSection(tops(-900, -100, 700), 160, false, 's3')).toBe('s2');
  });
  it('at the end of the page, takes the last section, or the one asked for that cannot reach the line', () => {
    expect(currentSection(tops(-900, 300, 600), 160, true, null)).toBe('s3');
    expect(currentSection(tops(-900, 300, 600), 160, true, 's2')).toBe('s2');
    expect(currentSection(tops(140, 300, 600), 160, true, 's1')).toBe('s1');
    expect(currentSection(tops(-900, 300, 600), 160, true, 's1')).toBe('s3');
  });
  it('ignores an unknown target and an empty page', () => {
    expect(currentSection(tops(100), 160, false, 'win_rate')).toBe('s1');
    expect(currentSection([], 160, true, null)).toBeNull();
  });
});

it('sectionLinks leaves out the sections a page does not have', () => {
  expect(sectionLinks([{ id: 'a', label: 'A' }, false, { id: 'b', label: 'B' }]).map((s) => s.id)).toEqual(['a', 'b']);
});
