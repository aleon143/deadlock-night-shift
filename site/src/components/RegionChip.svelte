<script lang="ts">
  /**
   * A small bordered box naming a region ("EU", "NA", …), set before an event name or at the start
   * of a series card's meta line (owner 2026-12-20). The region is plain text, so it reads in order.
   */
  interface Props {
    region: string;
  }
  let { region }: Props = $props();
</script>

<span class="region-chip" data-region={region}>{region}</span>

<style>
  .region-chip {
    display: inline-flex;
    flex: none;
    align-items: center;
    height: 18px;
    padding: 0 6px;
    margin-right: var(--space-1);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-sm);
    background: var(--surface-3);
    color: var(--text);
    font-family: var(--font-body);
    font-size: var(--text-xs);
    font-weight: 700;
    line-height: 1;
    letter-spacing: var(--tracking-label);
    text-transform: none;
    white-space: nowrap;
    vertical-align: middle;
  }
</style>
