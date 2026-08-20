"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { OpenSourceEntry, OpenSourceInput } from "@/lib/types";

const api = makeCrudClient<OpenSourceEntry, OpenSourceInput>("/api/open-source");

const fields: FieldConfig[] = [
  { name: "project_name", label: "Project", type: "text", required: true },
  { name: "organization", label: "Organization", type: "text" },
  { name: "url", label: "URL", type: "text" },
  { name: "pull_requests", label: "Pull requests", type: "number" },
  { name: "issues", label: "Issues", type: "number" },
  { name: "technologies", label: "Technologies", type: "list" },
  { name: "contribution", label: "Contribution", type: "textarea" },
  { name: "description", label: "Description", type: "textarea" },
];

const emptyValues: FormValues = {
  project_name: "",
  organization: "",
  url: "",
  pull_requests: "",
  issues: "",
  technologies: "",
  contribution: "",
  description: "",
};

function toFormValues(item: OpenSourceEntry): FormValues {
  return {
    project_name: item.project_name,
    organization: item.organization ?? "",
    url: item.url ?? "",
    pull_requests: item.pull_requests?.toString() ?? "",
    issues: item.issues?.toString() ?? "",
    technologies: item.technologies.join(", "),
    contribution: item.contribution ?? "",
    description: item.description ?? "",
  };
}

function fromFormValues(values: FormValues): OpenSourceInput {
  return {
    project_name: values.project_name,
    organization: values.organization || null,
    url: values.url || null,
    pull_requests: values.pull_requests ? Number(values.pull_requests) : null,
    issues: values.issues ? Number(values.issues) : null,
    technologies: values.technologies
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean),
    contribution: values.contribution || null,
    description: values.description || null,
  };
}

export default function OpenSourcePage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Open Source
        </h1>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Open Source"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">{item.project_name}</p>
              {item.organization && <p className="text-xs text-zinc-500">{item.organization}</p>}
            </div>
          )}
        />
      </div>
    </div>
  );
}
