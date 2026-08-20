"use client";

import { useState } from "react";

import { OPPORTUNITY_TYPE_LABEL, OPPORTUNITY_TYPE_OPTIONS, WORK_MODE_LABEL, WORK_MODE_OPTIONS } from "@/components/outreach/optionLabels";
import { inputClass, labelClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { AvailabilityResult, AvailabilityRule, AvailabilityRuleInput, OpportunityType, WorkMode } from "@/lib/types";

interface Props {
  availability: AvailabilityResult[];
  rules: AvailabilityRule[];
  busy: boolean;
  onCreateRule: (input: AvailabilityRuleInput) => void;
  onDeleteRule: (id: string) => void;
}

const EMPTY_RULE: AvailabilityRuleInput = {
  opportunity_type: "internship",
  work_mode: null,
  available_immediately: true,
  available_from: null,
  notes: "",
};

export default function AvailabilityPanel({ availability, rules, busy, onCreateRule, onDeleteRule }: Props) {
  const [form, setForm] = useState<AvailabilityRuleInput>(EMPTY_RULE);

  const handleAdd = () => {
    onCreateRule({
      ...form,
      available_from: form.available_immediately ? null : form.available_from,
    });
    setForm(EMPTY_RULE);
  };

  return (
    <div className={sectionClass} data-testid="availability-section">
      <span className={sectionTitleClass}>Availability</span>

      <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2" data-testid="availability-summary">
        {availability.length === 0 && <p className="text-zinc-500 dark:text-zinc-400">No availability rules configured yet.</p>}
        {availability.map((a) => (
          <div key={`${a.opportunity_type}-${a.work_mode}`} className="rounded-md border border-zinc-200 p-3 dark:border-zinc-800">
            <dt className="font-medium text-zinc-900 dark:text-zinc-100">
              {OPPORTUNITY_TYPE_LABEL[a.opportunity_type]} ({WORK_MODE_LABEL[a.work_mode]})
            </dt>
            <dd className="text-zinc-600 dark:text-zinc-400">{a.message || (a.human_review_required ? "Needs review" : a.reason)}</dd>
          </div>
        ))}
      </dl>

      <div className="flex flex-col gap-2">
        <p className={labelClass}>Rules</p>
        <ul className="flex flex-col gap-1 text-sm" data-testid="availability-rules-list">
          {rules.map((rule) => (
            <li key={rule.id} className="flex items-center justify-between gap-2 rounded border border-zinc-200 px-3 py-2 dark:border-zinc-800">
              <span>
                {OPPORTUNITY_TYPE_LABEL[rule.opportunity_type]} / {rule.work_mode ? WORK_MODE_LABEL[rule.work_mode] : "Any"} -{" "}
                {rule.available_immediately ? "Immediate" : rule.available_from ?? "Not set"}
              </span>
              <button type="button" className="text-xs text-red-600 underline hover:text-red-800 dark:text-red-400" onClick={() => onDeleteRule(rule.id)}>
                Delete
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="rule-opportunity-type">
            Opportunity type
          </label>
          <select
            id="rule-opportunity-type"
            className={inputClass}
            value={form.opportunity_type}
            onChange={(e) => setForm({ ...form, opportunity_type: e.target.value as OpportunityType })}
          >
            {OPPORTUNITY_TYPE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label className={labelClass} htmlFor="rule-work-mode">
            Work mode
          </label>
          <select
            id="rule-work-mode"
            className={inputClass}
            value={form.work_mode ?? ""}
            onChange={(e) => setForm({ ...form, work_mode: (e.target.value || null) as WorkMode | null })}
          >
            <option value="">(any)</option>
            {WORK_MODE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <label className="flex items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
          <input
            type="checkbox"
            checked={form.available_immediately ?? false}
            onChange={(e) => setForm({ ...form, available_immediately: e.target.checked })}
          />
          Available immediately
        </label>
        {!form.available_immediately && (
          <div className="flex flex-col gap-1">
            <label className={labelClass} htmlFor="rule-available-from">
              Available from
            </label>
            <input
              id="rule-available-from"
              type="date"
              className={inputClass}
              value={form.available_from ?? ""}
              onChange={(e) => setForm({ ...form, available_from: e.target.value || null })}
            />
          </div>
        )}
        <div className="flex flex-col gap-1 sm:col-span-2">
          <label className={labelClass} htmlFor="rule-notes">
            Notes (optional)
          </label>
          <input
            id="rule-notes"
            className={inputClass}
            value={form.notes ?? ""}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
        </div>
      </div>

      <div>
        <button
          type="button"
          onClick={handleAdd}
          disabled={busy}
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
        >
          Add Rule
        </button>
      </div>
    </div>
  );
}
