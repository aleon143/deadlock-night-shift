<script lang="ts">
  import type { Snippet } from 'svelte';

  interface Tab {
    id: string;
    label: string;
    /** Optional count shown after the label. */
    count?: number;
  }
  interface Props {
    tabs: Tab[];
    /** Accessible name of the tab list. */
    label: string;
    selected?: string;
    /** Panels arrive as snippets named after each tab id (Astro named slots). */
    [panel: string]: unknown;
  }
  let { tabs, label, selected, ...panels }: Props = $props();

  // svelte-ignore state_referenced_locally
  let current = $state(selected ?? tabs[0]?.id ?? '');
  const uid = $props.id();
  let buttons: HTMLButtonElement[] = $state([]);

  function select(i: number, focus = true) {
    const tab = tabs[(i + tabs.length) % tabs.length];
    if (!tab) return;
    current = tab.id;
    if (focus) buttons[(i + tabs.length) % tabs.length]?.focus();
  }

  // Automatic activation: arrow keys move focus and select (WAI-ARIA APG).
  function onKeydown(e: KeyboardEvent, i: number) {
    const keys: Record<string, number> = {
      ArrowRight: i + 1,
      ArrowLeft: i - 1,
      Home: 0,
      End: tabs.length - 1,
    };
    const target = keys[e.key];
    if (target !== undefined) {
      e.preventDefault();
      select(target);
    }
  }

  function snippet(id: string): Snippet | undefined {
    const s = panels[id];
    return typeof s === 'function' ? (s as Snippet) : undefined;
  }
</script>

<div class="tabs">
  <div class="list" role="tablist" aria-label={label}>
    {#each tabs as tab, i (tab.id)}
      <button
        bind:this={buttons[i]}
        type="button"
        role="tab"
        id="{uid}-tab-{tab.id}"
        aria-selected={current === tab.id}
        aria-controls="{uid}-panel-{tab.id}"
        tabindex={current === tab.id ? 0 : -1}
        onclick={() => select(i, false)}
        onkeydown={(e) => onKeydown(e, i)}
      >
        {tab.label}
        {#if tab.count !== undefined}<span class="count num">{tab.count}</span>{/if}
      </button>
    {/each}
  </div>
  {#each tabs as tab (tab.id)}
    {@const body = snippet(tab.id)}
    <div
      role="tabpanel"
      id="{uid}-panel-{tab.id}"
      aria-labelledby="{uid}-tab-{tab.id}"
      tabindex="0"
      hidden={current !== tab.id}
      class="panel"
    >
      {#if body}{@render body()}{/if}
    </div>
  {/each}
</div>

<style>
  .list {
    display: flex;
    gap: var(--space-1);
    border-bottom: 1px solid var(--border);
    overflow-x: auto;
  }
  [role='tab'] {
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    height: 36px;
    padding: 0 var(--space-3);
    background: none;
    border: 0;
    color: var(--text-muted);
    font-size: var(--text-sm);
    font-weight: 500;
    white-space: nowrap;
    transition: color var(--duration-fast) var(--ease-out);
  }
  [role='tab']:hover {
    color: var(--text);
  }
  [role='tab']::after {
    content: '';
    position: absolute;
    left: var(--space-2);
    right: var(--space-2);
    bottom: -1px;
    height: 2px;
    background: var(--accent);
    box-shadow: 0 0 8px 1px var(--glow);
    opacity: 0;
    transform: scaleX(0.6);
    transition:
      opacity var(--duration-slow) var(--ease-out),
      transform var(--duration-slow) var(--ease-out);
  }
  [role='tab'][aria-selected='true'] {
    color: var(--text);
  }
  [role='tab'][aria-selected='true']::after {
    opacity: 1;
    transform: scaleX(1);
  }
  .count {
    padding: 0 5px;
    border-radius: var(--radius-sm);
    background: var(--surface-2);
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .panel {
    padding-top: var(--space-4);
  }
  .panel:focus-visible {
    box-shadow: none;
    outline: 1px dashed var(--border-strong);
    outline-offset: 4px;
  }
</style>
