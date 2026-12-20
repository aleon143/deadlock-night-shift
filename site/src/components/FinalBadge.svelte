<script lang="ts">
  /**
   * Gold "★ Grand final" badge for a region's grand final (stage `finals`, owner 2026-12-20).
   * `label` "Final" is the short form for table cells. The star is decorative; the text names it.
   */
  interface Props {
    label?: 'Grand final' | 'Final';
  }
  let { label = 'Grand final' }: Props = $props();
</script>

<span class="final-badge"><span class="star" aria-hidden="true">★</span>{label}</span>

<style>
  .final-badge {
    display: inline-flex;
    flex: none;
    align-items: center;
    align-self: flex-start;
    gap: var(--space-1);
    height: 20px;
    padding: 0 var(--space-2);
    border-radius: var(--radius-sm);
    background: var(--warning);
    color: var(--bg);
    font-family: var(--font-body);
    font-size: var(--text-xs);
    font-weight: 800;
    line-height: 1;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    white-space: nowrap;
  }
  .star {
    font-size: 1.05em;
  }
</style>
