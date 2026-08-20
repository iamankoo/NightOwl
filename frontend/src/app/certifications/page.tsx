"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { CertificationEntry, CertificationInput } from "@/lib/types";

const api = makeCrudClient<CertificationEntry, CertificationInput>("/api/certifications");

const fields: FieldConfig[] = [
  { name: "name", label: "Name", type: "text", required: true },
  { name: "issuing_organization", label: "Issuing organization", type: "text" },
  { name: "issue_date", label: "Issue date", type: "date" },
  { name: "expiration_date", label: "Expiration date", type: "date" },
  { name: "credential_id", label: "Credential ID", type: "text" },
  { name: "credential_url", label: "Credential URL", type: "text" },
];

const emptyValues: FormValues = {
  name: "",
  issuing_organization: "",
  issue_date: "",
  expiration_date: "",
  credential_id: "",
  credential_url: "",
};

function toFormValues(item: CertificationEntry): FormValues {
  return {
    name: item.name,
    issuing_organization: item.issuing_organization ?? "",
    issue_date: item.issue_date ?? "",
    expiration_date: item.expiration_date ?? "",
    credential_id: item.credential_id ?? "",
    credential_url: item.credential_url ?? "",
  };
}

function fromFormValues(values: FormValues): CertificationInput {
  return {
    name: values.name,
    issuing_organization: values.issuing_organization || null,
    issue_date: values.issue_date || null,
    expiration_date: values.expiration_date || null,
    credential_id: values.credential_id || null,
    credential_url: values.credential_url || null,
  };
}

export default function CertificationsPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Certifications
        </h1>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Certifications"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">{item.name}</p>
              <p className="text-xs text-zinc-500">
                {[item.issuing_organization, item.issue_date].filter(Boolean).join(" · ")}
              </p>
            </div>
          )}
        />
      </div>
    </div>
  );
}
