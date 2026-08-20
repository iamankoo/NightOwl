"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import AvailabilityPanel from "@/components/outreach/AvailabilityPanel";
import CreateOutreachForm, { OutreachPrefill } from "@/components/outreach/CreateOutreachForm";
import EmailPreview from "@/components/outreach/EmailPreview";
import SentHistory from "@/components/outreach/SentHistory";
import TemplateManager from "@/components/outreach/TemplateManager";
import { ApiError } from "@/lib/apiClient";
import {
  createAvailabilityRule,
  createOutreachDraft,
  createTemplate,
  deleteAvailabilityRule,
  deleteTemplate,
  getAvailability,
  getOutreachHistory,
  listAvailabilityRules,
  listTemplates,
  sendOutreach,
  updateTemplate,
} from "@/lib/outreachApi";
import type {
  AvailabilityResult,
  AvailabilityRule,
  AvailabilityRuleInput,
  ComposeOutreachInput,
  EmailTemplate,
  EmailTemplateInput,
  OutreachDraft,
  OutreachEmailRecord,
  WorkMode,
} from "@/lib/types";

function useOutreachPrefill(): OutreachPrefill | null {
  const searchParams = useSearchParams();
  return useMemo(() => {
    const queueItemId = searchParams.get("queue_item_id");
    const companyName = searchParams.get("company");
    const roleTitle = searchParams.get("role");
    const workMode = searchParams.get("work_mode") as WorkMode | null;
    const jobUrl = searchParams.get("job_url");
    if (!queueItemId && !companyName && !roleTitle && !workMode && !jobUrl) return null;
    return {
      queue_item_id: queueItemId,
      company_name: companyName,
      role_title: roleTitle,
      work_mode: workMode,
      job_url: jobUrl,
    };
  }, [searchParams]);
}

function OutreachPageWithPrefill() {
  const prefill = useOutreachPrefill();
  return <OutreachPageContent prefill={prefill} />;
}

export default function OutreachPage() {
  return (
    <Suspense fallback={null}>
      <OutreachPageWithPrefill />
    </Suspense>
  );
}

function OutreachPageContent({ prefill }: { prefill: OutreachPrefill | null }) {
  const [templates, setTemplates] = useState<EmailTemplate[]>([]);
  const [availability, setAvailability] = useState<AvailabilityResult[]>([]);
  const [rules, setRules] = useState<AvailabilityRule[]>([]);
  const [history, setHistory] = useState<OutreachEmailRecord[]>([]);
  const [draft, setDraft] = useState<OutreachDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sendResult, setSendResult] = useState<{ status: string; gmailMessageId: string | null } | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const [lastComposeInput, setLastComposeInput] = useState<ComposeOutreachInput | null>(null);

  const refreshAll = useCallback(async () => {
    const [t, a, r, h] = await Promise.all([
      listTemplates(),
      getAvailability(),
      listAvailabilityRules(),
      getOutreachHistory(),
    ]);
    setTemplates(t);
    setAvailability(a);
    setRules(r);
    setHistory(h);
  }, []);

  useEffect(() => {
    listTemplates().then(setTemplates).catch(() => undefined);
    getAvailability().then(setAvailability).catch(() => undefined);
    listAvailabilityRules().then(setRules).catch(() => undefined);
    getOutreachHistory().then(setHistory).catch(() => undefined);
  }, []);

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

  const handleGenerateDraft = (input: ComposeOutreachInput) =>
    run(async () => {
      setLastComposeInput(input);
      setSendResult(null);
      setSendError(null);
      const result = await createOutreachDraft(input);
      setDraft(result);
    });

  const handleRegenerate = () => {
    if (!lastComposeInput) return;
    handleGenerateDraft(lastComposeInput);
  };

  const handleApproveAndSend = () =>
    run(async () => {
      if (!draft?.id) return;
      setSendError(null);
      try {
        const result = await sendOutreach(draft.id, false);
        setSendResult({ status: result.outreach_email.status, gmailMessageId: result.outreach_email.gmail_message_id });
        await refreshAll();
      } catch (err) {
        setSendError(err instanceof ApiError ? err.message : "Something went wrong.");
      }
    });

  const handleCreateTemplate = (input: EmailTemplateInput) =>
    run(async () => {
      await createTemplate(input);
      await refreshAll();
    });

  const handleUpdateTemplate = (id: string, input: EmailTemplateInput) =>
    run(async () => {
      await updateTemplate(id, input);
      await refreshAll();
    });

  const handleDeleteTemplate = (id: string) =>
    run(async () => {
      await deleteTemplate(id);
      await refreshAll();
    });

  const handleCreateRule = (input: AvailabilityRuleInput) =>
    run(async () => {
      await createAvailabilityRule(input);
      await refreshAll();
    });

  const handleDeleteRule = (id: string) =>
    run(async () => {
      await deleteAvailabilityRule(id);
      await refreshAll();
    });

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-5xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Cold Email &amp; Recruiter Outreach</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Draft, preview, and send recruiter/hiring-manager outreach, referral requests, applications, and
          follow-ups - for internships and full-time, part-time, contract, and research opportunities. Nothing is
          ever sent without your explicit approval.
        </p>
      </div>

      {error && (
        <p
          className="w-full max-w-5xl rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
          data-testid="outreach-error"
        >
          {error}
        </p>
      )}

      <div className="w-full max-w-5xl">
        <CreateOutreachForm templates={templates} busy={busy} prefill={prefill} onSubmit={handleGenerateDraft} />
      </div>

      <div className="w-full max-w-5xl">
        <EmailPreview
          draft={draft}
          busy={busy}
          sendResult={sendResult}
          sendError={sendError}
          onRegenerate={handleRegenerate}
          onApproveAndSend={handleApproveAndSend}
        />
      </div>

      <div className="w-full max-w-5xl">
        <TemplateManager
          templates={templates}
          busy={busy}
          onCreate={handleCreateTemplate}
          onUpdate={handleUpdateTemplate}
          onDelete={handleDeleteTemplate}
        />
      </div>

      <div className="w-full max-w-5xl">
        <SentHistory history={history} />
      </div>

      <div className="w-full max-w-5xl">
        <AvailabilityPanel
          availability={availability}
          rules={rules}
          busy={busy}
          onCreateRule={handleCreateRule}
          onDeleteRule={handleDeleteRule}
        />
      </div>
    </div>
  );
}
