"use client";

import { useEffect, useRef, useState } from "react";

import NotificationHistory from "@/components/whatsapp/NotificationHistory";
import StatusPanel from "@/components/whatsapp/StatusPanel";
import { ApiError } from "@/lib/apiClient";
import {
  connectWhatsApp,
  disconnectWhatsApp,
  getNotificationHistory,
  getWhatsAppStatus,
  retryNotification,
  sendTestNotification,
} from "@/lib/whatsappApi";
import type { ApplicationNotification, WhatsAppStatus } from "@/lib/types";

const POLL_STATUSES = new Set(["connecting", "auth_required", "reconnecting"]);

export default function WhatsAppPage() {
  const [status, setStatus] = useState<WhatsAppStatus | null>(null);
  const [history, setHistory] = useState<ApplicationNotification[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [testError, setTestError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refreshStatus = async () => {
    const s = await getWhatsAppStatus();
    setStatus(s);
    return s;
  };

  const refreshHistory = async () => {
    const h = await getNotificationHistory();
    setHistory(h);
    return h;
  };

  useEffect(() => {
    getWhatsAppStatus().then(setStatus).catch(() => undefined);
    getNotificationHistory().then(setHistory).catch(() => undefined);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const startPollingWhileConnecting = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      const s = await refreshStatus().catch(() => null);
      if (!s || !POLL_STATUSES.has(s.status)) {
        if (pollRef.current) clearInterval(pollRef.current);
      }
    }, 3000);
  };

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

  const handleConnect = () =>
    run(async () => {
      const s = await connectWhatsApp();
      setStatus(s);
      if (POLL_STATUSES.has(s.status)) startPollingWhileConnecting();
    });

  const handleDisconnect = () =>
    run(async () => {
      await disconnectWhatsApp();
      await refreshStatus();
    });

  const handleTest = () =>
    run(async () => {
      setTestResult(null);
      setTestError(null);
      const result = await sendTestNotification();
      if (result.sent) {
        setTestResult("Test notification sent - check your configured WhatsApp number.");
      } else {
        setTestError(result.error_message ?? "The test notification could not be sent.");
      }
    });

  const handleRetry = (id: string) =>
    run(async () => {
      await retryNotification(id);
      await refreshHistory();
    });

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-2xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">WhatsApp Notifications</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          NightOwl uses a dedicated, local WhatsApp account - never your personal one - to message you the moment
          a queued application is confirmed submitted. It never reads your chats, contacts, or groups, and only
          ever sends to the notification number configured on the server.
        </p>
      </div>

      {error && (
        <p
          className="w-full max-w-2xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="whatsapp-error"
        >
          {error}
        </p>
      )}

      <StatusPanel
        status={status}
        busy={busy}
        testResult={testResult}
        testError={testError}
        onConnect={handleConnect}
        onDisconnect={handleDisconnect}
        onTest={handleTest}
      />

      <div className="w-full max-w-2xl">
        <NotificationHistory history={history} busy={busy} onRetry={handleRetry} />
      </div>
    </div>
  );
}
