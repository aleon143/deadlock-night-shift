// @vitest-environment node
/**
 * Exported image paths under the site base (Codex hero-art r1, finding 7). The e2e suite builds
 * at "/", so a lost "/deadlock-night-shift/" prefix on GitHub Pages would pass there; this
 * pins the production URLs of the portrait, card and background for both spellings of the base.
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assetHref, dataUrl, href } from '../src/lib/nav';

afterEach(() => vi.unstubAllEnvs());

describe('assetHref under the production base', () => {
  for (const base of ['/deadlock-night-shift', '/deadlock-night-shift/']) {
    it(`prefixes hero art with the base (BASE_URL = "${base}")`, () => {
      vi.stubEnv('BASE_URL', base);
      expect(assetHref('data/heroes/15/portrait.webp')).toBe('/deadlock-night-shift/data/heroes/15/portrait.webp');
      expect(assetHref('data/heroes/15/card.webp')).toBe('/deadlock-night-shift/data/heroes/15/card.webp');
      expect(assetHref('data/heroes/15/background.webp')).toBe('/deadlock-night-shift/data/heroes/15/background.webp');
      // A leading slash in the document does not escape the base.
      expect(assetHref('/data/heroes/15/portrait.webp')).toBe('/deadlock-night-shift/data/heroes/15/portrait.webp');
      expect(href('hero/15/')).toBe('/deadlock-night-shift/hero/15/');
      expect(dataUrl('pages/heroes.json')).toBe('/deadlock-night-shift/data/pages/heroes.json');
    });
  }

  it('keeps a missing image missing', () => {
    vi.stubEnv('BASE_URL', '/deadlock-night-shift/');
    expect(assetHref(null)).toBeNull();
    expect(assetHref(undefined)).toBeNull();
    expect(assetHref('')).toBeNull();
  });

  it('resolves at the root base used by the e2e build', () => {
    vi.stubEnv('BASE_URL', '/');
    expect(assetHref('data/heroes/15/portrait.webp')).toBe('/data/heroes/15/portrait.webp');
  });
});
