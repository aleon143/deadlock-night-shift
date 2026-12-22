/** Split a list for a "Show all N" disclosure: the first `visible` items show, the rest are folded away. */
export function splitVisible<T>(items: readonly T[], visible: number): { shown: T[]; rest: T[] } {
  return { shown: items.slice(0, visible), rest: items.slice(visible) };
}

/** The last `n` items of a list that is oldest first, newest first. */
export function latest<T>(items: readonly T[], n: number): T[] {
  return n <= 0 ? [] : items.slice(-n).reverse();
}
