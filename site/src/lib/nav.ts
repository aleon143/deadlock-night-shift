/** Top navigation per the §12 site map. */
export type NavKey =
  | 'home'
  | 'matches'
  | 'events'
  | 'players'
  | 'teams'
  | 'heroes'
  | 'leaderboards'
  | 'glossary'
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
  { key: 'glossary', label: 'Glossary', path: 'glossary/' },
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
