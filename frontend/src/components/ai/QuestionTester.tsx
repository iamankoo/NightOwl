"use client";

import { useState } from "react";

import ResumeSelect from "@/components/ai/ResumeSelect";
import { inputClass, labelClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { answerQuestion } from "@/lib/aiApi";
import type { AnswerLength, QuestionAnswer } from "@/lib/types";

type State =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: QuestionAnswer };

export default function QuestionTester() {
  const [question, setQuestion] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [resumeId, setResumeId] = useState("");
  const [answerLength, setAnswerLength] = useState<AnswerLength>("medium");
  const [state, setState] = useState<State>({ status: "idle" });

  const handleGenerate = async () => {
    setState({ status: "loading" });
    try {
      const data = await answerQuestion({
        question,
        jobDescription: jobDescription || undefined,
        resumeId: resumeId || undefined,
        answerLength,
      });
      setState({ status: "ready", data });
    } catch (err) {
      setState({
        status: "error",
        message: err instanceof Error ? err.message : "Failed to generate an answer",
      });
    }
  };

  return (
    <section className={sectionClass}>
      <h2 className={sectionTitleClass}>Application Question Tester</h2>

      <label className="flex flex-col gap-1">
        <span className={labelClass}>Question</span>
        <input
          className={inputClass}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. Why do you want to work here?"
        />
      </label>

      <label className="flex flex-col gap-1">
        <span className={labelClass}>Job description (optional)</span>
        <textarea
          className={`${inputClass} min-h-24`}
          value={jobDescription}
          onChange={(e) => setJobDescription(e.target.value)}
        />
      </label>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1">
          <span className={labelClass}>Resume (optional)</span>
          <ResumeSelect value={resumeId} onChange={setResumeId} />
        </label>
        <label className="flex flex-col gap-1">
          <span className={labelClass}>Answer length</span>
          <select
            className={inputClass}
            value={answerLength}
            onChange={(e) => setAnswerLength(e.target.value as AnswerLength)}
          >
            <option value="short">Short</option>
            <option value="medium">Medium</option>
            <option value="long">Long</option>
          </select>
        </label>
      </div>

      <button
        type="button"
        onClick={handleGenerate}
        disabled={state.status === "loading" || !question.trim()}
        className="self-start rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
      >
        {state.status === "loading" ? "Generating…" : "Generate Answer"}
      </button>

      {state.status === "error" && (
        <p className="text-sm text-red-600 dark:text-red-400" data-testid="question-error">
          {state.message}
        </p>
      )}

      {state.status === "ready" && (
        <div
          className="flex flex-col gap-2 rounded-md border border-zinc-200 p-4 text-sm dark:border-zinc-800"
          data-testid="question-result"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
              {state.data.category}
            </span>
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
              source: {state.data.source}
            </span>
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
              confidence: {state.data.confidence.toFixed(2)}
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
          <p className="text-xs text-zinc-500" data-testid="normalized-question">
            Normalized: {state.data.normalized_question}
          </p>
          <p className="text-zinc-900 dark:text-zinc-100">
            {state.data.answer ?? "(no answer - see review reason below)"}
          </p>
          {state.data.reason && (
            <p className="text-xs text-zinc-500">{state.data.reason}</p>
          )}
        </div>
      )}
    </section>
  );
}
