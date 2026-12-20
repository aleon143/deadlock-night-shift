import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { contrastRatio, parseColor, parseTokens } from '../src/lib/contrast';

const css = readFileSync(resolve(__dirname, '../src/styles/tokens.css'), 'utf8');
const tokens = parseTokens(css);

const SURFACES = ['--bg', '--surface-1', '--surface-2', '--surface-3'] as const;
const TEXT_TOKENS = [
  '--text',
  '--text-muted',
  '--accent',
  '--amber',
  '--sapphire',
  '--positive',
  '--negative',
  '--warning',
] as const;

function tok(name: string): string {
  const v = tokens[name];
  if (!v) throw new Error(`Missing token ${name}`);
  const alias = /^var\((--[\w-]+)\)$/.exec(v);
  return alias?.[1] ? tok(alias[1]) : v;
}

describe('§13 token values', () => {
  it.each([
    ['--bg', '#070b10'],
    ['--surface-1', '#111d28'],
    ['--surface-2', '#182a38'],
    ['--surface-3', '#21384b'],
    ['--border', '#30495c'],
    ['--border-strong', '#6f93ab'],
    ['--text', '#f3f8fb'],
    ['--text-muted', '#a8bccb'],
    ['--accent', '#5ef2ea'],
    ['--glow', 'rgb(94 242 234 / 0.45)'],
    ['--amber', '#f29a3a'],
    ['--sapphire', '#7aa2ff'],
    ['--positive', '#5ad19a'],
    ['--negative', '#ff7b7b'],
    ['--warning', '#e9d66b'],
  ])('%s is %s', (name, value) => {
    expect(tok(name)).toBe(value);
  });
});

/** Composite a translucent token (rgb(r g b / a)) over an opaque hex background. */
function over(bg: string, tint: string): string {
  const m = /^rgba?\(\s*(\d+)\s+(\d+)\s+(\d+)\s*\/\s*([\d.]+)\s*\)$/.exec(tint.trim());
  if (!m) throw new Error(`Not a translucent rgb colour: ${tint}`);
  const [r, g, b] = parseColor(bg);
  const a = Number(m[4]);
  const mix = (base: number, top: string | undefined) => Math.round(base * (1 - a) + Number(top) * a);
  return `rgb(${mix(r, m[1])} ${mix(g, m[2])} ${mix(b, m[3])})`;
}

describe('WCAG AA contrast on composited backgrounds', () => {
  // Table rows sit on --surface-1: zebra is --text at 2.5%, hover is --surface-1 under --accent-tint
  // (DataTable.svelte), result cells carry --win-tint or --loss-tint. Result text must stay 4.5:1.
  const zebra = over(tok('--surface-1'), `rgb(243 248 251 / 0.025)`);
  const backgrounds: Array<[string, string]> = [
    ['zebra row', zebra],
    ['hovered row', over(tok('--surface-1'), tok('--accent-tint'))],
    ['win tint', over(tok('--surface-1'), tok('--win-tint'))],
    ['loss tint', over(tok('--surface-1'), tok('--loss-tint'))],
    ['win tint on surface-2', over(tok('--surface-2'), tok('--win-tint'))],
    ['loss tint on surface-2', over(tok('--surface-2'), tok('--loss-tint'))],
  ];
  const plain = ['zebra row', 'hovered row'];
  const pairs: Array<[string, string[]]> = [
    ['--win', [...plain, 'win tint', 'win tint on surface-2']],
    ['--positive', [...plain, 'win tint', 'win tint on surface-2']],
    ['--loss', [...plain, 'loss tint', 'loss tint on surface-2']],
    ['--negative', [...plain, 'loss tint', 'loss tint on surface-2']],
    ['--text', backgrounds.map(([l]) => l)],
    ['--text-muted', plain],
    ['--accent', plain],
  ];
  for (const [fg, labels] of pairs) {
    for (const [label, bg] of backgrounds.filter(([l]) => labels.includes(l))) {
      it(`${fg} on ${label} >= 4.5:1`, () => {
        expect(contrastRatio(tok(fg), bg)).toBeGreaterThanOrEqual(4.5);
      });
    }
  }
});

describe('WCAG AA contrast', () => {
  for (const fg of TEXT_TOKENS) {
    for (const bg of SURFACES) {
      it(`${fg} on ${bg} >= 4.5:1`, () => {
        expect(contrastRatio(tok(fg), tok(bg))).toBeGreaterThanOrEqual(4.5);
      });
    }
  }

  // Controls sit on every surface, menus and popovers (surface-3) included.
  for (const bg of ['--bg', '--surface-1', '--surface-2', '--surface-3'] as const) {
    it(`--border-strong on ${bg} >= 3:1 (UI component)`, () => {
      expect(contrastRatio(tok('--border-strong'), tok(bg))).toBeGreaterThanOrEqual(3);
    });
  }

  it('dark text on accent fills (selected pagination, primary button) >= 4.5:1', () => {
    expect(contrastRatio(tok('--bg'), tok('--accent'))).toBeGreaterThanOrEqual(4.5);
  });

  it('dark text on the warning fill (Grand final badge) >= 4.5:1', () => {
    expect(contrastRatio(tok('--bg'), tok('--warning'))).toBeGreaterThanOrEqual(4.5);
  });

  it('accent stays distinguishable from sapphire (team neutrality)', () => {
    expect(contrastRatio(tok('--accent'), tok('--sapphire'))).toBeGreaterThanOrEqual(1.8);
  });

  it('fails a below-threshold pair (guards the test itself)', () => {
    expect(contrastRatio('#58758a', '#21384b')).toBeLessThan(4.5);
  });
});
