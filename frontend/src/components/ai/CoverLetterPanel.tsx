"use client";

import { useState } from "react";

import ResumeSelect from "@/components/ai/ResumeSelect";
import { inputClass, labelClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { generateCoverLetter } from "@/lib/aiApi";
import type { CoverLetter, CoverLetterLength, CoverLetterStyle } from "@/lib/types";

type State =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: CoverLetter };

export default function CoverLetterPanel() {
  const [jobDescription, setJobDescription] = useState("");
  const [resumeId, setResumeId] = useState("");
  const [style, setStyle] = useState<CoverLetterStyle>("professional");
  const [length, setLength] = useState<CoverLetterLength>("standard");
  const [state, setState] = useState<State>({ status: "idle" });
  const [copied, setCopied] = useState(false);

  const handleGenerate = async () => {
    setState({ status: "loading" });
    setCopied(false);
    try {
      const data = await generateCoverLetter({
        jobDescription,
        resumeId: resumeId || undefined,
        style,
        length,
      });
      setState({ status: "ready", data });
    } catch (err) {
      setState({
        status: "error",
        message: err instanceof Error ? err.message : "Failed to generate a cover letter",
      });
    }
  };

  const handleCopy = async () => {
    if (state.status !== "ready") return;
    await navigator.clipboard.writeText(state.data.cover_letter);
    setCopied(true);
  };

  return (
    <section className={sectionClass}>
      <h2 className={sectionTitleClass}>Cover Letter Generator</h2>

      <label className="flex flex-col gap-1">
        <span className={labelClass}>Job description</span>
        <textarea
          className={`${inputClass} min-h-32`}
          value={jobDescription}
          onChange={(e) => setJobDescription(e.target.value)}
        />
      </label>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1">
          <span className={labelClass}>Resume (optional)</span>
          <ResumeSelect value={resumeId} onChange={setResumeId} />
        </label>
        <label className="flex flex-col gap-1">
          <span className={labelClass}>Style</span>
          <select
            className={inputClass}
            value={style}
            onChange={(e) => setStyle(e.target.value as CoverLetterStyle)}
          >
            <option value="professional">Professional</option>
            <option value="concise">Concise</option>
            <option value="enthusiastic">Enthusiastic</option>
            <option value="technical">Technical</option>
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className={labelClass}>Length</span>
          <select
            className={inputClass}
            value={length}
            onChange={(e) => setLength(e.target.value as CoverLetterLength)}
          >
            <option value="short">Short (~150 words)</option>
            <option value="standard">Standard (~250 words)</option>
            <option value="long">Long (~400 words)</option>
          </select>
        </label>
      </div>

      <div className="flex gap-3">
        <button
          type="button"
          onClick={handleGenerate}
          disabled={state.status === "loading" || !jobDescription.trim()}
          className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
        >
          {state.status === "loading" ? "Generating…" : "Generate"}
        </button>
        {state.status === "ready" && state.data.cover_letter && (
          <button
            type="button"
            onClick={handleCopy}
            className="rounded-md border border-zinc-300 px-4 py-2 text-sm text-zinc-900 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            {copied ? "Copied" : "Copy"}
          </button>
        )}
      </div>

      {state.status === "error" && (
        <p className="text-sm text-red-600 dark:text-red-400" data-testid="cover-letter-error">
          {state.message}
        </p>
      )}

      {state.status === "ready" && (
        <div
          className="flex flex-col gap-3 rounded-md border border-zinc-200 p-4 text-sm dark:border-zinc-800"
          data-testid="cover-letter-result"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
              {state.data.word_count} words
            </span>
            {state.data.requires_human_review && (
              <span
                className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
                data-testid="requires-human-review"
              >
                Requires human review
              </span>
            )}
          </div>

          {state.data.cover_letter ? (
            <p className="whitespace-pre-wrap text-zinc-900 dark:text-zinc-100">
              {state.data.cover_letter}
            </p>
          ) : (
            <p className="text-zinc-500">{state.data.reason}</p>
          )}

          {state.data.factual_sources.length > 0 && (
            <div>
              <span className="text-xs font-medium uppercase tracking-wide text-zinc-500">
                Factual sources used
              </span>
              <ul className="mt-1 flex flex-wrap gap-1.5">
                {state.data.factual_sources.map((source) => (
                  <li
                    key={source}
                    className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                  >
                    {source}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
