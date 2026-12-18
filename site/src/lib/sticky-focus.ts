/**
 * Keeps keyboard focus clear of a table's sticky first column (Codex phase 6 r1, WCAG 2.4.11).
 *
 * When focus moves to a cell that scrolls sideways, browsers scroll it into the container's
 * view but not out from under the sticky column, so on a phone the focused link or sort button
 * can sit behind it. One document-level listener covers every DataTable, hydrated or static.
 */

/** How far to scroll left so `target` starts at the sticky column's edge; 0 when it is clear. */
export function stickyOverlap(stickyRight: number, targetLeft: number): number {
  return Math.max(0, stickyRight - targetLeft);
}

function onFocusIn(event: FocusEvent): void {
  const target = event.target;
  if (!(target instanceof HTMLElement) || target.closest('.sticky-col')) return;
  const scroller = target.closest<HTMLElement>('.scroll');
  if (!scroller || scroller === target) return;
  const sticky = scroller.querySelector<HTMLElement>('thead .sticky-col, tbody .sticky-col');
  if (!sticky) return;
  const overlap = stickyOverlap(sticky.getBoundingClientRect().right, target.getBoundingClientRect().left);
  if (overlap > 0) scroller.scrollLeft -= overlap;
}

/** Install the listener once per page. */
export function installStickyFocus(doc: Document = document): void {
  doc.addEventListener('focusin', onFocusIn);
}
