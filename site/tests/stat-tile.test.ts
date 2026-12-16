import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import StatTile from '../src/components/StatTile.svelte';

describe('StatTile', () => {
  it('renders zero as a real value', () => {
    const { container } = render(StatTile, { label: 'Deaths', value: 0, unit: 'per game', n: 3 });
    const tile = container.querySelector('.tile');
    expect(tile?.getAttribute('data-state')).toBe('value');
    expect(container.querySelector('data.value')?.textContent).toBe('0');
    expect(container.querySelector('data.value')?.getAttribute('value')).toBe('0');
    expect(screen.queryByText('Unavailable')).toBeNull();
    expect(screen.getByText('per game')).toBeTruthy();
  });

  it('renders null as unavailable, distinct from zero', () => {
    const { container } = render(StatTile, {
      label: 'Mid boss control',
      value: null,
      unit: '%',
      unavailableReason: 'Not recorded for this event',
    });
    expect(container.querySelector('.tile')?.getAttribute('data-state')).toBe('unavailable');
    expect(container.querySelector('data.value')).toBeNull();
    expect(screen.getByText('Unavailable')).toBeTruthy();
    expect(screen.getByText('Not recorded for this event')).toBeTruthy();
    expect(container.textContent).not.toContain('0');
    // Unit is not shown next to a missing value.
    expect(screen.queryByText('%')).toBeNull();
  });

  it('treats NaN as unavailable', () => {
    const { container } = render(StatTile, { label: 'KDA', value: Number.NaN });
    expect(container.querySelector('.tile')?.getAttribute('data-state')).toBe('unavailable');
  });

  it('shows sample size, Wilson interval and low-sample flag in text', () => {
    render(StatTile, { label: 'Win rate', value: 71.4, display: '71.4', unit: '%', n: 7, interval: [0.359, 0.918], lowSample: true });
    expect(screen.getByText(/n = 7 games/)).toBeTruthy();
    expect(screen.getByText(/95% CI 35\.9% – 91\.8%/)).toBeTruthy();
    expect(screen.getByText(/Low sample/)).toBeTruthy();
  });

  it('carries a sign on deltas', () => {
    render(StatTile, { label: 'Dmg/min', value: 1004.4, digits: 1, delta: -61.5 });
    expect(screen.getByText(/−61\.5/)).toBeTruthy();
  });
});
