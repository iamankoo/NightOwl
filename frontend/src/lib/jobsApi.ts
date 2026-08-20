import { getJson, sendJson } from "@/lib/apiClient";
import type {
  DiscoverCompanyBatchResult,
  JobApplicationRecord,
  JobMatchResult,
  QueueItem,
  QueueItemDetail,
  QueueItemInput,
  QueueSubmissionResult,
} from "@/lib/types";

export function submitQueueItems(items: QueueItemInput[]): Promise<QueueSubmissionResult> {
  return sendJson<QueueSubmissionResult>("/api/jobs/queue", "POST", { items });
}

export function listQueue(): Promise<QueueItem[]> {
  return getJson<QueueItem[]>("/api/jobs/queue");
}

export function getQueueItem(id: string): Promise<QueueItemDetail> {
  return getJson<QueueItemDetail>(`/api/jobs/queue/${id}`);
}

export function cancelQueueItem(id: string): Promise<QueueItem> {
  return sendJson<QueueItem>(`/api/jobs/queue/${id}/cancel`, "POST");
}

export function retryQueueItem(id: string): Promise<QueueItem> {
  return sendJson<QueueItem>(`/api/jobs/queue/${id}/retry`, "POST");
}

export function deleteQueueItem(id: string): Promise<void> {
  return sendJson<void>(`/api/jobs/queue/${id}`, "DELETE");
}

export function selectResumeForQueueItem(id: string, resumeId: string): Promise<QueueItem> {
  return sendJson<QueueItem>(`/api/jobs/queue/${id}/select-resume`, "POST", { resume_id: resumeId });
}

export function processNextQueueItem(): Promise<QueueItem | null> {
  return sendJson<QueueItem | null>("/api/jobs/queue/process-next", "POST");
}

export function resumeQueueItem(id: string): Promise<QueueItem> {
  return sendJson<QueueItem>(`/api/jobs/queue/${id}/resume`, "POST");
}

export function listApplications(): Promise<JobApplicationRecord[]> {
  return getJson<JobApplicationRecord[]>("/api/jobs/applications");
}

export function applicationsExportCsvUrl(): string {
  const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  return `${base}/api/jobs/applications/export.csv`;
}

export function discoverCompanies(
  companyNames: string[],
  options?: { chosenDomain?: string; forceRefresh?: boolean },
): Promise<DiscoverCompanyBatchResult> {
  return sendJson<DiscoverCompanyBatchResult>("/api/jobs/discover-company", "POST", {
    company_names: companyNames,
    chosen_domain: options?.chosenDomain ?? null,
    force_refresh: options?.forceRefresh ?? false,
  });
}

export function addDiscoveredJobsToQueue(jobUrls: string[]): Promise<QueueSubmissionResult> {
  return sendJson<QueueSubmissionResult>("/api/jobs/discover-company/add-to-queue", "POST", {
    job_urls: jobUrls,
  });
}

/** Phase 7C: an explainable match RECOMMENDATION only - never queues,
 * applies, or sends anything. */
export function matchQueueItem(queueItemId: string): Promise<JobMatchResult> {
  return sendJson<JobMatchResult>("/api/jobs/match", "POST", { queue_item_id: queueItemId });
}
