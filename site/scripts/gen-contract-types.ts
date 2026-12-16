/**
 * Generates `src/lib/contracts.gen.ts` from the JSON Schemas in `contracts/`.
 *
 * The pipeline validates every exported file against these schemas, so deriving the frontend
 * types from the same files keeps both sides on one definition (plan §17). The generator is
 * small on purpose: it supports exactly the keywords the contracts use and throws on anything
 * else, so a new schema construct can never be silently typed as something looser.
 *
 * Run with `npm run gen:types`. `tests/contracts-gen.test.ts` fails when the committed file
 * no longer matches the schemas.
 */
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const SITE_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const CONTRACTS_DIR = resolve(SITE_DIR, '..', 'contracts');
export const OUTPUT_PATH = join(SITE_DIR, 'src', 'lib', 'contracts.gen.ts');

const SCHEMA_SUFFIX = '.schema.json';
const DEFS_FILE = `defs${SCHEMA_SUFFIX}`;

interface SchemaNode {
  $ref?: string;
  $defs?: Record<string, SchemaNode>;
  type?: string | string[];
  const?: unknown;
  enum?: unknown[];
  anyOf?: SchemaNode[];
  properties?: Record<string, SchemaNode>;
  required?: string[];
  additionalProperties?: unknown;
  items?: SchemaNode;
  description?: string;
  if?: SchemaNode;
  then?: SchemaNode;
  else?: SchemaNode;
  not?: SchemaNode;
}

/** Keywords that shape the emitted type. */
const TYPE_KEYWORDS = new Set([
  '$ref',
  'type',
  'const',
  'enum',
  'anyOf',
  'properties',
  'required',
  'additionalProperties',
  'items',
  'if',
  'then',
  'else',
]);

/**
 * Keywords that constrain values without changing the TypeScript type (ranges, patterns) or
 * that only annotate. `unevaluatedProperties: false` closes a page schema over its
 * `payload_base` reference, which an intersection type already expresses.
 */
const IGNORED_KEYWORDS = new Set([
  '$schema',
  '$id',
  '$defs',
  'title',
  'description',
  'x-export-path',
  'minimum',
  'maximum',
  'pattern',
  'format',
  'minItems',
  'maxItems',
  'unevaluatedProperties',
]);

function fail(where: string, message: string): never {
  throw new Error(`gen-contract-types: ${where}: ${message}`);
}

/** `scope_dimensions` or `facts-player-match` → `ScopeDimensions`, `FactsPlayerMatch`. */
function pascalCase(name: string): string {
  return name
    .split(/[-_]/)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join('');
}

function docComment(description: string | undefined, indent: string): string {
  return description ? `${indent}/** ${description.replaceAll('*/', '*\\/')} */\n` : '';
}

/** Parenthesises anything but a plain name so that `[]` binds to the whole type. */
function arrayOf(type: string): string {
  return /^\w+$/.test(type) ? `${type}[]` : `(${type})[]`;
}

/** A literal type; strings use the single quotes of the hand-written site code. */
function literal(value: unknown): string {
  if (typeof value === 'string' && /^[\w .:-]*$/.test(value)) return `'${value}'`;
  return JSON.stringify(value);
}

function isNullType(node: SchemaNode): boolean {
  return node.type === 'null';
}

/** The same schema with the `null` alternative removed. */
function withoutNull(node: SchemaNode, where: string): SchemaNode {
  if (Array.isArray(node.type)) {
    return { ...node, type: node.type.filter((t) => t !== 'null') };
  }
  if (node.anyOf) {
    return { ...node, anyOf: node.anyOf.filter((member) => !isNullType(member)) };
  }
  return fail(where, 'expected a nullable schema (anyOf or type list with null)');
}

class Generator {
  private readonly defs: Record<string, SchemaNode>;

  constructor(defs: Record<string, SchemaNode>) {
    this.defs = defs;
  }

  /** The TypeScript type expression for one schema node. */
  render(node: SchemaNode, where: string, indent = ''): string {
    for (const keyword of Object.keys(node)) {
      if (!TYPE_KEYWORDS.has(keyword) && !IGNORED_KEYWORDS.has(keyword)) {
        fail(where, `unsupported keyword "${keyword}"`);
      }
    }
    const parts: string[] = [];
    if (node.$ref !== undefined) parts.push(pascalCase(this.refTarget(node.$ref, where)));
    const shape = this.renderShape(node, where, indent);
    if (shape !== null) parts.push(shape);
    if (parts.length === 0) fail(where, 'schema has no type information');
    return parts.join(' & ');
  }

  /** The `$defs` key a reference points at; every reference in the contracts goes to defs. */
  private refTarget(ref: string, where: string): string {
    const match = /^(?:defs\.schema\.json)?#\/\$defs\/([a-z0-9_]+)$/.exec(ref);
    const name = match?.[1];
    if (name === undefined || !(name in this.defs)) fail(where, `cannot resolve $ref "${ref}"`);
    return name;
  }

  /** The part of a node described by its own keywords (everything except `$ref`). */
  private renderShape(node: SchemaNode, where: string, indent: string): string | null {
    if ('const' in node) return literal(node.const);
    if (node.enum) return node.enum.map(literal).join(' | ');
    if (node.anyOf) {
      return node.anyOf.map((member, i) => this.render(member, `${where}/anyOf/${i}`, indent)).join(' | ');
    }
    if (node.type === undefined) {
      return node.properties ? this.renderObject(node, where, indent) : null;
    }
    const types = Array.isArray(node.type) ? node.type : [node.type];
    return types.map((type) => this.renderPrimitive(type, node, where, indent)).join(' | ');
  }

