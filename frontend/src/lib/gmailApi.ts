import { getJson, sendJson } from "@/lib/apiClient";
import type { GmailConnectResult, GmailStatus } from "@/lib/types";

export function getGmailStatus(): Promise<GmailStatus> {
  return getJson<GmailStatus>("/api/gmail/status");
}

export function connectGmail(): Promise<GmailConnectResult> {
  return sendJson<GmailConnectResult>("/api/gmail/connect", "POST");
}

export function disconnectGmail(): Promise<GmailStatus> {
  return sendJson<GmailStatus>("/api/gmail/disconnect", "POST");
}

export function testGmailConnection(): Promise<GmailStatus> {
  return sendJson<GmailStatus>("/api/gmail/test-connection", "POST");
}

export function authorizeGmailSend(): Promise<GmailConnectResult> {
  return sendJson<GmailConnectResult>("/api/gmail/authorize-send", "POST");
}
