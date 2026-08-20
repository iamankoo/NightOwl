"use client";

import Link from "next/link";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";

import { inputClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { ApiError } from "@/lib/apiClient";
import { getGmailStatus } from "@/lib/gmailApi";
import { getNotificationHistory } from "@/lib/whatsappApi";
import {
  addDiscoveredJobsToQueue,
  applicationsExportCsvUrl,
  cancelQueueItem,
  deleteQueueItem,
  discoverCompanies,
  listApplications,
  listQueue,
  matchQueueItem,
  processNextQueueItem,
  resumeQueueItem,
  retryQueueItem,
  selectResumeForQueueItem,
  submitQueueItems,
} from "@/lib/jobsApi";
import { listResumes } from "@/lib/resumeApi";
import type {
  ApplicationNotification,
  CompanyDiscoveryResult,
  GmailStatus,
  JobApplicationRecord,
  JobMatchResult,
  QueueItem,
  QueueItemInput,
  QueueStatus,
} from "@/lib/types";
import type { ResumeSummary } from "@/lib/types";

const PAUSED_STATUSES: QueueStatus[] = [
  "waiting_for_human",
  "waiting_for_captcha",
  "waiting_for_auth",
  "waiting_for_email_verification",
];

const STATUS_ICON: Record<QueueStatus, string> = {
  pending: "☐",
  processing: "⟳",
  waiting_for_human: "⚠",
  waiting_for_captcha: "⚠",
  waiting_for_auth: "⚠",
  waiting_for_email_verification: "✉",
  ready_to_apply: "⟳",
  applying: "⟳",
  ready_to_submit: "⏸",
  submitting: "⟳",
  submitted: "✓",
  submission_unconfirmed: "⚠",
  completed: "✓",
  failed: "✕",
  skipped: "—",
  cancelled: "—",
  company_discovery_required: "⚠",
};

const RECOMMENDATION_LABEL: Record<JobMatchResult["recommendation"], string> = {
  strong_match: "Strong Match",
  good_match: "Good Match",
  weak_match: "Weak Match",
  not_recommended: "Not Recommended",
  human_review: "Human Review",
};

const RECOMMENDATION_CLASS: Record<JobMatchResult["recommendation"], string> = {
  strong_match: "text-green-700 dark:text-green-400",
  good_match: "text-green-600 dark:text-green-500",
  weak_match: "text-amber-700 dark:text-amber-400",
  not_recommended: "text-red-600 dark:text-red-400",
  human_review: "text-amber-700 dark:text-amber-400",
};

function parseBulkInput(text: string): QueueItemInput[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => ({
      type: /^https?:\/\//i.test(line) ? "url" : "company",
      value: line,
    }));
}

function MatchStatusBadge({ status }: { status: JobMatchResult["role_match"]["status"] }) {
  const cls: Record<string, string> = {
    match: "text-green-700 dark:text-green-400",
    partial: "text-amber-700 dark:text-amber-400",
    mismatch: "text-red-600 dark:text-red-400",
    unknown: "text-zinc-500 dark:text-zinc-400",
    not_applicable: "text-zinc-400 dark:text-zinc-500",
  };
  return <span className={cls[status]}>{status.replace("_", " ")}</span>;
}

/** Phase 7C: displays a JobMatchResult - a recommendation only, never a
 * submit/apply affordance. Deliberately shows nothing beyond what's on
 * the result itself (no DOB/address/phone/credentials - those never
 * appear in JobMatchResult in the first place). */
