import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { JobAnalysis } from "@/lib/types";

function Field({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <span className="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
        {label}
      </span>
      <p className="text-sm text-zinc-900 dark:text-zinc-100">{value ?? "—"}</p>
    </div>
  );
}

function ListField({ label, items }: { label: string; items: string[] }) {
  return (
    <div>
      <span className="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
        {label}
      </span>
      {items.length === 0 ? (
        <p className="text-sm text-zinc-500">—</p>
      ) : (
        <ul className="mt-1 flex flex-wrap gap-1.5">
          {items.map((item) => (
            <li
              key={item}
              className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
            >
              {item}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function JobAnalysisView({ analysis }: { analysis: JobAnalysis }) {
  return (
    <section className={sectionClass} data-testid="job-analysis-result">
      <h2 className={sectionTitleClass}>Job Analysis</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Job title" value={analysis.job_title} />
        <Field label="Company" value={analysis.company} />
        <Field label="Location" value={analysis.location} />
        <Field label="Employment type" value={analysis.employment_type} />
        <Field label="Experience level" value={analysis.experience_level} />
      </div>
      <ListField label="Required skills" items={analysis.required_skills} />
      <ListField label="Preferred skills" items={analysis.preferred_skills} />
      <ListField label="Responsibilities" items={analysis.responsibilities} />
      <ListField label="Qualifications" items={analysis.qualifications} />
      <ListField label="Education requirements" items={analysis.education_requirements} />
      <ListField label="Keywords" items={analysis.keywords} />
    </section>
  );
}
