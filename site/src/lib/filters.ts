/** Filter definitions shared by FilterBar and pages (serializable). */
import type { ParamSchema } from './url-state';

export interface FilterOption {
  value: string;
  label: string;
  /** Heading the option is listed under (`<optgroup>`); options of one group sit together. */
  group?: string;
}

export interface FilterDef {
  /** URL query param name. */
  key: string;
  label: string;
  /** First option is the default ("All …"), stored as an absent param. */
  options: FilterOption[];
}

export function schemaFromFilters(filters: readonly FilterDef[]): ParamSchema {
  const schema: ParamSchema = {};
  for (const f of filters) {
    schema[f.key] = {
      type: 'enum',
      values: f.options.map((o) => o.value),
      default: f.options[0]?.value ?? '',
    };
  }
  return schema;
}

/** Name of the window event FilterBar fires after the URL changes. */
export const FILTER_EVENT = 'dlns:filters';