function MatchResultPanel({ result }: { result: JobMatchResult }) {
  return (
    <div className="space-y-2 text-xs text-zinc-700 dark:text-zinc-300">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-medium text-zinc-900 dark:text-zinc-100">
          Match score: {result.overall_score.toFixed(1)}
        </span>
        <span className={`font-medium ${RECOMMENDATION_CLASS[result.recommendation]}`}>
          {RECOMMENDATION_LABEL[result.recommendation]}
        </span>
        <span>Confidence: {(result.confidence * 100).toFixed(0)}%</span>
        {result.human_review_required && (
          <span className="font-medium text-amber-700 dark:text-amber-400">⚠ Human review recommended</span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-3">
        <div>Role: <MatchStatusBadge status={result.role_match.status} /></div>
        <div>Skills: <MatchStatusBadge status={result.skill_match.status} /></div>
        <div>Experience: <MatchStatusBadge status={result.experience_match.status} /></div>
        <div>Education: <MatchStatusBadge status={result.education_match.status} /></div>
        <div>Employment type: <MatchStatusBadge status={result.employment_type_match.status} /></div>
        <div>Work mode: <MatchStatusBadge status={result.work_mode_match.status} /></div>
        <div>Location: <MatchStatusBadge status={result.location_match.status} /></div>
        <div>Availability: <MatchStatusBadge status={result.availability_match.status} /></div>
        <div>Salary: <MatchStatusBadge status={result.salary_match.status} /></div>
      </div>

      <div>
        Resume:{" "}
        {result.resume_match.ambiguous ? (
          <span className="text-amber-700 dark:text-amber-400">{result.resume_match.reason}</span>
        ) : (
          <span>{result.resume_match.recommended_resume_name} ({result.resume_match.overall_score?.toFixed(1)})</span>
        )}
      </div>

      {result.matched_requirements.length > 0 && (
        <div>
          <span className="font-medium text-green-700 dark:text-green-400">Matched: </span>
          {result.matched_requirements.join(", ")}
        </div>
      )}
      {result.missing_requirements.length > 0 && (
        <div>
          <span className="font-medium text-red-600 dark:text-red-400">Missing: </span>
          {result.missing_requirements.join(", ")}
        </div>
      )}
      {result.unknown_requirements.length > 0 && (
        <div>
          <span className="font-medium text-zinc-500 dark:text-zinc-400">Unknown: </span>
          {result.unknown_requirements.join(", ")}
        </div>
      )}
      {result.warnings.length > 0 && (
        <div>
          <span className="font-medium text-amber-700 dark:text-amber-400">Warnings: </span>
          {result.warnings.join("; ")}
        </div>
      )}
      {result.knockouts.length > 0 && (
        <div>
          <span className="font-medium">Eligibility checks: </span>
          {result.knockouts.map((k) => `${k.requirement} (${k.status})`).join("; ")}
        </div>
      )}
    </div>
  );
}

export default function JobsPage() {
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [applications, setApplications] = useState<JobApplicationRecord[]>([]);
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [bulkInput, setBulkInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [currentItem, setCurrentItem] = useState<QueueItem | null>(null);
  const [resumePickerFor, setResumePickerFor] = useState<string | null>(null);
  const runningRef = useRef(false);

  const [companyInput, setCompanyInput] = useState("");
  const [discoveryResults, setDiscoveryResults] = useState<CompanyDiscoveryResult[]>([]);
  const [selectedJobUrls, setSelectedJobUrls] = useState<Set<string>>(new Set());
  const [gmailStatus, setGmailStatus] = useState<GmailStatus | null>(null);
  const [whatsappNotifications, setWhatsappNotifications] = useState<ApplicationNotification[] | null>(null);
  const [matchResults, setMatchResults] = useState<Record<string, JobMatchResult>>({});
  const [matchingId, setMatchingId] = useState<string | null>(null);
  const [matchErrors, setMatchErrors] = useState<Record<string, string>>({});

  const refresh = useCallback(async () => {
    const [q, a] = await Promise.all([listQueue(), listApplications()]);
    setQueue(q);
    setApplications(a);
  }, []);

  useEffect(() => {
    listQueue().then(setQueue).catch(() => undefined);
    listApplications().then(setApplications).catch(() => undefined);
    listResumes()
      .then(setResumes)
      .catch(() => undefined);
    getGmailStatus()
      .then(setGmailStatus)
      .catch(() => undefined);
    getNotificationHistory()
      .then(setWhatsappNotifications)
      .catch(() => undefined);
  }, [refresh]);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddToQueue = () =>
    run(async () => {
      const items = parseBulkInput(bulkInput);
      if (items.length === 0) return;
      await submitQueueItems(items);
      setBulkInput("");
      await refresh();
    });

  const handleProcessNext = () =>
    run(async () => {
      const item = await processNextQueueItem();
      if (item) setCurrentItem(item);
      await refresh();
    });

  const handleStartQueue = async () => {
    setRunning(true);
    runningRef.current = true;
    setError(null);
    while (runningRef.current) {
      let item: QueueItem | null;
      try {
        item = await processNextQueueItem();
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Something went wrong.");
        break;
      }
      await refresh();
      if (!item) break; // queue empty
      setCurrentItem(item);
      // Stop the automatic loop on anything that needs a human decision
      // before more jobs should run - paused-for-intervention states, or
      // AUTO_SUBMIT=false's ready_to_submit (which needs manual
      // submission) - rather than silently plowing into the next job.
      if (PAUSED_STATUSES.includes(item.status) || item.status === "ready_to_submit") break;
    }
    runningRef.current = false;
    setRunning(false);
  };

  const handlePauseQueue = () => {
    runningRef.current = false;
    setRunning(false);
  };

  const handleCancel = (id: string) =>
    run(async () => {
      await cancelQueueItem(id);
      await refresh();
    });

  const handleRetry = (id: string) =>
    run(async () => {
      await retryQueueItem(id);
      await refresh();
    });

  const handleDelete = (id: string) =>
    run(async () => {
      await deleteQueueItem(id);
      await refresh();
    });

  // Phase 7C: a read-only match RECOMMENDATION only - never queues,
  // applies, or sends anything, and never changes the item's status.
  const handleMatchJob = async (id: string) => {
    setMatchingId(id);
    setMatchErrors((prev) => ({ ...prev, [id]: "" }));
    try {
      const result = await matchQueueItem(id);
      setMatchResults((prev) => ({ ...prev, [id]: result }));
    } catch (err) {
      setMatchErrors((prev) => ({
        ...prev,
        [id]: err instanceof ApiError ? err.message : "Could not compute a match for this job.",
      }));
    } finally {
      setMatchingId(null);
    }
  };

  const handleResumeProcessing = (id: string) =>
    run(async () => {
      const item = await resumeQueueItem(id);
      setCurrentItem(item);
      await refresh();
    });

  const handleChangeResume = (id: string, resumeId: string) =>
    run(async () => {
      await selectResumeForQueueItem(id, resumeId);
      setResumePickerFor(null);
      await refresh();
    });

  const outreachHref = (item: QueueItem) => {
    const params = new URLSearchParams({ queue_item_id: item.id });
    if (item.company_name) params.set("company", item.company_name);
    if (item.role_title) params.set("role", item.role_title);
    if (item.job_url) params.set("job_url", item.job_url);
    return `/outreach?${params.toString()}`;
  };

  const resumeName = (resumeId: string | null) =>
    resumeId ? resumes.find((r) => r.id === resumeId)?.display_name ?? resumeId : "-";

  const upsertDiscoveryResult = (result: CompanyDiscoveryResult) =>
    setDiscoveryResults((prev) => {
      const others = prev.filter((r) => r.company_name !== result.company_name);
      return [...others, result];
    });

  const handleDiscover = () =>
    run(async () => {
      const names = companyInput
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
      if (names.length === 0) return;
      const { results } = await discoverCompanies(names);
      setDiscoveryResults(results);
      setCompanyInput("");
    });

  const handleChooseCandidate = (companyName: string, domain: string) =>
    run(async () => {
      const { results } = await discoverCompanies([companyName], { chosenDomain: domain });
      if (results[0]) upsertDiscoveryResult(results[0]);
    });

  const toggleJobSelection = (jobUrl: string) =>
    setSelectedJobUrls((prev) => {
      const next = new Set(prev);
      if (next.has(jobUrl)) next.delete(jobUrl);
      else next.add(jobUrl);
      return next;
    });

  const selectAllForCompany = (result: CompanyDiscoveryResult) =>
    setSelectedJobUrls((prev) => {
      const next = new Set(prev);
      result.discovered_jobs.forEach((job) => next.add(job.job_url));
      return next;
    });

  const handleAddSelectedToQueue = () =>
    run(async () => {
      if (selectedJobUrls.size === 0) return;
      await addDiscoveredJobsToQueue([...selectedJobUrls]);
      setSelectedJobUrls(new Set());
      await refresh();
    });

  const emailVerificationItem = queue.find((i) => i.status === "waiting_for_email_verification");
  const humanReviewItem = queue.find(
    (i) => PAUSED_STATUSES.includes(i.status) && i.status !== "waiting_for_email_verification",
  );

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-5xl">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Job Queue</h1>
          {whatsappNotifications && whatsappNotifications.length > 0 && (
            <Link
              href="/whatsapp"
              className="rounded-full border border-zinc-300 px-3 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-400 dark:hover:bg-zinc-800"
              data-testid="whatsapp-summary-badge"
            >
              WhatsApp: {whatsappNotifications.filter((n) => n.status === "sent").length} sent,{" "}
              {whatsappNotifications.filter((n) => n.status === "failed").length} failed
            </Link>
          )}
        </div>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Paste job URLs or company names below. Jobs are processed strictly one at a time.
        </p>
      </div>

      {error && (
        <p
          className="w-full max-w-5xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="jobs-error"
        >
          {error}
        </p>
      )}

      {/* ADD JOBS */}
      <div className={`${sectionClass} w-full max-w-5xl`}>
        <span className={sectionTitleClass}>Add Jobs</span>
        <textarea
          className={`${inputClass} min-h-32`}
          placeholder={"Paste job URLs or company names, one per line.\n\nhttps://company.com/job/123\nhttps://company.com/job/456\nGoogle\nMicrosoft"}
          value={bulkInput}
          onChange={(e) => setBulkInput(e.target.value)}
        />
        <div>
          <button
            type="button"
            onClick={handleAddToQueue}
            disabled={busy || !bulkInput.trim()}
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            Add to Queue
          </button>
        </div>
      </div>

      {/* COMPANY DISCOVERY */}
      <div className={`${sectionClass} w-full max-w-5xl`}>
        <span className={sectionTitleClass}>Company Discovery</span>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Enter one or more company names below. NightOwl will look for the official website and
          careers page and list the jobs it finds - it never adds them to the queue or applies to
          anything automatically. Review the results, then choose which jobs to add.
        </p>
        <textarea
          className={`${inputClass} min-h-20`}
          placeholder={"Company names, one per line.\n\nMicrosoft\nGoogle\nAmazon"}
          value={companyInput}
          onChange={(e) => setCompanyInput(e.target.value)}
        />
        <div>
          <button
            type="button"
            onClick={handleDiscover}
            disabled={busy || !companyInput.trim()}
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            {busy ? "Discovering…" : "Discover Jobs"}
          </button>
        </div>

        {discoveryResults.map((result) => (
          <div
            key={result.company_name}
            className="rounded-md border border-zinc-200 p-4 dark:border-zinc-800"
            data-testid={`discovery-result-${result.company_name}`}
          >
            <p className="font-semibold text-zinc-900 dark:text-zinc-100">{result.company_name}</p>

            {result.requires_human_review && result.candidates.length > 0 && (
              <div
                className="mt-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
                data-testid="discovery-review-required"
              >
                <p className="font-semibold">⚠ COMPANY VERIFICATION REQUIRED</p>
                <p className="mt-1">{result.review_reason}</p>
                <table className="mt-2 min-w-full text-left text-xs">
                  <thead>
                    <tr>
                      <th className="py-1 pr-3">Company</th>
                      <th className="py-1 pr-3">Domain</th>
                      <th className="py-1 pr-3">URL</th>
                      <th className="py-1 pr-3">Confidence</th>
                      <th className="py-1"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.candidates.map((candidate) => (
                      <tr key={candidate.domain}>
                        <td className="py-1 pr-3">{candidate.title}</td>
                        <td className="py-1 pr-3">{candidate.domain}</td>
                        <td className="max-w-xs truncate py-1 pr-3">{candidate.url}</td>
                        <td className="py-1 pr-3">{candidate.confidence.toFixed(2)}</td>
                        <td className="py-1">
                          <button
                            type="button"
                            className="rounded border border-amber-400 bg-white px-2 py-1 text-xs font-medium text-amber-900 hover:bg-amber-100 dark:border-amber-700 dark:bg-zinc-900 dark:text-amber-200"
                            onClick={() => handleChooseCandidate(result.company_name, candidate.domain)}
                          >
                            Use this one
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {result.requires_human_review && result.candidates.length === 0 && (
              <p
                className="mt-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
                data-testid="discovery-unresolved"
              >
                ⚠ {result.review_reason}
              </p>
            )}

            {!result.requires_human_review && (
              <>
                <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
                  <dt className="text-zinc-500 dark:text-zinc-400">Official Website</dt>
                  <dd className="text-zinc-900 dark:text-zinc-100">{result.official_domain}</dd>
                  <dt className="text-zinc-500 dark:text-zinc-400">Careers Page</dt>
                  <dd className="truncate text-zinc-900 dark:text-zinc-100">{result.careers_url}</dd>
                  <dt className="text-zinc-500 dark:text-zinc-400">Confidence</dt>
                  <dd className="text-zinc-900 dark:text-zinc-100">{result.confidence.toFixed(2)}</dd>
                  <dt className="text-zinc-500 dark:text-zinc-400">Source</dt>
                  <dd className="text-zinc-900 dark:text-zinc-100">{result.career_source_type}</dd>
                </dl>

                {result.discovered_jobs.length === 0 ? (
                  <p className="mt-2 text-sm text-zinc-500 dark:text-zinc-400">No open roles found.</p>
                ) : (
                  <div className="mt-2 overflow-x-auto">
                    <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800" data-testid="discovered-jobs-table">
                      <thead>
                        <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
                          <th className="px-3 py-2">
                            <button
                              type="button"
                              className="underline decoration-dotted"
                              onClick={() => selectAllForCompany(result)}
                            >
                              Select All
                            </button>
                          </th>
                          <th className="px-3 py-2">Role</th>
                          <th className="px-3 py-2">Location</th>
                          <th className="px-3 py-2">Type</th>
                          <th className="px-3 py-2">Source</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                        {result.discovered_jobs.map((job) => (
                          <tr key={job.job_url}>
                            <td className="px-3 py-2">
                              <input
                                type="checkbox"
                                aria-label={`Select ${job.title}`}
                                checked={selectedJobUrls.has(job.job_url)}
                                onChange={() => toggleJobSelection(job.job_url)}
                              />
                            </td>
                            <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">{job.title}</td>
                            <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{job.location ?? "-"}</td>
                            <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                              {job.employment_type ?? "-"}
                            </td>
                            <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{job.source}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </div>
        ))}

        {discoveryResults.some((r) => r.discovered_jobs.length > 0) && (
          <div>
            <button
              type="button"
              onClick={handleAddSelectedToQueue}
              disabled={busy || selectedJobUrls.size === 0}
              className="rounded-md border border-emerald-400 px-4 py-2 text-sm font-medium text-emerald-700 hover:bg-emerald-50 disabled:opacity-50 dark:border-emerald-700 dark:text-emerald-300 dark:hover:bg-emerald-950"
            >
              Add Selected to Queue ({selectedJobUrls.size})
            </button>
          </div>
        )}
      </div>

      {/* EMAIL VERIFICATION REQUIRED */}
      {emailVerificationItem && (
        <div
          className="w-full max-w-5xl rounded-md border border-sky-300 bg-sky-50 px-4 py-3 text-sm text-sky-900 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200"
          data-testid="email-verification-banner"
        >
          <p className="font-semibold">✉ EMAIL VERIFICATION REQUIRED</p>
          <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4">
            <dt className="text-sky-700 dark:text-sky-400">Company</dt>
            <dd>{emailVerificationItem.company_name ?? "-"}</dd>
            <dt className="text-sky-700 dark:text-sky-400">Role</dt>
            <dd>{emailVerificationItem.role_title ?? "-"}</dd>
            <dt className="text-sky-700 dark:text-sky-400">Gmail</dt>
            <dd data-testid="email-verification-gmail-status">
              {gmailStatus ? (gmailStatus.status === "connected" ? "Connected" : gmailStatus.status) : "-"}
            </dd>
          </dl>
          <p className="mt-1">Waiting for verification email... {emailVerificationItem.human_review_reason}</p>
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={() => handleResumeProcessing(emailVerificationItem.id)}
              disabled={busy}
              className="rounded-md border border-sky-400 bg-white px-3 py-1.5 text-sm font-medium text-sky-900 hover:bg-sky-100 disabled:opacity-50 dark:border-sky-700 dark:bg-zinc-900 dark:text-sky-200"
            >
              Check Now
            </button>
            <button
              type="button"
              onClick={() => handleCancel(emailVerificationItem.id)}
              disabled={busy}
              className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* HUMAN REVIEW */}
      {humanReviewItem && (
        <div
          className="w-full max-w-5xl rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
          data-testid="human-review-banner"
        >
          <p className="font-semibold">⚠ NightOwl needs your attention</p>
          <p className="mt-1">
            {humanReviewItem.company_name || humanReviewItem.input_value}: {humanReviewItem.human_review_reason}
          </p>
          <button
            type="button"
            onClick={() => handleResumeProcessing(humanReviewItem.id)}
            disabled={busy}
            className="mt-2 rounded-md border border-amber-400 bg-white px-3 py-1.5 text-sm font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50 dark:border-amber-700 dark:bg-zinc-900 dark:text-amber-200"
          >
            Resume Processing
          </button>
        </div>
      )}

      {/* PROCESS CONTROLS */}
      <div className="flex w-full max-w-5xl flex-wrap gap-3">
        <button
          type="button"
          onClick={handleProcessNext}
          disabled={busy || running}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
        >
          Process Next
        </button>
        {!running ? (
          <button
            type="button"
            onClick={handleStartQueue}
            disabled={busy}
            className="rounded-md border border-emerald-400 px-4 py-2 text-sm font-medium text-emerald-700 hover:bg-emerald-50 disabled:opacity-50 dark:border-emerald-700 dark:text-emerald-300 dark:hover:bg-emerald-950"
          >
            Start Queue
          </button>
        ) : (
          <button
            type="button"
            onClick={handlePauseQueue}
            className="rounded-md border border-amber-400 px-4 py-2 text-sm font-medium text-amber-800 hover:bg-amber-50 dark:border-amber-700 dark:text-amber-300 dark:hover:bg-amber-950"
          >
            Pause Queue
          </button>
        )}
      </div>

      {/* CURRENT JOB */}
      {currentItem && (
        <div className={`${sectionClass} w-full max-w-5xl`} data-testid="current-job">
          <span className={sectionTitleClass}>Current Job</span>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
            <dt className="text-zinc-500 dark:text-zinc-400">Company</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">{currentItem.company_name ?? "-"}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Role</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">{currentItem.role_title ?? "-"}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Status</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">
              {STATUS_ICON[currentItem.status]} {currentItem.status}
            </dd>
            <dt className="text-zinc-500 dark:text-zinc-400">URL</dt>
            <dd className="truncate text-zinc-900 dark:text-zinc-100">{currentItem.job_url ?? "-"}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Resume selected</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">{resumeName(currentItem.selected_resume_id)}</dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Match score</dt>
            <dd className="text-zinc-900 dark:text-zinc-100">
              {currentItem.match_score != null ? currentItem.match_score.toFixed(1) : "-"}
            </dd>
          </dl>
        </div>
      )}

      {/* QUEUE */}
      <div className="w-full max-w-5xl overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
        <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
          <thead className="bg-zinc-50 dark:bg-zinc-900">
            <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
              <th className="px-3 py-2"></th>
              <th className="px-3 py-2">Company</th>
              <th className="px-3 py-2">Role</th>
              <th className="px-3 py-2">Resume</th>
              <th className="px-3 py-2">Score</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {queue.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-zinc-500 dark:text-zinc-400" data-testid="queue-empty">
                  No jobs queued yet.
                </td>
              </tr>
            )}
            {queue.map((item) => (
              <Fragment key={item.id}>
              <tr>
                <td className="px-3 py-2">{STATUS_ICON[item.status]}</td>
                <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">
                  {item.company_name || item.input_value}
                </td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{item.role_title ?? "-"}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                  {resumePickerFor === item.id ? (
                    <select
                      className={inputClass}
                      defaultValue=""
                      onChange={(e) => e.target.value && handleChangeResume(item.id, e.target.value)}
                    >
                      <option value="" disabled>
                        Choose resume…
                      </option>
                      {resumes.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.display_name}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <button
                      type="button"
                      className="underline decoration-dotted"
                      onClick={() => setResumePickerFor(item.id)}
                    >
                      {resumeName(item.selected_resume_id)} (Change Resume)
                    </button>
                  )}
                </td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                  {item.match_score != null ? item.match_score.toFixed(1) : "-"}
                </td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{item.status}</td>
                <td className="px-3 py-2">
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className="text-xs text-zinc-600 underline hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100 disabled:opacity-50"
                      onClick={() => handleMatchJob(item.id)}
                      disabled={matchingId === item.id}
                      data-testid={`match-button-${item.id}`}
                    >
                      {matchingId === item.id ? "Matching…" : "Match"}
                    </button>
                    <Link
                      href={outreachHref(item)}
                      className="text-xs text-zinc-600 underline hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                    >
                      Email Recruiter
                    </Link>
                    {(item.status === "pending" || item.status === "waiting_for_email_verification") && (
                      <button
                        type="button"
                        className="text-xs text-zinc-600 underline hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                        onClick={() => handleCancel(item.id)}
                      >
                        Cancel
                      </button>
                    )}
                    {item.status === "failed" && (
                      <button
                        type="button"
                        className="text-xs text-zinc-600 underline hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                        onClick={() => handleRetry(item.id)}
                      >
                        Retry
                      </button>
                    )}
                    {PAUSED_STATUSES.includes(item.status) && (
                      <button
                        type="button"
                        className="text-xs text-amber-700 underline hover:text-amber-900 dark:text-amber-400"
                        onClick={() => handleResumeProcessing(item.id)}
                      >
                        Resume
                      </button>
                    )}
                    {(item.status === "pending" ||
                      item.status === "cancelled" ||
                      item.status === "failed" ||
                      item.status === "skipped" ||
                      item.status === "company_discovery_required") && (
                      <button
                        type="button"
                        className="text-xs text-red-600 underline hover:text-red-800 dark:text-red-400"
                        onClick={() => handleDelete(item.id)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </td>
              </tr>
              {matchErrors[item.id] && (
                <tr>
                  <td colSpan={7} className="px-3 py-2 text-xs text-red-600 dark:text-red-400">
                    {matchErrors[item.id]}
                  </td>
                </tr>
              )}
              {matchResults[item.id] && (
                <tr data-testid={`match-result-${item.id}`}>
                  <td colSpan={7} className="px-3 py-3 bg-zinc-50 dark:bg-zinc-900/50">
                    <MatchResultPanel result={matchResults[item.id]} />
                  </td>
                </tr>
              )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {/* APPLICATION HISTORY */}
      <div className={`${sectionClass} w-full max-w-5xl`}>
        <div className="flex items-center justify-between">
          <span className={sectionTitleClass}>Application History</span>
          <a
            href={applicationsExportCsvUrl()}
            className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm font-medium text-zinc-900 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            Export CSV
          </a>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
            <thead>
              <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
                <th className="px-3 py-2">Company</th>
                <th className="px-3 py-2">Role</th>
                <th className="px-3 py-2">Resume</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Applied</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {applications.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-6 text-center text-zinc-500 dark:text-zinc-400" data-testid="applications-empty">
                    No applications yet.
                  </td>
                </tr>
              )}
              {applications.map((app) => (
                <tr key={app.id}>
                  <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">{app.company_name ?? "-"}</td>
                  <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{app.role_title ?? "-"}</td>
                  <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{app.resume_name ?? "-"}</td>
                  <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{app.status}</td>
                  <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                    {app.submitted_at ? new Date(app.submitted_at).toLocaleDateString() : "-"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
