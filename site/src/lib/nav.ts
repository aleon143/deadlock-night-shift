/**
 * Top navigation per the §12 site map: every top-level route (home is the brand link).
 * Glossary, Coverage and About share the footer too; About is the footer itself.
 */
export type NavKey =
  | 'home'
  | 'matches'
  | 'events'
  | 'players'
  | 'teams'
  | 'heroes'
  | 'leaderboards'
  | 'compare'
  | 'glossary'
  | 'coverage'
  | 'data'
  | 'search'
  | 'dev';

export interface NavItem {
  key: NavKey;
  label: string;
  path: string;
}

export const NAV: readonly NavItem[] = [
  { key: 'matches', label: 'Matches', path: 'matches/' },
  { key: 'events', label: 'Events', path: 'events/' },
  { key: 'players', label: 'Players', path: 'players/' },
  { key: 'teams', label: 'Teams', path: 'teams/' },
  { key: 'heroes', label: 'Heroes', path: 'heroes/' },
  { key: 'leaderboards', label: 'Records', path: 'leaderboards/' },
  { key: 'compare', label: 'Compare', path: 'compare/' },
  { key: 'glossary', label: 'Glossary', path: 'glossary/' },
  { key: 'coverage', label: 'Coverage', path: 'coverage/' },
  { key: 'data', label: 'Data', path: 'data/' },
];

/** Join a site-relative path onto the configured base (handles "/" and "/repo/"). */
export function href(path = ''): string {
  const base = import.meta.env.BASE_URL.endsWith('/') ? import.meta.env.BASE_URL : `${import.meta.env.BASE_URL}/`;
  return `${base}${path.replace(/^\//, '')}`;
}

/** URL of an exported data file for runtime fetches from islands, e.g. `dataUrl('facts/player_match.json')`. */
export function dataUrl(path: string): string {
  return href(`data/${path.replace(/^\//, '')}`);
}

/**
 * URL of an image an exported document names (`hero.portrait`, `art.card`, `art.background`).
 * Those are site-relative paths without a leading slash, e.g. `data/heroes/15/portrait.webp`
 * (docs/schema.md, "Hero art"), so they go through `href`; null (no image) stays null.
 */
export function assetHref(path: string | null | undefined): string | null {
  return path ? href(path) : null;
}

/**
 * The `logo` part of a table cell for a team reference (`team_ref.logo`, docs/schema.md "Team
 * logos"): the logo URL, or nothing when the team has none (the cell then stays text only).
 */
export function teamLogoCell(team: { logo?: string | null }): { logo?: string } {
  const logo = assetHref(team.logo);
  return logo ? { logo } : {};
}
