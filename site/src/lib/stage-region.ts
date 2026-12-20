/**
 * Region chips and the grand-final highlight (owner 2026-12-20). Each weekly event has, per
 * region, a challenger series and a finals series; the finals is that region's grand final.
 * Stage `other` (weeks without stage data) and unknown stages are never highlighted.
 */
import type { Region, Stage } from './contracts.gen';

/** True for the series (or a game of the series) that decides a region's event: stage `finals`. */
export function isGrandFinal(stage: Stage | null | undefined): boolean {
  return stage === 'finals';
}

/** Regions to draw as chips: nulls dropped, duplicates removed, first-seen order kept. */
export function regionChips(regions: readonly (Region | null | undefined)[]): Region[] {
  const out: Region[] = [];
  for (const region of regions) {
    if (region && !out.includes(region)) out.push(region);
  }
  return out;
}
