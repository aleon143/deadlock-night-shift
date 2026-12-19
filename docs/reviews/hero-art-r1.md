## Review verdict

**5 P2 findings and 3 P3 findings.** No P0 or P1 findings. I recommend resolving the P2s before merging.

Reviewed `git diff main...HEAD` through `83f557f`, including the December 18 owner decisions.

### P2 — Medium

**1. Reusing `HeroArt` copies unreferenced images**  
`src/dlns/export/pipeline.py:118–132`, `src/dlns/export/hero_art.py:40,62`

`HeroArt._used` accumulates references across exports. I reproduced this with in-memory DuckDB databases and mocked filesystem writes.

| Export | Referenced images | Images written |
|---|---:|---:|
| Toy database | 36 | 36 |
| Empty database, reused `HeroArt` | 0 | 36 |
| Empty database, fresh `HeroArt` | 0 | 0 |

This violates the documented guarantee that only referenced images are copied. A removed source file can also make the subsequent export fail.

**Fix:** Scope image tracking to each export. Add a regression test exporting two different databases with the same `HeroArt` instance.

**2. Removed upstream art leaves the manifest incompatible with CI**  
`tools/refresh_assets.py:235–237,260`, `tests/build/test_pinned_inputs.py:227`

When a previously populated image URL becomes null, the downloader retains its file and manifest entry and reports success. The committed-input test requires exact equality between current source URLs and manifest entries.

I reproduced a refresh with Infernus's card URL removed. It reported zero failures and retained `1/card.webp`. The manifest assertion would fail.

**Fix:** Explicitly detect retired entries and report them for manual reconciliation, preserving the no-deletion policy. Add a regression test covering the refresh and subsequent manifest validation together.

**3. A malformed URL aborts the refresh and leaves an outdated manifest**  
`tools/refresh_assets.py:245–263`

`httpx.InvalidURL` is outside the caught `httpx.HTTPError` hierarchy. A malformed card address such as `https://assets-bucket.deadlock-api.com:bad/card.webp` aborts the entire loop.

I reproduced this with a successful portrait request followed by the malformed card URL. The portrait replacement ran, the background was skipped, and the manifest was never written.

**Fix:** Catch `httpx.InvalidURL` alongside the existing exceptions. Test a malformed URL between two successful downloads and verify both successful manifest entries.

**4. Non-WebP responses can replace valid pinned artwork**  
`tools/refresh_assets.py:206–209`

Portraits and cards accept any Pillow-decodable image and preserve its original bytes under a `.webp` filename. Mocked HTTP 200 responses containing TIFF and GIF images both passed `_fetch_image`. A TIFF response could consequently replace a working portrait with an image Chromium cannot display.

The manifest checksum test would accept those replacement bytes.

**Fix:** Require `image.format == "WEBP"` before preserving portrait and card bytes. Raise `ImageError` otherwise, and test that the previous file and manifest entry survive.

**5. Public licensing wording conflicts with the new artwork export**  
`site/src/pages/data/index.astro:97`, `README.md:236–239`

The Data page says the exported files are published under MIT. The exporter now writes Valve artwork into the same public export directory, while the updated README expressly excludes that artwork from MIT.

Someone downloading the complete export could reasonably misunderstand the reuse terms.

**Fix:** Limit the Data page's MIT statement to the applicable code and JSON data, explicitly exclude Valve artwork, and retain the existing attribution.

### P3 — Low

**6. Series roster hero pools still omit portraits**  
`site/src/pages/series/[id].astro:104`

The roster converts hero references into comma-separated text, discarding their portraits. In the fixture `ns-week-04-eu-finals`, Zerggy's Wraith reference has a valid portrait, but the rendered series page contains zero portrait images.

**Fix:** Render compact hero entries with `assetHref`, retaining names, counts and text fallbacks. Include series rosters in the portrait e2e coverage.

**7. Production base-path behavior lacks a regression test**  
`site/e2e/hero-art.spec.ts:42–56`, `site/playwright.config.ts:30–35`

The test claiming base-path coverage builds at `/` and explicitly expects `/data/heroes/...`. It cannot detect a regression that strips `/deadlock-night-shift/`.

I independently verified that the current `assetHref` implementation resolves correctly with both trailing-slash variants of the production base.

**Fix:** Add a test with `BASE_URL=/deadlock-night-shift/` asserting the complete expected portrait, card and background URLs.

**8. Gallery fallback displays contradictory statistics**  
`site/src/pages/dev/components.astro:106–111`

The text-only example overrides picks to zero but retains the original pick rate. The rendered gallery shows **0 of 3 matches** alongside **100.0% pick rate**.

**Fix:** Supply a consistent zero-pick rate and interval, or use an entirely unavailable record. Assert the resulting values in the gallery test.

### Verification

- **134 targeted Python tests passed.**
- Validated all 141 catalogued fixture documents against their contracts.
- All 90 fixture images exactly match the referenced pinned files.
- All 167 pinned images decode as WebP and match their manifest dimensions.
- Generated TypeScript contracts match the schemas byte-for-byte.
- Production asset URL resolution, decorative alt text, focus styling, reserved image dimensions and footer attribution checked.
- Pinned artwork totals **4.47 MB**. The fixture copies reuse existing Git blobs. No repository-size concern.

I did not rerun the full browser or build suites because they generate files. The review remained read-only.