"use client";

import { useState } from "react";

import { inputClass, labelClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { OPPORTUNITY_TYPE_OPTIONS, OUTREACH_TYPE_OPTIONS, WORK_MODE_OPTIONS } from "@/components/outreach/optionLabels";
import type { ComposeOutreachInput, EmailTemplate, OpportunityType, OutreachType, WorkMode } from "@/lib/types";

export interface OutreachPrefill {
  queue_item_id?: string | null;
  company_name?: string | null;
  role_title?: string | null;
  work_mode?: WorkMode | null;
  job_url?: string | null;
}

interface Props {
  templates: EmailTemplate[];
  busy: boolean;
  prefill?: OutreachPrefill | null;
  onSubmit: (input: ComposeOutreachInput) => void;
}

export default function CreateOutreachForm({ templates, busy, prefill, onSubmit }: Props) {
  // Lazily seeded from `prefill` (the job-to-outreach query params - see
  // /outreach's useOutreachPrefill) on this component's first render only,
  // not re-synced via an effect: the prefill is a one-time "arrived here
  // from the Jobs page" starting point, not a value this form should keep
  // tracking after the user starts editing it.
  const [recipientEmail, setRecipientEmail] = useState("");
  const [recruiterFirstName, setRecruiterFirstName] = useState("");
  const [recruiterFullName, setRecruiterFullName] = useState("");
  const [companyName, setCompanyName] = useState(prefill?.company_name ?? "");
  const [roleTitle, setRoleTitle] = useState(prefill?.role_title ?? "");
  const [roleLocation, setRoleLocation] = useState("");
  const [jobUrl, setJobUrl] = useState(prefill?.job_url ?? "");
  const [queueItemId] = useState<string | null>(prefill?.queue_item_id ?? null);
  const [opportunityType, setOpportunityType] = useState<OpportunityType>("full_time");
  const [outreachType, setOutreachType] = useState<OutreachType>("recruiter_outreach");
  const [workMode, setWorkMode] = useState<WorkMode>(prefill?.work_mode ?? "unspecified");
  const [templateId, setTemplateId] = useState("");
  const [resumeId, setResumeId] = useState("");
  const [attachResume, setAttachResume] = useState(false);
  const [useAiPersonalization, setUseAiPersonalization] = useState(false);

  const matchingTemplates = templates.filter((t) => t.is_active && t.outreach_type === outreachType);

  const handleSubmit = () => {
    onSubmit({
      recipient_email: recipientEmail,
      recipient_first_name: recruiterFirstName || null,
      recipient_full_name: recruiterFullName || null,
      company_name: companyName,
      role_title: roleTitle || null,
      role_location: roleLocation || null,
      job_url: jobUrl || null,
      queue_item_id: queueItemId,
      opportunity_type: opportunityType,
      outreach_type: outreachType,
      work_mode: workMode,
      template_id: templateId || null,
      resume_id: resumeId || null,
      attach_resume: attachResume,
      use_ai_personalization: useAiPersonalization,
    });
  };

  const canSubmit = recipientEmail.trim() !== "" && companyName.trim() !== "" && !busy;

  return (
    <div className={sectionClass} data-testid="create-outreach-section">
      <span className={sectionTitleClass}>Create Outreach</span>
      {queueItemId && (
        <p className="text-sm text-sky-700 dark:text-sky-300" data-testid="outreach-job-linked-hint">
          Linked to job queue item {queueItemId}
        </p>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-recipient-email">
            Recipient email
          </label>
          <input
            id="outreach-recipient-email"
            className={inputClass}
            value={recipientEmail}
            onChange={(e) => setRecipientEmail(e.target.value)}
            placeholder="recruiter@company.com"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-recruiter-first-name">
            Recruiter first name (optional)
          </label>
          <input
            id="outreach-recruiter-first-name"
            className={inputClass}
            value={recruiterFirstName}
            onChange={(e) => setRecruiterFirstName(e.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-recruiter-full-name">
            Recruiter full name (optional)
          </label>
          <input
            id="outreach-recruiter-full-name"
            className={inputClass}
            value={recruiterFullName}
            onChange={(e) => setRecruiterFullName(e.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-company">
            Company
          </label>
          <input
            id="outreach-company"
            className={inputClass}
            value={companyName}
            onChange={(e) => setCompanyName(e.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-role">
            Role
          </label>
          <input id="outreach-role" className={inputClass} value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-role-location">
            Role location (optional)
          </label>
          <input
            id="outreach-role-location"
            className={inputClass}
            value={roleLocation}
            onChange={(e) => setRoleLocation(e.target.value)}
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-opportunity-type">
            Opportunity type
          </label>
          <select
            id="outreach-opportunity-type"
            className={inputClass}
            value={opportunityType}
            onChange={(e) => setOpportunityType(e.target.value as OpportunityType)}
          >
            {OPPORTUNITY_TYPE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-work-mode">
            Work mode
          </label>
          <select
            id="outreach-work-mode"
            className={inputClass}
            value={workMode}
            onChange={(e) => setWorkMode(e.target.value as WorkMode)}
          >
            {WORK_MODE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-outreach-type">
            Outreach type
          </label>
          <select
            id="outreach-outreach-type"
            className={inputClass}
            value={outreachType}
            onChange={(e) => setOutreachType(e.target.value as OutreachType)}
          >
            {OUTREACH_TYPE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-job-url">
            Job URL (optional)
          </label>
          <input id="outreach-job-url" className={inputClass} value={jobUrl} onChange={(e) => setJobUrl(e.target.value)} />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-resume-id">
            Resume ID (optional)
          </label>
          <input
            id="outreach-resume-id"
            className={inputClass}
            value={resumeId}
            onChange={(e) => setResumeId(e.target.value)}
            placeholder="Leave blank to auto-match or skip"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="outreach-template">
            Template (optional)
          </label>
          <select
            id="outreach-template"
            className={inputClass}
            value={templateId}
            onChange={(e) => setTemplateId(e.target.value)}
          >
            <option value="">Auto-select best match</option>
            {matchingTemplates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-wrap gap-6">
        <label className="flex items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
          <input type="checkbox" checked={attachResume} onChange={(e) => setAttachResume(e.target.checked)} />
          Attach resume
        </label>
        <label className="flex items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
          <input
            type="checkbox"
            checked={useAiPersonalization}
            onChange={(e) => setUseAiPersonalization(e.target.checked)}
          />
          Use AI personalization
        </label>
      </div>

      <div>
        <button
          type="button"
          onClick={handleSubmit}
          disabled={!canSubmit}
          className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
        >
          Generate Draft
        </button>
      </div>
    </div>
  );
}
