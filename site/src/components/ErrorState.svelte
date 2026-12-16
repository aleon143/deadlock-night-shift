<script lang="ts">
  interface Props {
    title?: string;
    message?: string;
    /** Technical detail, e.g. the file that failed to load. */
    detail?: string;
    retryHref?: string;
  }
  let {
    title = 'Could not load this data',
    message = 'The data file failed to load. Reload the page to try again.',
    detail,
    retryHref,
  }: Props = $props();
</script>

<div class="state" role="alert">
  <svg class="icon" aria-hidden="true" viewBox="0 0 20 20" width="20" height="20">
    <circle cx="10" cy="10" r="8.5" fill="none" stroke="currentColor" stroke-width="1.5" />
    <path d="M10 5.5v5.5M10 13.8v.4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
  </svg>
  <div>
    <p class="title">{title}</p>
    <p class="message">{message}</p>
    {#if detail}<p class="detail"><code>{detail}</code></p>{/if}
    {#if retryHref}<a class="retry" href={retryHref}>Reload</a>{/if}
  </div>
</div>

<style>
  .state {
    display: flex;
    gap: var(--space-3);
    padding: var(--space-4);
    border: 1px solid rgb(255 107 107 / 0.4);
    border-left-width: 3px;
    border-radius: var(--radius-md);
    background: var(--negative-tint);
  }
  .icon {
    flex: none;
    color: var(--negative);
    margin-top: 1px;
  }
  .title {
    font-weight: 600;
  }
  .message,
  .detail {
    color: var(--text-muted);
  }
  .detail {
    margin-top: var(--space-1);
    font-size: var(--text-xs);
  }
  .retry {
    display: inline-block;
    margin-top: var(--space-2);
  }
</style>
