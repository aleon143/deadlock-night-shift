import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { contrastRatio, parseTokens } from '../src/lib/contrast';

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
  return v;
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

  it('accent stays distinguishable from sapphire (team neutrality)', () => {
    expect(contrastRatio(tok('--accent'), tok('--sapphire'))).toBeGreaterThanOrEqual(1.8);
  });

  it('fails a below-threshold pair (guards the test itself)', () => {
    expect(contrastRatio('#58758a', '#21384b')).toBeLessThan(4.5);
  });
});
