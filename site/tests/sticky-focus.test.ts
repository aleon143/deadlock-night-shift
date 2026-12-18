import { describe, expect, it } from 'vitest';
import { stickyOverlap } from '../src/lib/sticky-focus';

describe('stickyOverlap', () => {
  it('is how far the target starts under the sticky column', () => {
    expect(stickyOverlap(124, 26)).toBe(98);
  });

  it('is zero when the target is already beside the column', () => {
    expect(stickyOverlap(124, 124)).toBe(0);
    expect(stickyOverlap(124, 200)).toBe(0);
  });
});
