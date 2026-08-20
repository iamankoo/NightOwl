"use client";

import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { ApplicationNotification } from "@/lib/types";

interface Props {
  history: ApplicationNotification[];
  busy: boolean;
  onRetry: (id: string) => void;
}

const STATUS_LABEL: Record<ApplicationNotification["status"], string> = {
  pending: "Pending",
  sent: "Sent",
  failed: "Failed",
};

const TYPE_LABEL: Record<ApplicationNotification["notification_type"], string> = {
  application_submitted: "Submitted",
  captcha_required: "🚨 CAPTCHA",
};

export default function NotificationHistory({ history, busy, onRetry }: Props) {
  return (
    <div className={sectionClass} data-testid="notification-history-section">
      <span className={sectionTitleClass}>Notification History</span>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800" data-testid="notification-history-table">
          <thead>
            <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
              <th className="px-3 py-2">Type</th>
              <th className="px-3 py-2">Company</th>
              <th className="px-3 py-2">Role</th>
              <th className="px-3 py-2">Application</th>
              <th className="px-3 py-2">WhatsApp</th>
              <th className="px-3 py-2">Sent</th>
              <th className="px-3 py-2">Error</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {history.length === 0 && (
              <tr>
                <td colSpan={8} className="px-3 py-6 text-center text-zinc-500 dark:text-zinc-400" data-testid="notification-history-empty">
                  No application notifications yet.
                </td>
              </tr>
            )}
            {history.map((n) => (
              <tr key={n.id} data-testid={`notification-row-${n.id}`}>
                <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">{TYPE_LABEL[n.notification_type]}</td>
                <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">{n.company_name ?? "-"}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{n.role_title ?? "-"}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{n.application_status ?? "-"}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{STATUS_LABEL[n.status]}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                  {n.sent_at ? new Date(n.sent_at).toLocaleString() : "-"}
                </td>
                <td className="px-3 py-2 text-red-700 dark:text-red-400">{n.error_message ?? "-"}</td>
                <td className="px-3 py-2">
                  {n.status === "failed" && (
                    <button
                      type="button"
                      onClick={() => onRetry(n.id)}
                      disabled={busy}
                      className="rounded-md border border-zinc-300 px-3 py-1 text-xs font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
                    >
                      Retry
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
