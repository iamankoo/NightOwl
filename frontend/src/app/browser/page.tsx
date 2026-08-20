"use client";

import { useEffect, useState } from "react";

import { inputClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { ApiError } from "@/lib/apiClient";
import {
  analyzeForm,
  closeBrowser,
  fillFields,
  getBrowserStatus,
  inspectPage,
  openBrowser,
  resumeAfterHuman,
  submitApplication,
} from "@/lib/browserApi";
import type {
  BrowserAnalyzeFormResult,
  BrowserField,
  BrowserFillResult,
  BrowserPageInfo,
  BrowserStatus,
  BrowserSubmitResult,
  HumanInterventionEvent,
} from "@/lib/types";

type Status = "idle" | "loading" | "error";

function fieldStatus(field: BrowserField): string {
  if (field.button_role === "final_submission") return "Blocked (final submission)";
  if (field.requires_human_review) return "Human review required";
  if (field.filled) return "Filled";
  return "Skipped";
}

function fieldMapping(field: BrowserField): string {
  return field.mapped_candidate_field || field.category || "-";
}

const CAPTCHA_STATUSES = new Set(["waiting_for_captcha"]);
const AUTH_STATUSES = new Set(["waiting_for_auth"]);
const SUBMISSION_STATUSES = new Set([
  "ready_to_submit",
  "submitting",
  "submitted",
  "submission_unconfirmed",
]);

function Badge({ tone, children }: { tone: "ok" | "warn" | "off"; children: React.ReactNode }) {
  const toneClass =
    tone === "ok"
      ? "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
      : tone === "warn"
        ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
        : "border-zinc-300 bg-zinc-50 text-zinc-600 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400";
  return (
    <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${toneClass}`}>{children}</span>
  );
}

export default function BrowserPage() {
  const [url, setUrl] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);
  const [pageInfo, setPageInfo] = useState<BrowserPageInfo | null>(null);
  const [analysis, setAnalysis] = useState<BrowserAnalyzeFormResult | null>(null);
  const [fillResult, setFillResult] = useState<BrowserFillResult | null>(null);
  const [submitResult, setSubmitResult] = useState<BrowserSubmitResult | null>(null);
  const [browserStatus, setBrowserStatus] = useState<BrowserStatus | null>(null);

  useEffect(() => {
    getBrowserStatus()
      .then(setBrowserStatus)
      .catch(() => setBrowserStatus(null));
  }, []);

  const session =
    submitResult?.session ?? fillResult?.session ?? analysis?.session ?? pageInfo?.session ?? null;
  const interventions: HumanInterventionEvent[] =
    fillResult?.intervention_events ?? analysis?.intervention_events ?? [];

  const run = async (action: () => Promise<void>) => {
    setStatus("loading");
    setError(null);
    try {
      await action();
      setStatus("idle");
    } catch (err) {
      setStatus("error");
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    }
  };

  const handleOpen = () =>
    run(async () => {
      const info = await openBrowser(url);
      setPageInfo(info);
      setAnalysis(null);
      setFillResult(null);
      setSubmitResult(null);
    });

  const handleInspect = () =>
    run(async () => {
      if (!session) return;
      const info = await inspectPage(session.session_id);
      setPageInfo(info);
    });

  const handleAnalyze = () =>
    run(async () => {
      if (!session) return;
      const result = await analyzeForm(session.session_id);
      setAnalysis(result);
    });

  const handleFill = () =>
    run(async () => {
      if (!session) return;
      const result = await fillFields({ sessionId: session.session_id });
      setFillResult(result);
    });

  const handleResume = () =>
    run(async () => {
      if (!session) return;
      const info = await resumeAfterHuman(session.session_id);
      setPageInfo(info);
    });

  const handleSubmit = () =>
    run(async () => {
      if (!session) return;
      const result = await submitApplication(session.session_id);
      setSubmitResult(result);
    });

  const handleClose = () =>
    run(async () => {
      if (!session) return;
      await closeBrowser(session.session_id);
      setPageInfo(null);
      setAnalysis(null);
      setFillResult(null);
      setSubmitResult(null);
    });

  const busy = status === "loading";
  const fields = analysis?.fields ?? [];
  const sessionStatus = session?.status ?? null;
  const isPaused = sessionStatus ? CAPTCHA_STATUSES.has(sessionStatus) || AUTH_STATUSES.has(sessionStatus) : false;

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-4xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Browser Automation (Dev)
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Development interface for the isolated Playwright browser engine. It inspects, detects,
          maps, and fills application forms - final submission is blocked unless Auto Submit is
          explicitly enabled server-side, and only after every pre-submission safety check passes.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Badge tone={browserStatus?.safe_mode ?? true ? "ok" : "warn"}>
            SAFE MODE: {browserStatus ? (browserStatus.safe_mode ? "ON" : "OFF") : "…"}
          </Badge>
          <Badge tone={browserStatus?.auto_submit ? "warn" : "off"}>
            AUTO SUBMIT: {browserStatus ? (browserStatus.auto_submit ? "ON" : "OFF") : "…"}
          </Badge>
          <Badge tone="off">
            AI PROVIDER: {browserStatus ? browserStatus.ai_provider : "…"}
          </Badge>
          <Badge tone={session ? "ok" : "off"}>
            BROWSER: {session ? "Connected" : "Closed"}
          </Badge>
        </div>
      </div>

      <div className={`${sectionClass} w-full max-w-4xl`}>
        <span className={sectionTitleClass}>Open a page</span>
        <div className="flex gap-3">
          <input
            className={inputClass}
            placeholder="https://example.com/apply"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <button
            type="button"
            onClick={handleOpen}
            disabled={busy || !url.trim()}
            className="whitespace-nowrap rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            {busy ? "Working…" : "Open Browser"}
          </button>
        </div>

        {session && (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
            <dt className="text-zinc-500 dark:text-zinc-400">Status</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">{session.status}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Session ID</dt>
            <dd className="truncate text-zinc-900 dark:text-zinc-100">{session.session_id}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Current URL</dt>
            <dd className="truncate text-zinc-900 dark:text-zinc-100">{session.current_url ?? "-"}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Page title</dt>
            <dd className="truncate text-zinc-900 dark:text-zinc-100">{session.title ?? "-"}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">CAPTCHA</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">
              {sessionStatus && CAPTCHA_STATUSES.has(sessionStatus) ? "Active - needs you" : "None detected"}
            </dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Authentication</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">
              {sessionStatus && AUTH_STATUSES.has(sessionStatus) ? "Required - needs you" : "OK"}
            </dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Submission</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">
              {sessionStatus && SUBMISSION_STATUSES.has(sessionStatus) ? sessionStatus : "Not started"}
            </dd>
          </dl>
        )}

        {session && (
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={handleInspect}
              disabled={busy}
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
            >
              Inspect Page
            </button>
            <button
              type="button"
              onClick={handleAnalyze}
              disabled={busy}
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
            >
              Analyze Form
            </button>
            <button
              type="button"
              onClick={handleFill}
              disabled={busy}
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
            >
              Fill Safe Fields
            </button>
            {isPaused && (
              <button
                type="button"
                onClick={handleResume}
                disabled={busy}
                className="rounded-md border border-amber-400 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-900 transition-colors hover:bg-amber-100 disabled:opacity-50 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200"
              >
                I&rsquo;ve completed this - Resume
              </button>
            )}
            <button
              type="button"
              onClick={handleSubmit}
              disabled={busy}
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
            >
              Submit Application
            </button>
            <button
              type="button"
              onClick={handleClose}
              disabled={busy}
              className="rounded-md border border-red-300 px-4 py-2 text-sm font-medium text-red-700 transition-colors hover:bg-red-50 disabled:opacity-50 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950"
            >
              Close Browser
            </button>
          </div>
        )}
      </div>

      {error && (
        <p
          className="w-full max-w-4xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="browser-error"
        >
          {error}
        </p>
      )}

      {submitResult && (
        <div
          className="w-full max-w-4xl rounded-md border border-zinc-300 bg-white px-4 py-3 text-sm dark:border-zinc-700 dark:bg-zinc-900"
          data-testid="submit-result"
        >
          {submitResult.submitted && submitResult.confirmed && (
            <p className="font-semibold text-emerald-700 dark:text-emerald-400">
              ✅ Application submitted and confirmed{" "}
              {submitResult.confirmation_signal ? `(${submitResult.confirmation_signal})` : ""}
            </p>
          )}
          {submitResult.submitted && !submitResult.confirmed && (
            <p className="font-semibold text-amber-800 dark:text-amber-300">
              ⚠ Submission clicked but NOT confirmed - please verify manually.
            </p>
          )}
          {!submitResult.submitted && (
            <>
              <p className="font-semibold text-red-700 dark:text-red-400">
                🛑 Final submission blocked by Safe Mode.
              </p>
              <ul className="mt-1 list-inside list-disc text-zinc-700 dark:text-zinc-300">
                {submitResult.failure_reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      {interventions.length > 0 && (
        <div className="flex w-full max-w-4xl flex-col gap-2" data-testid="intervention-events">
          {interventions.map((event, idx) => (
            <div
              key={idx}
              className="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
            >
              <p className="font-semibold">⚠ Human action required</p>
              <p>{event.reason}</p>
              {event.question && <p className="mt-1 italic">Question: {event.question}</p>}
            </div>
          ))}
        </div>
      )}

      {analysis && analysis.final_submission_buttons.length > 0 && (
        <div className="w-full max-w-4xl rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm font-semibold text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          🛑 Final submission blocked by Safe Mode ({analysis.final_submission_buttons.length}{" "}
          button{analysis.final_submission_buttons.length === 1 ? "" : "s"} detected, never
          clicked).
        </div>
      )}

      {fields.length > 0 && (
        <div className="w-full max-w-4xl overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
          <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-50 dark:bg-zinc-900">
              <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
                <th className="px-3 py-2">Field</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Required</th>
                <th className="px-3 py-2">Mapping</th>
                <th className="px-3 py-2">Confidence</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {fields
                .filter((f) => f.element_type !== "button" && f.element_type !== "link")
                .map((field) => (
                  <tr key={field.field_id}>
                    <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">
                      {field.label || field.name || field.id || field.field_id}
                    </td>
                    <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{field.element_type}</td>
                    <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                      {field.required ? "Yes" : "No"}
                    </td>
                    <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{fieldMapping(field)}</td>
                    <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                      {field.confidence.toFixed(2)}
                    </td>
                    <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{fieldStatus(field)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
