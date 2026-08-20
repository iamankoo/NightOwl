"use client";

import { OUTREACH_TYPE_LABEL } from "@/components/outreach/optionLabels";
import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { OutreachEmailRecord } from "@/lib/types";

interface Props {
  history: OutreachEmailRecord[];
}

export default function SentHistory({ history }: Props) {
  return (
    <div className={sectionClass} data-testid="sent-history-section">
      <span className={sectionTitleClass}>Sent History</span>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800" data-testid="sent-history-table">
          <thead>
            <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
              <th className="px-3 py-2">Recipient</th>
              <th className="px-3 py-2">Company</th>
              <th className="px-3 py-2">Role</th>
              <th className="px-3 py-2">Type</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Sent</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {history.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-zinc-500 dark:text-zinc-400" data-testid="sent-history-empty">
                  No outreach emails yet.
                </td>
              </tr>
            )}
            {history.map((h) => (
              <tr key={h.id}>
                <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">{h.recipient_email}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{h.company_name}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{h.role_title ?? "-"}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{OUTREACH_TYPE_LABEL[h.outreach_type]}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{h.status}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                  {h.sent_at ? new Date(h.sent_at).toLocaleString() : "-"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