  private renderPrimitive(type: string, node: SchemaNode, where: string, indent: string): string {
    switch (type) {
      case 'string':
      case 'boolean':
      case 'null':
        return type;
      case 'integer':
      case 'number':
        return 'number';
      case 'array':
        if (!node.items) fail(where, 'array without items');
        return arrayOf(this.render(node.items, `${where}/items`, indent));
      case 'object':
        return node.if ? this.renderConditional(node, where, indent) : this.renderObject(node, where, indent);
      default:
        return fail(where, `unsupported type "${type}"`);
    }
  }

  /**
   * An object literal type. `forbidden` lists properties the schema rules out (`not: required`);
   * they are emitted as `key?: never` so the two branches of a conditional discriminate.
   */
  private renderObject(
    node: SchemaNode,
    where: string,
    indent: string,
    forbidden: readonly string[] = [],
  ): string {
    // Only page payloads may stay open: they extend payload_base and are closed by
    // unevaluatedProperties. Every other object must be closed, as the emitted type is.
    if (node.additionalProperties !== false && node.$ref === undefined && where !== '$defs/payload_base') {
      fail(where, 'object must set additionalProperties: false');
    }
    const properties = node.properties ?? {};
    // A property the referenced base already requires stays required when it is narrowed here.
    const inherited =
      node.$ref === undefined ? [] : (this.defs[this.refTarget(node.$ref, where)]?.required ?? []);
    const required = new Set([...(node.required ?? []), ...inherited]);
    for (const key of node.required ?? []) {
      if (!(key in properties)) fail(where, `required "${key}" is not a property`);
    }
    const inner = `${indent}  `;
    const lines = Object.entries(properties).map(([key, child]) => {
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) fail(where, `property "${key}" is not an identifier`);
      const doc = docComment(child.description, inner);
      if (forbidden.includes(key)) return `${doc}${inner}${key}?: never;\n`;
      const optional = required.has(key) ? '' : '?';
      return `${doc}${inner}${key}${optional}: ${this.render(child, `${where}/${key}`, inner)};\n`;
    });
    return `{\n${lines.join('')}${indent}}`;
  }

  /**
   * The contracts' "unavailable is not zero" convention:
   *
   *     if   { properties: { value: { type: null } } }
   *     then { required: [unavailable_reason], properties?: { interval: { type: null } } }
   *     else { not: { required: [unavailable_reason] } }
   *
   * becomes a union discriminated on the nullable property, so code that reads a value must
   * first rule out the unavailable case, and code that builds one cannot attach a reason to a
   * real value.
   */
  private renderConditional(node: SchemaNode, where: string, indent: string): string {
    const condition = Object.entries(node.if?.properties ?? {});
    const forbidden = node.else?.not?.required;
    const [discriminant, test] = condition[0] ?? [];
    if (
      condition.length !== 1 ||
      discriminant === undefined ||
      test === undefined ||
      !isNullType(test) ||
      Object.keys(node.if ?? {}).length !== 1 ||
      !node.then?.required ||
      !forbidden ||
      Object.keys(node.else ?? {}).length !== 1
    ) {
      fail(where, 'if/then/else does not follow the unavailable-value convention');
    }
    const properties = node.properties ?? {};
    const required = node.required ?? [];
    const valueSchema = properties[discriminant];
    // An absent property also satisfies `if`, so the convention needs the discriminant required.
    if (valueSchema === undefined || !required.includes(discriminant)) {
      fail(where, `discriminant "${discriminant}" must be a required property`);
    }
    const base: SchemaNode = { ...node };
    delete base.if;
    delete base.then;
    delete base.else;
    const unavailable: SchemaNode = {
      ...base,
      properties: {
        ...properties,
        ...node.then.properties,
        [discriminant]: { type: 'null', description: valueSchema.description },
      },
      required: [...new Set([...required, ...node.then.required])],
    };
    const available: SchemaNode = {
      ...base,
      properties: { ...properties, [discriminant]: withoutNull(valueSchema, `${where}/${discriminant}`) },
    };
    return [
      this.renderObject(unavailable, where, indent),
      this.renderObject(available, where, indent, forbidden),
    ].join(' | ');
  }
}

function readSchema(file: string): SchemaNode {
  return JSON.parse(readFileSync(join(CONTRACTS_DIR, file), 'utf8')) as SchemaNode;
}

/** The full text of `contracts.gen.ts` for the schemas currently in `contracts/`. */
export function renderContractTypes(): string {
  const defs = readSchema(DEFS_FILE).$defs ?? fail(DEFS_FILE, 'missing $defs');
  const generator = new Generator(defs);
  const declarations: string[] = [];
  const seen = new Set<string>();
  const declare = (name: string, node: SchemaNode, where: string): void => {
    if (seen.has(name)) fail(where, `type name "${name}" is already taken`);
    seen.add(name);
    const doc = docComment(node.description, '');
    declarations.push(`${doc}export type ${name} = ${generator.render(node, where)};\n`);
  };

  for (const [name, node] of Object.entries(defs)) declare(pascalCase(name), node, `$defs/${name}`);
  const contractFiles = readdirSync(CONTRACTS_DIR)
    .filter((file) => file.endsWith(SCHEMA_SUFFIX) && file !== DEFS_FILE)
    .sort();
  for (const file of contractFiles) {
    const contract = file.slice(0, -SCHEMA_SUFFIX.length);
    declare(pascalCase(contract), readSchema(file), contract);
  }

  const header =
    '// Generated by scripts/gen-contract-types.ts from contracts/*.schema.json.\n' +
    '// Do not edit: change the schema and run `npm run gen:types`.\n';
  return `${header}\n${declarations.join('\n')}`;
}

if (import.meta.main) {
  writeFileSync(OUTPUT_PATH, renderContractTypes());
  console.log(`wrote ${OUTPUT_PATH}`);
}
