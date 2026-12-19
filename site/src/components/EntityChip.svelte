<script lang="ts">
  import type { Side } from '../fixtures/types';

  interface Props {
    name: string;
    href?: string;
    kind?: 'hero' | 'player' | 'team';
    /** Official hero portrait URL. null/undefined → text initials fallback. */
    portrait?: string | null;
    /** Team text badge shown after the name, e.g. "FCS". */
    teamTag?: string;
    teamName?: string;
    /** Team logo URL (kind "team"); null/undefined or a failed load → the text badge. */
    logo?: string | null;
    side?: Side;
    /** Secondary line, e.g. hero name under a player handle. */
    sub?: string;
    /** Link for the secondary line's entity (the hero under a player handle), on the portrait. */
    subHref?: string;
    /** Lifted hero colour for the portrait ring; null/undefined → neutral fallback ring. */
    hue?: string | null;
  }
  let { name, href, kind = 'player', portrait = null, teamTag, teamName, logo = null, side, sub, subHref, hue = null }: Props = $props();

  let failed = $state(false);
  const initials = $derived(
    name
      .replace(/&/g, ' ')
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() ?? '')
      .join(''),
  );
  const showPortrait = $derived(kind === 'hero' || portrait);
  const subInitials = $derived((sub ?? '').slice(0, 2).toUpperCase());
</script>

<span class="chip" class:has-sub={sub}>
  {#if kind === 'team' && logo && !failed}
    <span class="team-logo" aria-hidden="true">
      <img src={logo} alt="" width="24" height="24" loading="lazy" onerror={() => (failed = true)} />
    </span>
  {:else if kind === 'team'}
    <span class="team-badge" aria-hidden="true">{teamTag ?? initials}</span>
  {:else if showPortrait && sub && subHref}
    <a class="portrait {side ?? ''}" style:--ring={hue ?? undefined} href={subHref} title={`${sub} hero page`}>
      {#if portrait && !failed}
        <img src={portrait} alt="" width="32" height="32" loading="lazy" onerror={() => (failed = true)} />
      {:else}
        <span class="initials" aria-hidden="true">{subInitials}</span>
      {/if}
      <span class="visually-hidden">{sub}</span>
    </a>
  {:else if showPortrait}
    <span class="portrait {side ?? ''}" style:--ring={hue ?? undefined} aria-hidden="true">
      {#if portrait && !failed}
        <img src={portrait} alt="" width="32" height="32" loading="lazy" onerror={() => (failed = true)} />
      {:else}
        <span class="initials">{initials}</span>
      {/if}
    </span>
  {/if}
  <span class="text">
    {#if href}
      <a class="entity name" {href}>{name}</a>
    {:else}
      <span class="name">{name}</span>
    {/if}
    {#if sub}<span class="sub">{sub}</span>{/if}
  </span>
  {#if teamTag && kind !== 'team'}
    <span class="tag" title={teamName}>
      <span class="visually-hidden">Team </span>{teamTag}
    </span>
  {/if}
</span>

<style>
  .chip {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
    max-width: 100%;
    vertical-align: middle;
  }
  .portrait {
    flex: none;
    position: relative;
    width: var(--portrait-size);
    height: var(--portrait-size);
    border-radius: var(--radius-sm);
    background: linear-gradient(160deg, var(--surface-3), var(--surface-2));
    border: 1px solid var(--border);
    /* 2 px ring outside the box in the hero colour (neutral when unknown). */
    --ring-shadow: 0 0 0 2px var(--ring, var(--hero-fallback));
    box-shadow: var(--ring-shadow);
    overflow: hidden;
  }
  a.portrait {
    display: block;
  }
  a.portrait:hover {
    border-color: var(--border-strong);
  }
  .portrait.amber {
    box-shadow: inset 0 -2px 0 var(--amber), var(--ring-shadow);
  }
  .portrait.sapphire {
    box-shadow: inset 0 -2px 0 var(--sapphire), var(--ring-shadow);
  }
  /* The side stripe above outranks the global :focus-visible ring, so linked portraits restate
     the ring and keep the stripe (Codex phase 4 r1). */
  a.portrait:focus-visible {
    box-shadow: var(--focus-ring), var(--ring-shadow);
  }
  a.portrait.amber:focus-visible {
    box-shadow: inset 0 -2px 0 var(--amber), var(--focus-ring), var(--ring-shadow);
  }
  a.portrait.sapphire:focus-visible {
    box-shadow: inset 0 -2px 0 var(--sapphire), var(--focus-ring), var(--ring-shadow);
  }
  .portrait img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  .initials {
    display: grid;
    place-items: center;
    height: 100%;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.02em;
    color: var(--text-muted);
  }
  .team-badge {
    flex: none;
    display: grid;
    place-items: center;
    min-width: 34px;
    height: var(--portrait-size);
    padding: 0 4px;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-sm);
    font-size: 10px;
    font-weight: 700;
    letter-spacing: var(--tracking-label);
    color: var(--text);
    background: var(--surface-2);
  }
  /* Logo on --surface-2 so white and grey marks stay visible on the dark theme; same box height
     as the text badge, so a row never changes height when a logo is missing. */
  .team-logo {
    flex: none;
    display: grid;
    place-items: center;
    width: var(--portrait-size);
    height: var(--portrait-size);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-sm);
    background: var(--surface-2);
  }
  .team-logo img {
    width: 24px;
    height: 24px;
    object-fit: contain;
  }
  .text {
    display: flex;
    flex-direction: column;
    min-width: 0;
    line-height: 1.25;
  }
  .name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-weight: 500;
  }
  .sub {
    font-size: var(--text-xs);
    color: var(--text-muted);
    white-space: nowrap;
  }
  .tag {
    flex: none;
    padding: 1px 5px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    color: var(--text-muted);
  }
</style>
