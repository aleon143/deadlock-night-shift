<script lang="ts">
  interface Props {
    title?: string;
    message: string;
    /** e.g. "8 of 11 games" */
    coverage?: string;
  }
  let { title = 'Partial data', message, coverage }: Props = $props();
</script>

<div class="notice" role="note">
  <svg class="icon" aria-hidden="true" viewBox="0 0 12 12" width="14" height="14">
    <path d="M6 1 11 10.5H1Z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round" />
    <path d="M6 4.5v3M6 8.8v.2" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
  </svg>
  <p>
    <strong>{title}{coverage ? ` · ${coverage}` : ''}.</strong>
    <span class="muted">{message}</span>
  </p>
</div>

<style>
  .notice {
    display: flex;
    align-items: flex-start;
    gap: var(--space-2);
    padding: var(--space-2) var(--space-3);
    border: 1px solid rgb(233 214 107 / 0.3);
    border-left: 3px solid var(--warning);
    border-radius: var(--radius-md);
    background: var(--warning-tint);
    font-size: var(--text-sm);
  }
  .icon {
    flex: none;
    color: var(--warning);
    margin-top: 3px;
  }
  strong {
    color: var(--warning);
    font-weight: 600;
  }
</style>
