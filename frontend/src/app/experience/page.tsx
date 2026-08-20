"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { ExperienceEntry, ExperienceInput, ExperienceType } from "@/lib/types";

const api = makeCrudClient<ExperienceEntry, ExperienceInput>("/api/experience");

const EXPERIENCE_TYPE_OPTIONS = [
  { value: "internship", label: "Internship" },
  { value: "full_time", label: "Full-time" },
  { value: "part_time", label: "Part-time" },
  { value: "contract", label: "Contract" },
  { value: "freelance", label: "Freelance" },
  { value: "other", label: "Other" },
];

const fields: FieldConfig[] = [
  { name: "experience_type", label: "Type", type: "select", options: EXPERIENCE_TYPE_OPTIONS },
  { name: "company", label: "Company", type: "text", required: true },
  { name: "title", label: "Title", type: "text" },
  { name: "location", label: "Location", type: "text" },
  { name: "start_date", label: "Start date", type: "text" },
  { name: "end_date", label: "End date", type: "text" },
  { name: "description", label: "Description", type: "textarea" },
];

const emptyValues: FormValues = {
  experience_type: "full_time",
  company: "",
  title: "",
  location: "",
  start_date: "",
  end_date: "",
  description: "",
};

function toFormValues(item: ExperienceEntry): FormValues {
  return {
    experience_type: item.experience_type,
    company: item.company,
    title: item.title ?? "",
    location: item.location ?? "",
    start_date: item.start_date ?? "",
    end_date: item.end_date ?? "",
    description: item.description ?? "",
  };
}

function fromFormValues(values: FormValues): ExperienceInput {
  return {
    experience_type: values.experience_type as ExperienceType,
    company: values.company,
    title: values.title || null,
    location: values.location || null,
    start_date: values.start_date || null,
    end_date: values.end_date || null,
    description: values.description || null,
  };
}

const TYPE_LABELS: Record<ExperienceType, string> = {
  internship: "Internship",
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  freelance: "Freelance",
  other: "Other",
};

export default function ExperiencePage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Experience
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Internships and work experience - one list, tagged by type.
        </p>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Experience"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">
                {item.title ? `${item.title} · ` : ""}
                {item.company}
              </p>
              <p className="text-xs text-zinc-500">
                {TYPE_LABELS[item.experience_type]}
                {item.start_date && ` · ${item.start_date} – ${item.end_date ?? "Present"}`}
              </p>
            </div>
          )}
        />
      </div>
    </div>
  );
}
