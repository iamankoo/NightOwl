import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { MatchResumesResult, ResumeMatchResult } from "@/lib/types";

function SkillPills({
  items,
  tone,
}: {
  items: string[];
  tone: "matched" | "missing";
}) {
  if (items.length === 0) return <span className="text-xs text-zinc-500">none</span>;
  const toneClass =
    tone === "matched"
      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300"
      : "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300";
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((item) => (
        <span key={item} className={`rounded-full px-2 py-0.5 text-xs ${toneClass}`}>
          {item}
        </span>
      ))}
    </div>
  );
}

function ResumeMatchCard({
  match,
  recommended,
}: {
  match: ResumeMatchResult;
  recommended: boolean;
}) {
  return (
    <div
      className={`flex flex-col gap-3 rounded-lg border p-4 ${
        recommended
          ? "border-emerald-400 bg-emerald-50 dark:border-emerald-700 dark:bg-emerald-950/30"
          : "border-zinc-200 dark:border-zinc-800"
      }`}
      data-testid="resume-match-card"
    >
      <div className="flex items-center justify-between">
        <div>
          <span className="font-medium text-zinc-900 dark:text-zinc-100">
            {match.resume_name}
          </span>
          {recommended && (
            <span className="ml-2 rounded-full bg-emerald-600 px-2 py-0.5 text-xs font-medium text-white">
              Recommended
            </span>
          )}
        </div>
        <span className="text-lg font-semibold text-zinc-900 dark:text-zinc-100">
          {match.overall_score.toFixed(1)}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-zinc-500">
            Matched required skills
          </span>
          <SkillPills items={match.matched_required_skills} tone="matched" />
        </div>
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-zinc-500">
            Missing required skills
          </span>
          <SkillPills items={match.missing_required_skills} tone="missing" />
        </div>
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-zinc-500">
            Matched preferred skills
          </span>
          <SkillPills items={match.matched_preferred_skills} tone="matched" />
        </div>
        <div>
          <span className="text-xs font-medium uppercase tracking-wide text-zinc-500">
            Experience / education fit
          </span>
          <p className="text-xs text-zinc-700 dark:text-zinc-300">
            {match.experience_match} · {match.education_match}
          </p>
        </div>
      </div>

      <p className="text-sm text-zinc-600 dark:text-zinc-400">{match.reasoning}</p>

      <details className="text-xs text-zinc-500">
        <summary className="cursor-pointer select-none">Score breakdown</summary>
        <ul className="mt-1 space-y-0.5">
          <li>
            Required skills: {match.score_breakdown.required_skills_score.toFixed(2)} × weight{" "}
            {match.score_breakdown.weights.required_skills}
          </li>
          <li>
            Preferred skills: {match.score_breakdown.preferred_skills_score.toFixed(2)} × weight{" "}
            {match.score_breakdown.weights.preferred_skills}
          </li>
          <li>
            Experience: {match.score_breakdown.experience_score.toFixed(2)} × weight{" "}
            {match.score_breakdown.weights.experience}
          </li>
          <li>
            Education: {match.score_breakdown.education_score.toFixed(2)} × weight{" "}
            {match.score_breakdown.weights.education}
          </li>
          <li>
            Role relevance: {match.score_breakdown.role_relevance_score.toFixed(2)} × weight{" "}
            {match.score_breakdown.weights.role_relevance}
          </li>
        </ul>
      </details>
    </div>
  );
}

export default function ResumeMatchList({ result }: { result: MatchResumesResult }) {
  return (
    <section className={sectionClass} data-testid="resume-match-result">
      <h2 className={sectionTitleClass}>Resume Matches</h2>
      {result.message && (
        <p className="text-sm text-zinc-500" data-testid="resume-match-empty">
          {result.message}
        </p>
      )}
      <div className="flex flex-col gap-3">
        {result.results.map((match) => (
          <ResumeMatchCard
            key={match.resume_id}
            match={match}
            recommended={match.resume_id === result.recommended_resume_id}
          />
        ))}
      </div>
    </section>
  );
}
