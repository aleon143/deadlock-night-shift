/**
 * Publishes every JSON Schema of `contracts/` at `/contracts/<name>.schema.json`, the URL in
 * each schema's `$id`, so the public exports (data/index.json) link to schemas that resolve.
 */
import { readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { APIRoute, GetStaticPaths } from 'astro';

const CONTRACTS_DIR = resolve(process.cwd(), '..', 'contracts');

export const getStaticPaths: GetStaticPaths = () =>
  readdirSync(CONTRACTS_DIR)
    .filter((name) => name.endsWith('.schema.json'))
    .sort()
    .map((file) => ({ params: { file } }));

export const GET: APIRoute = ({ params }) =>
  new Response(readFileSync(resolve(CONTRACTS_DIR, String(params.file)), 'utf-8'), {
    headers: { 'Content-Type': 'application/schema+json' },
  });
