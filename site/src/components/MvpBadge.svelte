<script lang="ts">
  /**
   * "MVP" badge (owner 2026-12-21). An estimated MVP says "est.": the game recorded none for that
   * match, so our formula chose it (glossary `mvps`). `label` "Series MVP" is for series.
   */
  interface Props {
    label?: 'MVP' | 'Series MVP';
    estimated?: boolean;
  }
  let { label = 'MVP', estimated = false }: Props = $props();
</script>

<span class="mvp-badge" class:estimated>{label}{estimated ? ' ' : ''}{#if estimated}<abbr title="Estimated: the game recorded no MVP for these matches">est.</abbr>{/if}</span>

<style>
  .mvp-badge {
    display: inline-flex;
    flex: none;
    align-items: center;
    gap: var(--space-1);
    height: 20px;
    padding: 0 var(--space-2);
    border: 1px solid var(--accent);
    border-radius: var(--radius-sm);
    background: var(--accent-tint);
    color: var(--accent);
    font-family: var(--font-body);
    font-size: var(--text-xs);
    font-weight: 700;
    line-height: 1;
    letter-spacing: var(--tracking-label);
    white-space: nowrap;
  }
  .estimated {
    border-style: dashed;
  }
  abbr {
    font-weight: 500;
    letter-spacing: 0;
    text-decoration: none;
  }
</style>
