/**
 * "About the data" grouping (owner decision 2026-12-20): Glossary, Coverage and Data leave the
 * main nav for one "About the data" link, and each of the three pages shows the same tab strip
 * (AboutTabs.astro). The pages keep their URLs, so every existing link and anchor still works.
 */
import { NAV, type NavKey } from '../lib/nav';

export interface AboutTab {
  key: NavKey;
  label: string;
  path: string;
}

/** The tab strip, in order; the nav link lands on the first tab (glossary). */
export const ABOUT_TABS: readonly AboutTab[] = [
  { key: 'glossary', label: "How it's counted", path: 'glossary/' },
  { key: 'coverage', label: 'Coverage', path: 'coverage/' },
  { key: 'data', label: 'Data', path: 'data/' },
];

export const ABOUT_LABEL = 'About the data';

const ABOUT_KEYS: ReadonlySet<NavKey> = new Set(ABOUT_TABS.map((t) => t.key));

export interface MainNavItem {
  label: string;
  path: string;
  active: boolean;
}

/** Main nav items: `NAV` with the three About pages folded into one "About the data" link at the end. */
export function mainNav(current: NavKey | undefined): MainNavItem[] {
  return [
    ...NAV.filter((item) => !ABOUT_KEYS.has(item.key)).map((item) => ({ label: item.label, path: item.path, active: current === item.key })),
    { label: ABOUT_LABEL, path: 'glossary/', active: current !== undefined && ABOUT_KEYS.has(current) },
  ];
}
