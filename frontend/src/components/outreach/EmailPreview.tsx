"use client";

import { OPPORTUNITY_TYPE_LABEL, WORK_MODE_LABEL } from "@/components/outreach/optionLabels";
import { sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { OutreachDraft } from "@/lib/types";

interface Props {
  draft: OutreachDraft | null;
  busy: boolean;
  sendResult: { status: string; gmailMessageId: string | null } | null;
  sendError: string | null;
  onRegenerate: () => void;
  onApproveAndSend: () => void;
}

export default function EmailPreview({ draft, busy, sendResult, sendError, onRegenerate, onApproveAndSend }: Props) {
  if (!draft) {
    return (
      <div className={sectionClass} data-testid="email-preview-section">
        <span className={sectionTitleClass}>Email Preview</span>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">Generate a draft to see a preview here.</p>
      </div>
    );
  }

  const canSend = draft.id !== null && draft.is_valid && !draft.requires_human_review && !busy;

  return (
    <div className={sectionClass} data-testid="email-preview-section">
      <span className={sectionTitleClass}>Email Preview</span>

      <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
        <dt className="text-zinc-500 dark:text-zinc-400">To</dt>
        <dd className="col-span-2 text-zinc-900 dark:text-zinc-100 sm:col-span-1" data-testid="preview-to">
          {draft.recipient_email}
        </dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Company</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{draft.company_name}</dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Role</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{draft.role_title ?? "-"}</dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Opportunity Type</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{OPPORTUNITY_TYPE_LABEL[draft.opportunity_type]}</dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Work Mode</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{WORK_MODE_LABEL[draft.work_mode]}</dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Availability</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{draft.availability_message || "-"}</dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Template</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{draft.template_name ?? "-"}</dd>
        <dt className="text-zinc-500 dark:text-zinc-400">Resume</dt>
        <dd className="text-zinc-900 dark:text-zinc-100">{draft.resume_name ?? "-"}</dd>
      </dl>

      <div className="flex flex-col gap-1">
        <span className={labelStyle}>Subject</span>
        <p className="rounded-md border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-800 dark:bg-zinc-950" data-testid="preview-subject">
          {draft.subject}
        </p>
      </div>

      <div className="flex flex-col gap-1">
        <span className={labelStyle}>Body</span>
        <pre
          className="whitespace-pre-wrap rounded-md border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm font-sans dark:border-zinc-800 dark:bg-zinc-950"
          data-testid="preview-body"
        >
          {draft.body}
        </pre>
      </div>

      {draft.validation_errors.length > 0 && (
        <div
          className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="preview-validation-errors"
        >
          <p className="font-semibold">Cannot send yet:</p>
          <ul className="list-inside list-disc">
            {draft.validation_errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      )}

      {draft.requires_human_review && draft.review_reason && (
        <p
          className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
          data-testid="preview-human-review"
        >
          ⚠ {draft.review_reason}
        </p>
      )}

      {draft.duplicate_warning && (
        <p
          className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
          data-testid="preview-duplicate-warning"
        >
          ⚠ {draft.duplicate_warning}
        </p>
      )}

      {sendError && (
        <p
          className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="preview-send-error"
        >
          {sendError}
        </p>
      )}

      {sendResult && (
        <p
          className="rounded-md border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
          data-testid="preview-send-result"
        >
          Status: {sendResult.status}
          {sendResult.gmailMessageId ? ` (Gmail message ${sendResult.gmailMessageId})` : ""}
        </p>
      )}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={onRegenerate}
          disabled={busy}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
        >
          Regenerate
        </button>
        <button
          type="button"
          onClick={onApproveAndSend}
          disabled={!canSend}
          className="rounded-md border border-emerald-400 px-4 py-2 text-sm font-medium text-emerald-700 hover:bg-emerald-50 disabled:opacity-50 dark:border-emerald-700 dark:text-emerald-300 dark:hover:bg-emerald-950"
        >
          Approve & Send
        </button>
      </div>
    </div>
  );
}

const labelStyle = "text-sm font-medium text-zinc-700 dark:text-zinc-300";
