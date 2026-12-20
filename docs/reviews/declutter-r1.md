**P2 — `site/src/pages/team/[id].astro:127` — The recent-patches table misstates its scope.**  
The preview inherits the full table’s “Every game with both teams and sides known” note. On Cloud9, the five visible patches cover 23 games, while the full 22 patches cover 159. The misleading note is also announced through `aria-describedby`.

**Smallest fix:** Give the preview a distinct note identifying the latest five patches. Keep the existing note on the full table.

**P2 — `site/e2e/declutter.spec.ts:18,53` — CI skips both long-list disclosure tests.**  
The committed fixtures contain at most four series and one patch per team. Consequently, removing the older-series disclosure entirely or displaying the oldest five patches would still pass CI. The slicing unit tests cannot detect either page-level regression.

**Smallest fix:** Add a deterministic fixture with at least seven series and six patches. Assert the visible identities and ordering against the fixture, then expand both disclosures and verify all entries remain accessible.