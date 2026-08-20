import { getJson, sendJson } from "@/lib/apiClient";
import type {
  BrowserAnalyzeFormResult,
  BrowserFillResult,
  BrowserPageInfo,
  BrowserSessionInfo,
  BrowserStatus,
  BrowserSubmitResult,
} from "@/lib/types";

export function openBrowser(url: string): Promise<BrowserPageInfo> {
  return sendJson<BrowserPageInfo>("/api/browser/open", "POST", { url });
}

export function inspectPage(sessionId: string): Promise<BrowserPageInfo> {
  return sendJson<BrowserPageInfo>("/api/browser/inspect", "POST", { session_id: sessionId });
}

export function analyzeForm(sessionId: string): Promise<BrowserAnalyzeFormResult> {
  return sendJson<BrowserAnalyzeFormResult>("/api/browser/analyze-form", "POST", {
    session_id: sessionId,
  });
}

export interface FillFieldsParams {
  sessionId: string;
  resumeId?: string;
  jobDescription?: string;
}

export function fillFields(params: FillFieldsParams): Promise<BrowserFillResult> {
  return sendJson<BrowserFillResult>("/api/browser/fill", "POST", {
    session_id: params.sessionId,
    resume_id: params.resumeId || null,
    job_description: params.jobDescription || null,
  });
}

export function closeBrowser(sessionId: string): Promise<BrowserSessionInfo> {
  return sendJson<BrowserSessionInfo>("/api/browser/close", "POST", { session_id: sessionId });
}

export function resumeAfterHuman(sessionId: string): Promise<BrowserPageInfo> {
  return sendJson<BrowserPageInfo>("/api/browser/resume", "POST", { session_id: sessionId });
}

export function submitApplication(sessionId: string): Promise<BrowserSubmitResult> {
  return sendJson<BrowserSubmitResult>("/api/browser/submit", "POST", { session_id: sessionId });
}

export function getBrowserStatus(): Promise<BrowserStatus> {
  return getJson<BrowserStatus>("/api/browser/status");
}
