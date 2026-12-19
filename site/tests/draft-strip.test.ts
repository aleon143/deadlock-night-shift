import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { HeroRef, PageMatch } from '../src/lib/contracts.gen';
import { contrastRatio, parseTokens } from '../src/lib/contrast';
import { buildDraftStrip as build } from '../src/lib/draft-strip';

type Draft = NonNullable<PageMatch['draft']>;
const hero = (id: number, name: string): HeroRef => ({ hero_id: id, name, portrait: null });
const entry = (order: number | null, side: 'amber' | 'sapphire', kind: 'ban' | 'pick', h: HeroRef): Draft['entries'][number] => ({ order, side, kind, hero: h });
const buildDraftStrip = (...a: Parameters<typeof build>) => {
  const r = build(...a);
  if (r === null) throw new Error('expected a strip');
  return r;
};
const teams = { amber: 'AUSKR', sapphire: 'Team Focus' };

describe('buildDraftStrip', () => {
  it('returns null when no draft is recorded', () => {
    expect(build(null, teams)).toBeNull();
  });

  it('keeps draft order per team and shows step numbers when ordered', () => {
    const draft: Draft = {
      ordered: true,
      entries: [
        entry(1, 'sapphire', 'ban', hero(2, 'Abrams')),
        entry(2, 'amber', 'ban', hero(3, 'Bebop')),
        entry(3, 'sapphire', 'pick', hero(4, 'Dynamo')),
        entry(4, 'amber', 'pick', hero(5, 'Haze')),
      ],
    };
    const strip = buildDraftStrip(draft, teams);
    expect(strip.ordered).toBe(true);
    expect(strip.rows.map((r) => r.side)).toEqual(['sapphire', 'amber']);
    expect(strip.rows[0]?.teamName).toBe('Team Focus');
    expect(strip.rows[0]?.steps.map((s) => s.order)).toEqual([1, 3]);
    expect(strip.rows[0]?.steps.map((s) => s.label)).toEqual(['1. Banned: Abrams', '3. Picked: Dynamo']);
  });

  it('groups bans then picks per team with no numbers when unordered', () => {
    const draft: Draft = {
      ordered: false,
      entries: [
        entry(null, 'amber', 'ban', hero(3, 'Bebop')),
        entry(null, 'amber', 'pick', hero(5, 'Haze')),
        entry(null, 'sapphire', 'ban', hero(2, 'Abrams')),
        entry(null, 'sapphire', 'pick', hero(4, 'Dynamo')),
      ],
    };
    const strip = buildDraftStrip({ ...draft, entries: [...draft.entries].reverse() }, teams);
    expect(strip.ordered).toBe(false);
    expect(strip.rows.map((r) => r.side)).toEqual(['amber', 'sapphire']);
    for (const row of strip.rows) {
      expect(row.steps.map((s) => s.kind)).toEqual(['ban', 'pick']);
      expect(row.steps.every((s) => s.order === null)).toBe(true);
      expect(row.steps.map((s) => s.label)[0]).toMatch(/^Banned: /);
    }
  });

  it('falls back to the side name when the team is unknown', () => {
    const strip = buildDraftStrip({ ordered: false, entries: [entry(null, 'amber', 'ban', hero(1, 'Abrams'))] }, { amber: null, sapphire: null });
    expect(strip.rows[0]?.teamName).toBe('Amber side');
  });
});

describe('banned hero without a portrait (fallback initials)', () => {
  const astro = readFileSync(resolve(__dirname, '../src/components/DraftStrip.astro'), 'utf8');
  const tokens = parseTokens(readFileSync(resolve(__dirname, '../src/styles/tokens.css'), 'utf8'));
  const rules = [...astro.matchAll(/([^{}]+)\{([^}]*)\}/g)].map((m) => ({ selector: (m[1] ?? '').trim(), body: m[2] ?? '' }));

  it('dims only the image, never the initials', () => {
    const dimming = rules.filter((r) => /opacity|filter/.test(r.body) && /\.step\.ban/.test(r.selector));
    expect(dimming.length).toBeGreaterThan(0);
    for (const r of dimming) {
      expect(r.selector).not.toMatch(/initials/);
      expect(r.selector).toMatch(/img/);
    }
  });

  it('keeps the initials text at AA contrast on the face background', () => {
    const initials = rules.find((r) => r.selector === '.initials');
    const face = rules.find((r) => r.selector === '.face');
    const fg = /color:\s*var\((--[\w-]+)\)/.exec(initials?.body ?? '')?.[1];
    const bg = /background:\s*var\((--[\w-]+)\)/.exec(face?.body ?? '')?.[1];
    const fgValue = tokens[fg ?? ''];
    const bgValue = tokens[bg ?? ''];
    if (fgValue === undefined || bgValue === undefined) throw new Error('initials or face colour token missing');
    expect(contrastRatio(fgValue, bgValue)).toBeGreaterThanOrEqual(4.5);
  });
});
