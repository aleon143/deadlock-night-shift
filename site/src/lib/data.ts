/**
 * Build-time access to the exported JSON (docs/export.md). Server-only: it reads files with
 * node:fs, so import it from Astro frontmatter and getStaticPaths, never from a Svelte island.
 * Islands fetch the facts files at runtime through `dataUrl()` in nav.ts.
 *
 * The data directory is `DLNS_DATA_DIR` (relative to `site/`), default `public/data`, where
 * `python -m dlns.export` writes the real export. CI and Playwright set it to
 * `tests/fixtures/data`, a committed slice of real events made by `tools/make_site_fixture.py`;
 * the `dlnsData` integration in astro.config.mjs then copies that directory to `dist/data/`.
 *
 * Every payload was validated against its contract by the exporter, so the casts here are to
 * the types generated from the same schemas (`contracts.gen.ts`).
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { liftHeroColour } from './hero-colour';
import { headerArt, mostPickedHero, type HeaderArt } from './header-art';
import type {
  AccountId,
  EventId,
  FactsPlayerMatch,
  FactsTeamMatch,
  HeroId,
  MatchId,
  PageCoverage,
  PageEvent,
  PageGlossary,
  PageHero,
  PageHeroes,
  PageHome,
  PageMatch,
  PageMatches,
  PagePlayer,
  PagePlayers,
  PageRatings,
  PageTeam,
  PageTeams,
  SourceNotes,
  TeamId,
} from './contracts.gen';

export const DEFAULT_DATA_DIR = 'public/data';

/** Absolute path of the data directory for this build. */
export function dataDir(): string {
  return resolve(process.cwd(), process.env.DLNS_DATA_DIR ?? DEFAULT_DATA_DIR);
}

const cache = new Map<string, unknown>();

function readJson<T>(relative: string): T {
  const path = join(dataDir(), relative);
  const hit = cache.get(path);
  if (hit !== undefined) return hit as T;
  if (!existsSync(path)) {
    throw new Error(
      `missing data file ${path}: run the export (docs/export.md) or set DLNS_DATA_DIR=tests/fixtures/data`,
    );
  }
  const value = JSON.parse(readFileSync(path, 'utf-8')) as T;
  cache.set(path, value);
  return value;
}

/** Ids of the per-entity files in `pages/<kind>/`, sorted; empty when the folder is absent. */
function idsIn(kind: string): string[] {
  const dir = join(dataDir(), 'pages', kind);
  if (!existsSync(dir)) return [];
  return readdirSync(dir)
    .filter((name) => name.endsWith('.json'))
    .map((name) => name.slice(0, -'.json'.length))
    .sort();
}

export const loadHome = (): PageHome => readJson('pages/home.json');
export const loadMatches = (): PageMatches => readJson('pages/matches.json');
export const loadMatch = (id: MatchId): PageMatch => readJson(`pages/match/${id}.json`);
export const loadEvent = (id: EventId): PageEvent => readJson(`pages/event/${id}.json`);
export const loadPlayers = (): PagePlayers => readJson('pages/players.json');
export const loadPlayer = (id: AccountId): PagePlayer => readJson(`pages/player/${id}.json`);
export const loadTeams = (): PageTeams => readJson('pages/teams.json');
export const loadTeam = (id: TeamId): PageTeam => readJson(`pages/team/${id}.json`);
export const loadHeroes = (): PageHeroes => readJson('pages/heroes.json');
export const loadHero = (id: HeroId): PageHero => readJson(`pages/hero/${id}.json`);
export const loadCoverage = (): PageCoverage => readJson('pages/coverage.json');
export const loadGlossary = (): PageGlossary => readJson('pages/glossary.json');
/** Dormant (ratings hidden 2026-12-19, see review log): no page loads it; kept with lib/ratings.ts. */
export const loadRatings = (): PageRatings => readJson('pages/ratings.json');
export const loadSourceNotes = (): SourceNotes => readJson('pages/source_notes.json');
export const loadPlayerFacts = (): FactsPlayerMatch => readJson('facts/player_match.json');
export const loadTeamFacts = (): FactsTeamMatch => readJson('facts/team_match.json');

export const matchIds = (): MatchId[] => idsIn('match').map(Number);
export const eventIds = (): EventId[] => idsIn('event');
export const playerIds = (): AccountId[] => idsIn('player').map(Number);
export const teamIds = (): TeamId[] => idsIn('team');
export const heroIds = (): HeroId[] => idsIn('hero').map(Number);

let heroColourMap: Map<number, string> | undefined;
/** Hero id -> accent lifted to >= 3:1 on --surface-1; heroes without an accent are absent. */
export function heroColours(): Map<number, string> {
  if (!heroColourMap) {
    const map = new Map<number, string>();
    for (const id of heroIds()) {
      const colour = liftHeroColour(loadHero(id).art?.accent ?? null);
      if (colour) map.set(id, colour);
    }
    heroColourMap = map;
  }
  return heroColourMap;
}

/** Header art for a hero id (null: no hero, no hero page or no pinned background). */
export function heroHeaderArt(heroId: number | null): HeaderArt | null {
  return headerArt(heroId, (id) => (hasData(`pages/hero/${id}.json`) ? loadHero(id) : null));
}

/** Header art for the most-picked hero of an event page payload. */
export function eventHeaderArt(event: Pick<PageEvent, 'hero_picks'>): HeaderArt | null {
  return heroHeaderArt(mostPickedHero(event.hero_picks));
}

/** Header art for the latest event's most-picked hero (list pages and Records). */
export function latestEventHeaderArt(): HeaderArt | null {
  const latest = [...loadMatches().dimensions.events].sort((a, b) => b.order - a.order)[0];
  if (!latest || !hasData(`pages/event/${latest.event_id}.json`)) return null;
  return eventHeaderArt(loadEvent(latest.event_id));
}

/** Whether an optional page file exists (lets a page degrade while its exporter is missing). */
export function hasData(relative: string): boolean {
  return existsSync(join(dataDir(), relative));
}
