import { describe, expect, it } from 'vitest';
import { isFirstMeeting } from '../src/components/first-meeting';

// In-memory cases only (fixtures stay real data).
describe('isFirstMeeting', () => {
  it('is true with no earlier series and no earlier games', () => {
    expect(isFirstMeeting([], { team_a: 0, team_b: 0 })).toBe(true);
  });

  it('is false when an ungrouped eligible game was played, even with no earlier series', () => {
    expect(isFirstMeeting([], { team_a: 1, team_b: 0 })).toBe(false);
    expect(isFirstMeeting([], { team_a: 0, team_b: 2 })).toBe(false);
  });

  it('is false with an earlier series', () => {
    expect(isFirstMeeting([{}], { team_a: 0, team_b: 0 })).toBe(false);
  });
});
