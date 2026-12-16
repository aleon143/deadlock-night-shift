<script lang="ts">
  import type { Snippet } from 'svelte';

  interface Props {
    /** The term or control that owns the tooltip. */
    label: string;
    /** Tooltip body text (plain text so it can be announced). */
    text: string;
    /** Show a small "i" glyph after the label. */
    icon?: boolean;
    id: string;
    children?: Snippet;
  }
  let { label, text, icon = true, id, children }: Props = $props();
  let open = $state(false);

  // WCAG 1.4.13: Escape dismisses the tooltip wherever focus is, also when opened by hover.
  function onKeydown(e: KeyboardEvent) {
    if (e.key === 'Escape' && open) {
      open = false;
      e.stopPropagation();
    }
  }
</script>

<svelte:window onkeydown={onKeydown} />

<span
  class="tip"
  role="presentation"
  onmouseenter={() => (open = true)}
  onmouseleave={() => (open = false)}
>
  <button
    type="button"
    class="trigger"
    aria-describedby={id}
    onfocus={() => (open = true)}
    onblur={() => (open = false)}
  >
    {#if children}{@render children()}{:else}{label}{/if}
    {#if icon}
      <svg aria-hidden="true" viewBox="0 0 12 12" width="12" height="12">
        <circle cx="6" cy="6" r="5.25" fill="none" stroke="currentColor" stroke-width="1" />
        <path d="M6 5.2v3.3M6 3.4v.2" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
      </svg>
    {/if}
  </button>
  <span role="tooltip" {id} class="bubble" class:open>{text}</span>
</span>

<style>
  .tip {
    position: relative;
    display: inline-flex;
  }
  .trigger {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 0;
    background: none;
    border: 0;
    color: inherit;
    text-decoration: underline dotted var(--text-muted);
    text-underline-offset: 3px;
    cursor: help;
  }
  .trigger svg {
    color: var(--text-muted);
  }
  .bubble {
    position: absolute;
    left: 50%;
    bottom: calc(100% + 8px);
    z-index: var(--z-popover);
    width: max-content;
    max-width: 280px;
    padding: var(--space-2) var(--space-3);
    background: var(--surface-3);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    box-shadow: var(--lit-edge);
    color: var(--text);
    font-size: var(--text-xs);
    font-weight: 400;
    line-height: 1.45;
    text-transform: none;
    letter-spacing: 0;
    white-space: normal;
    opacity: 0;
    visibility: hidden;
    transform: translate(-50%, 4px);
    transition:
      opacity var(--duration-fast) var(--ease-out),
      transform var(--duration-fast) var(--ease-out),
      visibility 0s linear var(--duration-fast);
    pointer-events: none;
  }
  /* Transparent bridge over the gap to the trigger, so the pointer can move onto the bubble
     (WCAG 1.4.13 hoverable) without leaving the .tip hover area. */
  .bubble::before {
    content: '';
    position: absolute;
    left: 0;
    right: 0;
    top: 100%;
    height: 10px;
  }
  .bubble::after {
    content: '';
    position: absolute;
    left: 50%;
    top: 100%;
    width: 8px;
    height: 8px;
    background: var(--surface-3);
    border-right: 1px solid var(--border-strong);
    border-bottom: 1px solid var(--border-strong);
    transform: translate(-50%, -4px) rotate(45deg);
  }
  .bubble.open {
    opacity: 1;
    visibility: visible;
    transform: translate(-50%, 0);
    transition-delay: 0s;
    pointer-events: auto;
  }
</style>
