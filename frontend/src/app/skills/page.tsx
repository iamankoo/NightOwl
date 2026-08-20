"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { SkillEntry, SkillInput } from "@/lib/types";

const api = makeCrudClient<SkillEntry, SkillInput>("/api/skills");

const fields: FieldConfig[] = [
  { name: "name", label: "Skill", type: "text", required: true },
  { name: "category", label: "Category", type: "text" },
];

const emptyValues: FormValues = { name: "", category: "" };

function toFormValues(item: SkillEntry): FormValues {
  return { name: item.name, category: item.category ?? "" };
}

function fromFormValues(values: FormValues): SkillInput {
  return { name: values.name, category: values.category || null };
}

export default function SkillsPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Skills
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Individual skills, optionally grouped by category.
        </p>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Skills"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <span className="font-medium text-zinc-900 dark:text-zinc-100">
                {item.name}
              </span>
              {item.category && (
                <span className="ml-2 text-xs text-zinc-500">{item.category}</span>
              )}
            </div>
          )}
        />
      </div>
    </div>
  );
}
