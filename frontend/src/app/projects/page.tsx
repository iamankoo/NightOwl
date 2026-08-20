"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { ProjectEntry, ProjectInput } from "@/lib/types";

const api = makeCrudClient<ProjectEntry, ProjectInput>("/api/projects");

const fields: FieldConfig[] = [
  { name: "name", label: "Name", type: "text", required: true },
  { name: "link", label: "Link", type: "text" },
  { name: "github_url", label: "GitHub URL", type: "text" },
  { name: "live_url", label: "Live URL", type: "text" },
  { name: "technologies", label: "Technologies", type: "list" },
  { name: "problem_solved", label: "Problem solved", type: "textarea" },
  { name: "description", label: "Description", type: "textarea" },
  { name: "architecture", label: "Architecture", type: "textarea" },
  { name: "responsibilities", label: "Your responsibilities", type: "textarea" },
  { name: "challenges", label: "Challenges", type: "textarea" },
];

const emptyValues: FormValues = {
  name: "",
  link: "",
  github_url: "",
  live_url: "",
  technologies: "",
  problem_solved: "",
  description: "",
  architecture: "",
  responsibilities: "",
  challenges: "",
};

function toFormValues(item: ProjectEntry): FormValues {
  return {
    name: item.name,
    link: item.link ?? "",
    github_url: item.github_url ?? "",
    live_url: item.live_url ?? "",
    technologies: item.technologies.join(", "),
    problem_solved: item.problem_solved ?? "",
    description: item.description ?? "",
    architecture: item.architecture ?? "",
    responsibilities: item.responsibilities ?? "",
    challenges: item.challenges ?? "",
  };
}

function fromFormValues(values: FormValues): ProjectInput {
  return {
    name: values.name,
    link: values.link || null,
    github_url: values.github_url || null,
    live_url: values.live_url || null,
    technologies: values.technologies
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean),
    problem_solved: values.problem_solved || null,
    description: values.description || null,
    architecture: values.architecture || null,
    responsibilities: values.responsibilities || null,
    challenges: values.challenges || null,
  };
}

export default function ProjectsPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Projects
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Projects NightOwl can reference when answering &quot;describe a
          relevant project&quot; style questions.
        </p>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Projects"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">{item.name}</p>
              {item.technologies.length > 0 && (
                <p className="text-xs text-zinc-500">{item.technologies.join(", ")}</p>
              )}
            </div>
          )}
        />
      </div>
    </div>
  );
}
