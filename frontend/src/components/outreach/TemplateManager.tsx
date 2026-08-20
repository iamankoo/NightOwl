"use client";

import { useEffect, useState } from "react";

import {
  OPPORTUNITY_TYPE_LABEL,
  OPPORTUNITY_TYPE_OPTIONS,
  OUTREACH_TYPE_LABEL,
  OUTREACH_TYPE_OPTIONS,
  TEMPLATE_VARIABLES,
  WORK_MODE_LABEL,
  WORK_MODE_OPTIONS,
} from "@/components/outreach/optionLabels";
import { inputClass, labelClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import { previewTemplate } from "@/lib/outreachApi";
import type { EmailTemplate, EmailTemplateInput, OpportunityType, OutreachType, WorkMode } from "@/lib/types";

interface Props {
  templates: EmailTemplate[];
  busy: boolean;
  onCreate: (input: EmailTemplateInput) => void;
  onUpdate: (id: string, input: EmailTemplateInput) => void;
  onDelete: (id: string) => void;
}

const EMPTY_FORM: EmailTemplateInput = {
  name: "",
  description: "",
  opportunity_type: null,
  outreach_type: "recruiter_outreach",
  work_mode: null,
  subject_template: "",
  body_template: "",
  is_active: true,
  is_default: false,
};

export default function TemplateManager({ templates, busy, onCreate, onUpdate, onDelete }: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<EmailTemplateInput>(EMPTY_FORM);
  const [preview, setPreview] = useState<{ subject: string; body: string; unresolved: string[] } | null>(null);

  useEffect(() => {
    if (!showForm) return;
    const timeout = setTimeout(() => {
      previewTemplate(form.subject_template, form.body_template)
        .then((result) =>
          setPreview({ subject: result.subject, body: result.body, unresolved: result.unresolved_variables }),
        )
        .catch(() => setPreview(null));
    }, 300);
    return () => clearTimeout(timeout);
  }, [form.subject_template, form.body_template, showForm]);

  const startCreate = () => {
    setForm(EMPTY_FORM);
    setEditingId(null);
    setShowForm(true);
  };

  const startEdit = (template: EmailTemplate) => {
    setForm({
      name: template.name,
      description: template.description ?? "",
      opportunity_type: template.opportunity_type,
      outreach_type: template.outreach_type,
      work_mode: template.work_mode,
      subject_template: template.subject_template,
      body_template: template.body_template,
      is_active: template.is_active,
      is_default: template.is_default,
    });
    setEditingId(template.id);
    setShowForm(true);
  };

  const startDuplicate = (template: EmailTemplate) => {
    setForm({
      name: `${template.name} (Copy)`,
      description: template.description ?? "",
      opportunity_type: template.opportunity_type,
      outreach_type: template.outreach_type,
      work_mode: template.work_mode,
      subject_template: template.subject_template,
      body_template: template.body_template,
      is_active: true,
      is_default: false,
    });
    setEditingId(null);
    setShowForm(true);
  };

  const handleSave = () => {
    if (editingId) onUpdate(editingId, form);
    else onCreate(form);
    setShowForm(false);
  };

  return (
    <div className={sectionClass} data-testid="templates-section">
      <div className="flex items-center justify-between">
        <span className={sectionTitleClass}>Templates</span>
        <button
          type="button"
          onClick={startCreate}
          className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm font-medium text-zinc-900 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
        >
          Create
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800" data-testid="templates-table">
          <thead>
            <tr className="text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
              <th className="px-3 py-2">Name</th>
              <th className="px-3 py-2">Type</th>
              <th className="px-3 py-2">Opportunity</th>
              <th className="px-3 py-2">Work Mode</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {templates.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-zinc-500 dark:text-zinc-400" data-testid="templates-empty">
                  No templates yet.
                </td>
              </tr>
            )}
            {templates.map((t) => (
              <tr key={t.id}>
                <td className="px-3 py-2 text-zinc-900 dark:text-zinc-100">{t.name}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{OUTREACH_TYPE_LABEL[t.outreach_type]}</td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                  {t.opportunity_type ? OPPORTUNITY_TYPE_LABEL[t.opportunity_type] : "Any"}
                </td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">
                  {t.work_mode ? WORK_MODE_LABEL[t.work_mode] : "Any"}
                </td>
                <td className="px-3 py-2 text-zinc-600 dark:text-zinc-400">{t.is_active ? "Active" : "Inactive"}</td>
                <td className="px-3 py-2">
                  <div className="flex gap-2 text-xs">
                    <button type="button" className="underline" onClick={() => startEdit(t)}>
                      Edit
                    </button>
                    <button type="button" className="underline" onClick={() => startDuplicate(t)}>
                      Duplicate
                    </button>
                    <button
                      type="button"
                      className="text-red-600 underline hover:text-red-800 dark:text-red-400"
                      onClick={() => onDelete(t.id)}
                    >
                      Delete
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showForm && (
        <div className="flex flex-col gap-4 rounded-md border border-zinc-200 p-4 dark:border-zinc-800" data-testid="template-form">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1">
              <label className={labelClass} htmlFor="template-name">
                Template Name
              </label>
              <input
                id="template-name"
                className={inputClass}
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div className="flex flex-col gap-1">
              <label className={labelClass} htmlFor="template-outreach-type">
                Outreach Type
              </label>
              <select
                id="template-outreach-type"
                className={inputClass}
                value={form.outreach_type}
                onChange={(e) => setForm({ ...form, outreach_type: e.target.value as OutreachType })}
              >
                {OUTREACH_TYPE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className={labelClass} htmlFor="template-opportunity-type">
                Opportunity Type
              </label>
              <select
                id="template-opportunity-type"
                className={inputClass}
                value={form.opportunity_type ?? ""}
                onChange={(e) =>
                  setForm({ ...form, opportunity_type: (e.target.value || null) as OpportunityType | null })
                }
              >
                <option value="">Any</option>
                {OPPORTUNITY_TYPE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1">
              <label className={labelClass} htmlFor="template-work-mode">
                Work Mode
              </label>
              <select
                id="template-work-mode"
                className={inputClass}
                value={form.work_mode ?? ""}
                onChange={(e) => setForm({ ...form, work_mode: (e.target.value || null) as WorkMode | null })}
              >
                <option value="">Any</option>
                {WORK_MODE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <label className={labelClass} htmlFor="template-subject">
              Subject
            </label>
            <input
              id="template-subject"
              className={inputClass}
              value={form.subject_template}
              onChange={(e) => setForm({ ...form, subject_template: e.target.value })}
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className={labelClass} htmlFor="template-body">
              Body
            </label>
            <textarea
              id="template-body"
              className={`${inputClass} min-h-40`}
              value={form.body_template}
              onChange={(e) => setForm({ ...form, body_template: e.target.value })}
            />
          </div>

          <label className="flex items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
            <input
              type="checkbox"
              checked={form.is_active ?? true}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            />
            Active
          </label>

          <div>
            <p className={labelClass}>Available variables</p>
            <p className="mt-1 flex flex-wrap gap-2 text-xs text-zinc-600 dark:text-zinc-400">
              {TEMPLATE_VARIABLES.map((v) => (
                <code key={v} className="rounded bg-zinc-100 px-1.5 py-0.5 dark:bg-zinc-800">{`{{${v}}}`}</code>
              ))}
            </p>
          </div>

          {preview && (
            <div className="rounded-md border border-zinc-200 bg-zinc-50 p-3 text-sm dark:border-zinc-800 dark:bg-zinc-950" data-testid="template-preview">
              <p className="font-semibold text-zinc-900 dark:text-zinc-100">{preview.subject}</p>
              <pre className="mt-1 whitespace-pre-wrap font-sans text-zinc-700 dark:text-zinc-300">{preview.body}</pre>
              {preview.unresolved.length > 0 && (
                <p className="mt-2 text-amber-700 dark:text-amber-300">
                  Unresolved variables: {preview.unresolved.join(", ")}
                </p>
              )}
            </div>
          )}

          <div className="flex gap-3">
            <button
              type="button"
              onClick={handleSave}
              disabled={busy || !form.name.trim() || !form.subject_template.trim() || !form.body_template.trim()}
              className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
            >
              Save Template
            </button>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-100 dark:hover:bg-zinc-800"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
