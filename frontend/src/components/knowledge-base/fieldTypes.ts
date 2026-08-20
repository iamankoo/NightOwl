export type FieldType = "text" | "textarea" | "number" | "date" | "list" | "select";

export interface FieldOption {
  value: string;
  label: string;
}

export interface FieldConfig {
  name: string;
  label: string;
  type: FieldType;
  options?: FieldOption[];
  required?: boolean;
}

/** Plain string form state - every input is string-based; conversion to
 * the typed API payload happens at submit time via fromFormValues. */
export type FormValues = Record<string, string>;
