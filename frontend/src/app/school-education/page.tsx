"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { SchoolEducationEntry, SchoolEducationInput } from "@/lib/types";

const api = makeCrudClient<SchoolEducationEntry, SchoolEducationInput>("/api/school-education");

const fields: FieldConfig[] = [
  { name: "school", label: "School", type: "text", required: true },
  { name: "board", label: "Board", type: "text" },
  { name: "class_level", label: "Class", type: "text" },
  { name: "passing_year", label: "Passing year", type: "number" },
  { name: "percentage", label: "Percentage", type: "number" },
  { name: "cgpa", label: "CGPA", type: "number" },
];

const emptyValues: FormValues = {
  school: "",
  board: "",
  class_level: "",
  passing_year: "",
  percentage: "",
  cgpa: "",
};

function toFormValues(item: SchoolEducationEntry): FormValues {
  return {
    school: item.school,
    board: item.board ?? "",
    class_level: item.class_level ?? "",
    passing_year: item.passing_year?.toString() ?? "",
    percentage: item.percentage?.toString() ?? "",
    cgpa: item.cgpa?.toString() ?? "",
  };
}

function fromFormValues(values: FormValues): SchoolEducationInput {
  return {
    school: values.school,
    board: values.board || null,
    class_level: values.class_level || null,
    passing_year: values.passing_year ? Number(values.passing_year) : null,
    percentage: values.percentage ? Number(values.percentage) : null,
    cgpa: values.cgpa ? Number(values.cgpa) : null,
  };
}

export default function SchoolEducationPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          School Education
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Class 10 / Class 12 (or equivalent) records - separate from
          university-level education.
        </p>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="School Education"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">{item.school}</p>
              <p className="text-xs text-zinc-500">
                {[item.class_level, item.board, item.passing_year].filter(Boolean).join(" · ")}
              </p>
            </div>
          )}
        />
      </div>
    </div>
  );
}
