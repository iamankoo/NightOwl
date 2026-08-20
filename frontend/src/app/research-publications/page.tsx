"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { ResearchPublicationEntry, ResearchPublicationInput } from "@/lib/types";

const api = makeCrudClient<ResearchPublicationEntry, ResearchPublicationInput>(
  "/api/research-publications",
);

const fields: FieldConfig[] = [
  { name: "title", label: "Title", type: "text", required: true },
  { name: "publication_type", label: "Type", type: "text" },
  { name: "organization", label: "Organization", type: "text" },
  { name: "role", label: "Role", type: "text" },
  { name: "publication_date", label: "Date", type: "date" },
  { name: "url", label: "URL", type: "text" },
  { name: "description", label: "Description", type: "textarea" },
];

const emptyValues: FormValues = {
  title: "",
  publication_type: "",
  organization: "",
  role: "",
  publication_date: "",
  url: "",
  description: "",
};

function toFormValues(item: ResearchPublicationEntry): FormValues {
  return {
    title: item.title,
    publication_type: item.publication_type ?? "",
    organization: item.organization ?? "",
    role: item.role ?? "",
    publication_date: item.publication_date ?? "",
    url: item.url ?? "",
    description: item.description ?? "",
  };
}

function fromFormValues(values: FormValues): ResearchPublicationInput {
  return {
    title: values.title,
    publication_type: values.publication_type || null,
    organization: values.organization || null,
    role: values.role || null,
    publication_date: values.publication_date || null,
    url: values.url || null,
    description: values.description || null,
  };
}

export default function ResearchPublicationsPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Research &amp; Publications
        </h1>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Research & Publications"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">{item.title}</p>
              <p className="text-xs text-zinc-500">
                {[item.publication_type, item.organization].filter(Boolean).join(" · ")}
              </p>
            </div>
          )}
        />
      </div>
    </div>
  );
}
