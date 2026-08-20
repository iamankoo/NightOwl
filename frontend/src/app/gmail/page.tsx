"use client";

import { useEffect, useRef, useState } from "react";

import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { ApiError } from "@/lib/apiClient";
import { authorizeGmailSend, connectGmail, disconnectGmail, getGmailStatus, testGmailConnection } from "@/lib/gmailApi";
import type { GmailConnectionStatus, GmailStatus } from "@/lib/types";

const STATUS_LABEL: Record<GmailConnectionStatus, string> = {
  disconnected: "Disconnected",
  authorizing: "Authorizing",
  connected: "Connected",
  auth_required: "Authentication Required",
  error: "Error",
};

function Badge({ status }: { status: GmailConnectionStatus }) {
  const toneClass =
    status === "connected"
      ? "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
      : status === "authorizing"
        ? "border-sky-300 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-300"
        : status === "auth_required" || status === "error"
          ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
          : "border-zinc-300 bg-zinc-50 text-zinc-600 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400";
  return (
    <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${toneClass}`} data-testid="gmail-status-badge">
      {STATUS_LABEL[status]}
    </span>
  );
}

export default function GmailPage() {
  const [status, setStatus] = useState<GmailStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = async () => {
    const s = await getGmailStatus();
    setStatus(s);
    return s;
  };

  useEffect(() => {
    getGmailStatus().then(setStatus).catch(() => undefined);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const startPollingWhileAuthorizing = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      const s = await refresh().catch(() => null);
      if (!s || s.status !== "authorizing") {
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
      await connectGmail();
      await refresh();
      startPollingWhileAuthorizing();
    });

  const handleDisconnect = () =>
    run(async () => {
      await disconnectGmail();
      await refresh();
    });

  const handleTestConnection = () =>
    run(async () => {
      await testGmailConnection();
      await refresh();
    });

  const handleAuthorizeSend = () =>
    run(async () => {
      await authorizeGmailSend();
      await refresh();
      startPollingWhileAuthorizing();
    });

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-2xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Gmail</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          NightOwl uses a read-only Gmail connection only to check for application-verification emails
          (OTPs/verification links) while an application is actively waiting for one. It never reads your
          whole mailbox, never sends email, and never stores your Google password.
        </p>
      </div>

      {error && (
        <p
          className="w-full max-w-2xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="gmail-error"
        >
          {error}
        </p>
      )}

      <div className={`${sectionClass} w-full max-w-2xl`}>
        <span className={sectionTitleClass}>Gmail Connection</span>

        {status && (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
            <dt className="text-zinc-500 dark:text-zinc-400">Status</dt>
            <dd className="col-span-2 sm:col-span-1">
              <Badge status={status.status} />
            </dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Connected account</dt>
            <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1" data-testid="gmail-email">
              {status.email_address ?? "-"}
            </dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Last verified</dt>
            <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1">
              {status.last_verified_at ? new Date(status.last_verified_at).toLocaleString() : "-"}
            </dd>
            <dt className="text-zinc-500 dark:text-zinc-400">Outreach sending</dt>
            <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1" data-testid="gmail-send-authorized">
              {status.send_authorized ? "Authorized" : "Not authorized"}
            </dd>
            {status.error_message && (
              <>
                <dt className="text-zinc-500 dark:text-zinc-400">Error</dt>
                <dd className="col-span-2 text-red-700 dark:text-red-400 sm:col-span-2">{status.error_message}</dd>
              </>
            )}
          </dl>
        )}

        {status?.status === "authorizing" && (
          <p className="text-sm text-sky-700 dark:text-sky-300" data-testid="gmail-authorizing-hint">
            A dedicated NightOwl browser window opened for you to sign in to Google. Complete sign-in there -
            this page will update automatically.
          </p>
        )}

        {status?.status === "connected" && !status.send_authorized && (
          <p className="text-sm text-zinc-600 dark:text-zinc-400" data-testid="gmail-send-authorize-hint">
            NightOwl needs a separate permission to send outreach emails from your Gmail account. This is
            optional - Gmail stays read-only until you explicitly grant it.
          </p>
        )}

        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={handleConnect}
            disabled={busy || status?.status === "connected"}
            className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            Connect Gmail
          </button>
          <button
            type="button"
            onClick={handleDisconnect}
            disabled={busy || !status || status.status === "disconnected"}
            className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            Disconnect Gmail
          </button>
          <button
            type="button"
            onClick={handleTestConnection}
            disabled={busy}
            className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            Test Connection
          </button>
          <button
            type="button"
            onClick={handleAuthorizeSend}
            disabled={busy || status?.status !== "connected" || status?.send_authorized}
            className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            Authorize Sending
          </button>
        </div>
      </div>
    </div>
  );
}
