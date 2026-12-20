/**
 * "First meeting" on a series page is only true when the two teams have no earlier series AND no
 * earlier eligible game: the game record includes ungrouped games (src/dlns/export/head_to_head.py),
 * so an earlier ungrouped win with no earlier series is still a prior meeting (Clarity CLR-4).
 */
export function isFirstMeeting(
  earlierSeries: readonly unknown[],
  games: { readonly team_a: number; readonly team_b: number },
): boolean {
  return earlierSeries.length === 0 && games.team_a + games.team_b === 0;
}
