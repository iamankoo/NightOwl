"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { ExtracurricularEntry, ExtracurricularInput } from "@/lib/types";

const api = makeCrudClient<ExtracurricularEntry, ExtracurricularInput>("/api/extracurriculars");

const fields: FieldConfig[] = [
  { name: "organization", label: "Organization", type: "text", required: true },
  { name: "role", label: "Role", type: "text" },
  { name: "activity", label: "Activity", type: "text" },
  { name: "start_date", label: "Start date", type: "text" },
  { name: "end_date", label: "End date", type: "text" },
  { name: "responsibilities", label: "Responsibilities", type: "textarea" },
  { name: "achievements", label: "Achievements", type: "textarea" },
];

const emptyValues: FormValues = {
  organization: "",
  role: "",
  activity: "",
  start_date: "",
  end_date: "",
  responsibilities: "",
  achievements: "",
};

function toFormValues(item: ExtracurricularEntry): FormValues {
  return {
    organization: item.organization,
    role: item.role ?? "",
    activity: item.activity ?? "",
    start_date: item.start_date ?? "",
    end_date: item.end_date ?? "",
    responsibilities: item.responsibilities ?? "",
    achievements: item.achievements ?? "",
  };
}

function fromFormValues(values: FormValues): ExtracurricularInput {
  return {
    organization: values.organization,
    role: values.role || null,
    activity: values.activity || null,
    start_date: values.start_date || null,
    end_date: values.end_date || null,
    responsibilities: values.responsibilities || null,
    achievements: values.achievements || null,
  };
}

export default function ExtracurricularsPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Extracurricular Activities
        </h1>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Extracurriculars"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">
                {item.role ? `${item.role} · ` : ""}
                {item.organization}
              </p>
              {item.activity && <p className="text-xs text-zinc-500">{item.activity}</p>}
            </div>
          )}
        />
      </div>
    </div>
  );
}
