"use client";

import { useState } from "react";

import AIStatusBanner from "@/components/ai/AIStatusBanner";
import CoverLetterPanel from "@/components/ai/CoverLetterPanel";
import JobAnalysisView from "@/components/ai/JobAnalysisView";
import QuestionTester from "@/components/ai/QuestionTester";
import ResumeMatchList from "@/components/ai/ResumeMatchList";
import { inputClass } from "@/components/profile/formStyles";
import { analyzeJob, matchResumes } from "@/lib/aiApi";
import type { JobAnalysis, MatchResumesResult } from "@/lib/types";

type AsyncState<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

export default function AIPage() {
  const [jobDescription, setJobDescription] = useState("");
  const [analysisState, setAnalysisState] = useState<AsyncState<JobAnalysis>>({
    status: "idle",
  });
  const [matchState, setMatchState] = useState<AsyncState<MatchResumesResult>>({
    status: "idle",
  });

  const handleAnalyze = async () => {
    setAnalysisState({ status: "loading" });
    try {
      const data = await analyzeJob(jobDescription);
      setAnalysisState({ status: "ready", data });
    } catch (err) {
      setAnalysisState({
        status: "error",
        message: err instanceof Error ? err.message : "Failed to analyze job",
      });
    }
  };

  const handleMatch = async () => {
    setMatchState({ status: "loading" });
    try {
      const data = await matchResumes(jobDescription);
      setMatchState({ status: "ready", data });
    } catch (err) {
      setMatchState({
        status: "error",
        message: err instanceof Error ? err.message : "Failed to match resumes",
      });
    }
  };

  const busy = analysisState.status === "loading" || matchState.status === "loading";

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          AI Testing
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Development interface for the Ollama job-analysis and resume-matching
          engine. Local inference can take a while, especially without a GPU.
        </p>
      </div>

      <div className="w-full max-w-3xl">
        <AIStatusBanner />
      </div>

      <div className="flex w-full max-w-3xl flex-col gap-4 rounded-lg border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
        <label className="flex flex-col gap-1">
          <span className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
            Job description
          </span>
          <textarea
            className={`${inputClass} min-h-40`}
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            placeholder="Paste a job description here..."
          />
        </label>
        <div className="flex gap-3">
          <button
            type="button"
            onClick={handleAnalyze}
            disabled={busy || !jobDescription.trim()}
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            {analysisState.status === "loading" ? "Analyzing…" : "Analyze Job"}
          </button>
          <button
            type="button"
            onClick={handleMatch}
            disabled={busy || !jobDescription.trim()}
            className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            {matchState.status === "loading" ? "Matching…" : "Match Resumes"}
          </button>
        </div>
      </div>

      {analysisState.status === "error" && (
        <p
          className="w-full max-w-3xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="analysis-error"
        >
          {analysisState.message}
        </p>
      )}
      {analysisState.status === "ready" && (
        <div className="w-full max-w-3xl">
          <JobAnalysisView analysis={analysisState.data} />
        </div>
      )}

      {matchState.status === "error" && (
        <p
          className="w-full max-w-3xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="match-error"
        >
          {matchState.message}
        </p>
      )}
      {matchState.status === "ready" && (
        <div className="w-full max-w-3xl">
          <ResumeMatchList result={matchState.data} />
        </div>
      )}

      <div className="w-full max-w-3xl">
        <QuestionTester />
      </div>

      <div className="w-full max-w-3xl">
        <CoverLetterPanel />
      </div>
    </div>
  );
}
