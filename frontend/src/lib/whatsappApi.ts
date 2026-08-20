import { getJson, sendJson } from "@/lib/apiClient";
import type { ApplicationNotification, TestNotificationResult, WhatsAppStatus } from "@/lib/types";

export function getWhatsAppStatus(): Promise<WhatsAppStatus> {
  return getJson<WhatsAppStatus>("/api/whatsapp/status");
}

export function connectWhatsApp(): Promise<WhatsAppStatus> {
  return sendJson<WhatsAppStatus>("/api/whatsapp/connect", "POST");
}

export function disconnectWhatsApp(): Promise<WhatsAppStatus> {
  return sendJson<WhatsAppStatus>("/api/whatsapp/disconnect", "POST");
}

export function sendTestNotification(): Promise<TestNotificationResult> {
  return sendJson<TestNotificationResult>("/api/whatsapp/test", "POST");
}

export function getNotificationHistory(): Promise<ApplicationNotification[]> {
  return getJson<ApplicationNotification[]>("/api/whatsapp/notifications");
}

export function retryNotification(id: string): Promise<ApplicationNotification> {
  return sendJson<ApplicationNotification>(`/api/whatsapp/notifications/${id}/retry`, "POST");
}
