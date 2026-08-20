"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { LanguageEntry, LanguageInput } from "@/lib/types";

const api = makeCrudClient<LanguageEntry, LanguageInput>("/api/languages");

const fields: FieldConfig[] = [
  { name: "language", label: "Language", type: "text", required: true },
  { name: "proficiency", label: "Overall proficiency", type: "text" },
  { name: "reading", label: "Reading", type: "text" },
  { name: "writing", label: "Writing", type: "text" },
  { name: "speaking", label: "Speaking", type: "text" },
];

const emptyValues: FormValues = {
  language: "",
  proficiency: "",
  reading: "",
  writing: "",
  speaking: "",
};

function toFormValues(item: LanguageEntry): FormValues {
  return {
    language: item.language,
    proficiency: item.proficiency ?? "",
    reading: item.reading ?? "",
    writing: item.writing ?? "",
    speaking: item.speaking ?? "",
  };
}

function fromFormValues(values: FormValues): LanguageInput {
  return {
    language: values.language,
    proficiency: values.proficiency || null,
    reading: values.reading || null,
    writing: values.writing || null,
    speaking: values.speaking || null,
  };
}

export default function LanguagesPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Languages</h1>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Languages"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <span className="font-medium text-zinc-900 dark:text-zinc-100">
                {item.language}
              </span>
              {item.proficiency && (
                <span className="ml-2 text-xs text-zinc-500">{item.proficiency}</span>
              )}
            </div>
          )}
        />
      </div>
    </div>
  );
}
