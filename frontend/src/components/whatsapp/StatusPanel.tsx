"use client";

import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { WhatsAppConnectionStatus, WhatsAppStatus } from "@/lib/types";

const STATUS_LABEL: Record<WhatsAppConnectionStatus, string> = {
  disabled: "Disabled",
  disconnected: "Disconnected",
  auth_required: "Authentication Required",
  connecting: "Connecting",
  connected: "Connected",
  reconnecting: "Reconnecting",
  error: "Error",
};

function Badge({ status }: { status: WhatsAppConnectionStatus }) {
  const toneClass =
    status === "connected"
      ? "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
      : status === "connecting" || status === "reconnecting"
        ? "border-sky-300 bg-sky-50 text-sky-700 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-300"
        : status === "auth_required" || status === "error"
          ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
          : "border-zinc-300 bg-zinc-50 text-zinc-600 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400";
  return (
    <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${toneClass}`} data-testid="whatsapp-status-badge">
      {STATUS_LABEL[status]}
    </span>
  );
}

interface Props {
  status: WhatsAppStatus | null;
  busy: boolean;
  testResult: string | null;
  testError: string | null;
  onConnect: () => void;
  onDisconnect: () => void;
  onTest: () => void;
}

export default function StatusPanel({ status, busy, testResult, testError, onConnect, onDisconnect, onTest }: Props) {
  return (
    <div className={`${sectionClass} w-full max-w-2xl`}>
      <span className={sectionTitleClass}>WhatsApp Connection</span>

      {status && (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
          <dt className="text-zinc-500 dark:text-zinc-400">Status</dt>
          <dd className="col-span-2 sm:col-span-1">
            <Badge status={status.status} />
          </dd>
          <dt className="text-zinc-500 dark:text-zinc-400">Sending account</dt>
          <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1" data-testid="whatsapp-sending-account">
            {status.sending_account ?? "-"}
          </dd>
          <dt className="text-zinc-500 dark:text-zinc-400">Notification recipient</dt>
          <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1" data-testid="whatsapp-recipient">
            {status.notification_recipient ?? "-"}
          </dd>
          <dt className="text-zinc-500 dark:text-zinc-400">Last connected</dt>
          <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1">
            {status.last_connected_at ? new Date(status.last_connected_at).toLocaleString() : "-"}
          </dd>
          {status.error_message && (
            <>
              <dt className="text-zinc-500 dark:text-zinc-400">Error</dt>
              <dd className="col-span-2 text-red-700 dark:text-red-400 sm:col-span-2">{status.error_message}</dd>
            </>
          )}
        </dl>
      )}

      {status?.status === "auth_required" && status.qr && (
        <div className="flex flex-col items-center gap-2 rounded-md border border-amber-200 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950">
          <p className="text-sm font-medium text-amber-800 dark:text-amber-200" data-testid="whatsapp-qr-hint">
            Scan this QR code with your DEDICATED WhatsApp account - never your personal WhatsApp.
          </p>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={status.qr} alt="Scan this QR code with your dedicated WhatsApp account" data-testid="whatsapp-qr-image" className="h-48 w-48" />
        </div>
      )}

      {(status?.status === "connecting" || status?.status === "reconnecting") && (
        <p className="text-sm text-sky-700 dark:text-sky-300" data-testid="whatsapp-connecting-hint">
          Connecting to the dedicated WhatsApp account - this page will update automatically.
        </p>
      )}

      {testResult && (
        <p className="text-sm text-emerald-700 dark:text-emerald-300" data-testid="whatsapp-test-success">
          {testResult}
        </p>
      )}
      {testError && (
        <p className="text-sm text-red-700 dark:text-red-400" data-testid="whatsapp-test-error">
          {testError}
        </p>
      )}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={onConnect}
          disabled={busy || status?.status === "connected" || status?.status === "disabled"}
          className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
        >
          Connect WhatsApp
        </button>
        <button
          type="button"
          onClick={onDisconnect}
          disabled={busy || !status || status.status === "disconnected" || status.status === "disabled"}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
        >
          Disconnect
        </button>
        <button
          type="button"
          onClick={onTest}
          disabled={busy || status?.status !== "connected"}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
        >
          Send Test Notification
        </button>
      </div>
    </div>
  );
}
