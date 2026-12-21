import { describe, expect, it } from 'vitest';
import { comebackLabels, extremeLines } from '../src/lib/comebacks';

const opponent = { team_id: 'x', name: 'X', logo: null };
const none = { games: 0, comebacks: 0, throws: 0, biggest_comeback: null, biggest_throw: null };

describe('comeback wording', () => {
  it('says came back and threw only from the 75 % line (Codex r1 F2)', () => {
    expect(comebackLabels(75)).toEqual({ winner: 'came back', loser: 'threw' });
    expect(comebackLabels(74)).toEqual({ winner: 'won', loser: 'lost' });
    expect(comebackLabels(50)).toEqual({ winner: 'won', loser: 'lost' });
  });

  it('names a biggest comeback or throw only when the team has one (Codex r1 F3)', () => {
    const counted = { games: 2, comebacks: 1, throws: 1, biggest_comeback: { match_id: 1, chance: 5, opponent }, biggest_throw: { match_id: 2, chance: 90, opponent } };
    expect(extremeLines(counted).map((l) => `${l.label}: ${l.text}`)).toEqual(['Biggest comeback: Won from 5% vs', 'Biggest throw: Lost from 90% vs']);
    const below = { ...counted, comebacks: 0, throws: 0, biggest_comeback: { match_id: 1, chance: 44, opponent }, biggest_throw: { match_id: 2, chance: 68, opponent } };
    const lines = extremeLines(below);
    expect(lines.map((l) => `${l.label}: ${l.text}`)).toEqual(['Lowest chance in a win: Won from 44% vs', 'Highest chance in a loss: Lost from 68% vs']);
    expect(lines.map((l) => l.result?.match_id)).toEqual([1, 2]);
  });

  it('claims only what the win probability covers (Codex r1 F5)', () => {
    expect(extremeLines(none).map((l) => l.text)).toEqual(['No win with a win probability', 'No loss with a win probability']);
    const level = { ...none, games: 2, biggest_comeback: { match_id: 1, chance: 50, opponent }, biggest_throw: { match_id: 2, chance: 50, opponent } };
    expect(extremeLines(level).map((l) => [l.text, l.result])).toEqual([['Never below 50%', null], ['Never above 50%', null]]);
  });
});
