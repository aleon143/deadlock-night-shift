// Prints the median Lighthouse numbers per URL from .lighthouseci/lhr-*.json (after `lhci collect`),
// as a Markdown table for docs/performance.md. Usage: node scripts/lhci-summary.mjs [dir]
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const dir = process.argv[2] ?? '.lighthouseci';
const byUrl = new Map();
for (const f of readdirSync(dir).filter((n) => /^lhr-.*\.json$/.test(n))) {
  const lhr = JSON.parse(readFileSync(join(dir, f), 'utf8'));
  const path = new URL(lhr.requestedUrl).pathname;
  const items = lhr.audits['resource-summary'].details.items;
  const size = (type) => items.find((i) => i.resourceType === type)?.transferSize ?? 0;
  const run = {
    lcp: lhr.audits['largest-contentful-paint'].numericValue,
    js: size('script'),
    total: size('total'),
    perf: lhr.categories.performance?.score,
    a11y: lhr.categories.accessibility?.score,
  };
  byUrl.set(path, [...(byUrl.get(path) ?? []), run]);
}
const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
console.log('| Page | JS (KB gz) | Total (KB) | LCP (ms) | Perf | A11y | Runs |');
console.log('|---|---:|---:|---:|---:|---:|---:|');
for (const [path, runs] of [...byUrl].sort()) {
  const m = (k) => median(runs.map((r) => r[k]));
  console.log(
    `| \`${path}\` | ${(m('js') / 1024).toFixed(1)} | ${(m('total') / 1024).toFixed(1)} | ` +
      `${Math.round(m('lcp'))} | ${m('perf')} | ${m('a11y')} | ${runs.length} |`,
  );
}
