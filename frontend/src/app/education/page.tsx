"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { EducationEntry, EducationInput } from "@/lib/types";

const api = makeCrudClient<EducationEntry, EducationInput>("/api/education");

const fields: FieldConfig[] = [
  { name: "institution", label: "Institution", type: "text", required: true },
  { name: "degree", label: "Degree", type: "text" },
  { name: "specialization", label: "Specialization", type: "text" },
  { name: "start_year", label: "Start year", type: "number" },
  { name: "graduation_year", label: "Graduation year", type: "number" },
  // cgpa/gpa/percentage are kept as three separate fields - only fill in
  // the one matching your actual grading system, they're never converted.
  { name: "cgpa", label: "CGPA", type: "number" },
  { name: "gpa", label: "GPA", type: "number" },
  { name: "percentage", label: "Percentage", type: "number" },
  { name: "coursework", label: "Relevant coursework", type: "textarea" },
  { name: "achievements", label: "Achievements", type: "textarea" },
  { name: "description", label: "Description", type: "textarea" },
];

const emptyValues: FormValues = {
  institution: "",
  degree: "",
  specialization: "",
  start_year: "",
  graduation_year: "",
  cgpa: "",
  gpa: "",
  percentage: "",
  coursework: "",
  achievements: "",
  description: "",
};

function toFormValues(item: EducationEntry): FormValues {
  return {
    institution: item.institution,
    degree: item.degree ?? "",
    specialization: item.specialization ?? "",
    start_year: item.start_year?.toString() ?? "",
    graduation_year: item.graduation_year?.toString() ?? "",
    cgpa: item.cgpa?.toString() ?? "",
    gpa: item.gpa?.toString() ?? "",
    percentage: item.percentage?.toString() ?? "",
    coursework: item.coursework ?? "",
    achievements: item.achievements ?? "",
    description: item.description ?? "",
  };
}

function fromFormValues(values: FormValues): EducationInput {
  return {
    institution: values.institution,
    degree: values.degree || null,
    specialization: values.specialization || null,
    start_year: values.start_year ? Number(values.start_year) : null,
    graduation_year: values.graduation_year ? Number(values.graduation_year) : null,
    cgpa: values.cgpa ? Number(values.cgpa) : null,
    gpa: values.gpa ? Number(values.gpa) : null,
    percentage: values.percentage ? Number(values.percentage) : null,
    coursework: values.coursework || null,
    achievements: values.achievements || null,
    description: values.description || null,
  };
}

export default function EducationPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Education
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Add every degree or program you want NightOwl to know about.
        </p>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Education"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">
                {item.institution}
              </p>
              <p className="text-xs text-zinc-500">
                {[item.degree, item.specialization, item.graduation_year]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
          )}
        />
      </div>
    </div>
  );
}
