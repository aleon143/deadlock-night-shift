/**
 * "On this page" bar (SectionNav.astro): which section link is current while the page scrolls.
 * Pure, so the rule is tested without a browser; the component's script measures and applies it.
 */
export interface SectionLink {
  /** Id of the section's heading (the link target). */
  id: string;
  label: string;
}

export interface SectionTop {
  id: string;
  /** Distance of the heading from the top of the viewport, in px. */
  top: number;
}

/**
 * The section being read: the last one whose heading has passed `line`. Null above the first one.
 *
 * `target` (the section last asked for by a link) wins where position alone cannot tell: between
 * sections side by side, and at the end of the page, where the last few headings never reach the line.
 */
export function currentSection(tops: readonly SectionTop[], line: number, atEnd: boolean, target: string | null): string | null {
  const passed = tops.filter((s) => s.top <= line);
  const lastTop = passed.at(-1)?.top ?? null;
  const asked = tops.find((s) => s.id === target);
  // At the end, a heading still on screen can be the one asked for; one scrolled past cannot.
  if (asked && (atEnd ? asked.top >= 0 : asked.top === lastTop)) return asked.id;
  if (atEnd) return tops.at(-1)?.id ?? null;
  return passed.find((s) => s.top === lastTop)?.id ?? null;
}

/** Drops the sections a page leaves out (`false`), keeping the order. */
export function sectionLinks(items: readonly (SectionLink | false)[]): SectionLink[] {
  return items.filter((s): s is SectionLink => s !== false);
}
