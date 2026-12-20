<script lang="ts">
  import type { PlayerMatchLine, Side, TeamRef } from '../fixtures/types';
  import { formatInt, formatSouls, formatDecimal } from '../lib/format';
  import { assetHref } from '../lib/nav';
  import EntityChip from './EntityChip.svelte';
  import SideBadge from './SideBadge.svelte';

  interface Props {
    side: Side;
    team: TeamRef;
    players: PlayerMatchLine[];
    won: boolean;
    /** Builds entity links; defaults to no links. */
    playerHref?: (accountId: number) => string;
    /** Link for the hero name under each handle. */
    heroHref?: (heroId: number) => string;
    teamHref?: string;
  }
  let { side, team, players, won, playerHref, heroHref, teamHref }: Props = $props();

  const totals = $derived(
    players.reduce(
      (t, p) => ({
        k: t.k + p.kills,
        d: t.d + p.deaths,
        a: t.a + p.assists,
        souls: t.souls + p.souls,
        damage: t.damage + p.damage,
      }),
      { k: 0, d: 0, a: 0, souls: 0, damage: 0 },
    ),
  );
  const sideName = $derived(side === 'amber' ? 'Amber' : 'Sapphire');
</script>

<section class="board {side}" data-outcome={won ? 'won' : 'lost'} aria-labelledby="sb-{side}">
  <header class="head">
    <div class="who">
      <EntityChip kind="team" name={team.name} teamTag={team.tag} href={teamHref} />
      <SideBadge {side} {won} size="sm" />
    </div>
    <p class="totals num" aria-label="Team totals">
      <span><b>{totals.k}</b>/<b>{totals.d}</b>/<b>{totals.a}</b> <span class="muted">K/D/A</span></span>
      <span><b>{formatSouls(totals.souls)}</b> <span class="muted">souls</span></span>
    </p>
  </header>
  <!-- Focusable so keyboard users can scroll a clipped scoreboard. -->
  <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
  <div class="scroll" tabindex="0" role="region" aria-label="{sideName} scoreboard, scrollable">
    <table>
      <caption id="sb-{side}" class="visually-hidden">{sideName} scoreboard: {team.name}{won ? ', winner' : ''}</caption>
      <thead>
        <tr>
          <th scope="col" class="sticky">Player</th>
          <th scope="col" class="r"><abbr title="Kills / Deaths / Assists">K/D/A</abbr></th>
          <th scope="col" class="r">Souls</th>
          <th scope="col" class="r"><abbr title="Souls per minute">Souls/min</abbr></th>
          <th scope="col" class="r">Damage</th>
          <th scope="col" class="r">Healing</th>
          <th scope="col" class="r"><abbr title="Last hits / Denies">LH/DN</abbr></th>
          <th scope="col" class="r"><abbr title="Level">Lvl</abbr></th>
        </tr>
      </thead>
      <tbody>
        {#each players as p (p.player.accountId)}
          <tr>
            <th scope="row" class="sticky">
              <EntityChip
                kind="hero"
                name={p.player.handle}
                sub={p.hero.name}
                portrait={assetHref(p.hero.portrait)}
                {side}
                href={playerHref?.(p.player.accountId)}
                subHref={heroHref?.(p.hero.id)}
              />
            </th>
            <td class="r">{p.kills}<span class="sep">/</span>{p.deaths}<span class="sep">/</span>{p.assists}</td>
            <td class="r">{formatInt(p.souls)}</td>
            <td class="r">{formatDecimal(p.soulsPerMin, 0)}</td>
            <td class="r">{formatInt(p.damage)}</td>
            <td class="r">{formatInt(p.healing)}</td>
            <td class="r">{p.lastHits}<span class="sep">/</span>{p.denies}</td>
            <td class="r">{p.level}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
</section>

<style>
  .board {
    --c: var(--amber);
    --tint: var(--amber-tint);
    min-width: 0;
    border: 1px solid var(--border);
    border-top: 2px solid var(--c);
    border-radius: var(--radius-md);
    background: var(--surface-1);
    box-shadow: var(--lit-edge);
  }
  .sapphire {
    --c: var(--sapphire);
    --tint: var(--sapphire-tint);
  }
  /* The result: a 4px green (winner) or red (loser) top border, a matching header wash and team
     name colour. The side tag and the "winner" caption stay, so colour is never the only cue. */
  .board[data-outcome='won'] {
    --r: var(--win);
    --r-tint: var(--win-tint);
  }
  .board[data-outcome='lost'] {
    --r: var(--loss);
    --r-tint: var(--loss-tint);
  }
  .board[data-outcome] {
    border-top: 4px solid var(--r);
  }
  .board[data-outcome] .head {
    background: linear-gradient(180deg, var(--r-tint), transparent);
  }
  .board[data-outcome] .who :global(a) {
    color: color-mix(in srgb, var(--r) 70%, var(--text));
  }
  .head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding: var(--space-3) var(--space-3);
    background: linear-gradient(180deg, var(--tint), transparent);
    border-bottom: 1px solid var(--border);
  }
  .who {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    font-size: var(--text-md);
    font-weight: 600;
  }
  .totals {
    display: flex;
    gap: var(--space-4);
    font-size: var(--text-sm);
  }
  .totals b {
    font-weight: 600;
  }
  .scroll {
    overflow-x: auto;
    border-radius: 0 0 var(--radius-md) var(--radius-md);
  }
  table {
    width: 100%;
    font-size: var(--text-sm);
  }
  th,
  td {
    height: 40px;
    padding: 0 var(--space-3);
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
    text-align: start;
  }
  thead th {
    height: 30px;
    background: var(--surface-2);
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text-muted);
  }
  abbr {
    text-decoration: none;
  }
  tbody tr:last-child > * {
    border-bottom: 0;
  }
  tbody tr:hover > * {
    background: var(--surface-2);
  }
  tbody th {
    font-weight: 500;
  }
  .r {
    text-align: end;
  }
  .sep {
    margin-inline: 1px;
    color: var(--text-muted);
  }
  .sticky {
    position: sticky;
    left: 0;
    background: var(--surface-1);
    box-shadow: inset -1px 0 0 var(--border);
  }
  thead .sticky {
    background: var(--surface-2);
  }
</style>
