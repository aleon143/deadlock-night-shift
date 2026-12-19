/**
 * The rating system is hidden from the site (owner decision 2026-12-19) while the export still
 * carries its glossary entry. Pages drop those entries at render with this helper.
 */
export function isRatingTerm(term: { term: string; id?: string }): boolean {
  return term.id === 'elo' || /\b(elo|ratings?)\b/i.test(term.term);
}
