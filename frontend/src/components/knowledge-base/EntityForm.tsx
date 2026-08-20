import { inputClass, labelClass } from "@/components/profile/formStyles";
import type { FieldConfig, FormValues } from "./fieldTypes";

interface Props {
  fields: FieldConfig[];
  values: FormValues;
  onChange: (name: string, value: string) => void;
}

export default function EntityForm({ fields, values, onChange }: Props) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {fields.map((field) => {
        const value = values[field.name] ?? "";
        const wide = field.type === "textarea" || field.type === "list";
        return (
          <label
            key={field.name}
            className={`flex flex-col gap-1 ${wide ? "sm:col-span-2" : ""}`}
          >
            <span className={labelClass}>
              {field.label}
              {field.type === "list" && " (comma-separated)"}
            </span>
            {field.type === "textarea" ? (
              <textarea
                className={inputClass}
                value={value}
                onChange={(e) => onChange(field.name, e.target.value)}
                required={field.required}
              />
            ) : field.type === "select" ? (
              <select
                className={inputClass}
                value={value}
                onChange={(e) => onChange(field.name, e.target.value)}
              >
                {field.options?.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            ) : (
              <input
                className={inputClass}
                type={
                  field.type === "number"
                    ? "number"
                    : field.type === "date"
                      ? "date"
                      : "text"
                }
                value={value}
                onChange={(e) => onChange(field.name, e.target.value)}
                required={field.required}
              />
            )}
          </label>
        );
      })}
    </div>
  );
}
