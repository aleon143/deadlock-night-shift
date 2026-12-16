<script lang="ts">
  import type { Snippet } from 'svelte';

  interface Props {
    title?: string;
    message?: string;
    /** e.g. a "Clear filters" link or button. */
    action?: Snippet;
  }
  let { title = 'No results', message = 'Nothing matches the current filters.', action }: Props = $props();
</script>

<div class="state">
  <span class="glyph" aria-hidden="true"></span>
  <p class="title">{title}</p>
  <p class="message">{message}</p>
  {#if action}<div class="action">{@render action()}</div>{/if}
</div>

<style>
  .state {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--space-1);
    padding: var(--space-10) var(--space-6);
    text-align: center;
  }
  /* An empty plinth: hairline lozenge on a ruled line. */
  .glyph {
    position: relative;
    width: 96px;
    height: 20px;
    margin-bottom: var(--space-3);
    background: linear-gradient(90deg, transparent, var(--border) 20%, var(--border) 80%, transparent) center / 100% 1px no-repeat;
  }
  .glyph::after {
    content: '';
    position: absolute;
    left: 50%;
    top: 50%;
    width: 10px;
    height: 10px;
    border: 1px solid var(--border-strong);
    background: var(--surface-1);
    transform: translate(-50%, -50%) rotate(45deg);
  }
  .title {
    font-weight: 600;
    color: var(--text);
  }
  .message {
    max-width: 44ch;
    color: var(--text-muted);
  }
  .action {
    margin-top: var(--space-3);
  }
</style>
