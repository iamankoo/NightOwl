import { getJson, sendJson } from "@/lib/apiClient";
import type {
  AvailabilityResult,
  AvailabilityRule,
  AvailabilityRuleInput,
  ComposeOutreachInput,
  EmailTemplate,
  EmailTemplateInput,
  OutreachDraft,
  OutreachEmailRecord,
  SendOutreachResult,
  TemplateVariablePreviewResult,
} from "@/lib/types";

// --- Templates ---------------------------------------------------------

export function listTemplates(): Promise<EmailTemplate[]> {
  return getJson<EmailTemplate[]>("/api/outreach/templates");
}

export function createTemplate(input: EmailTemplateInput): Promise<EmailTemplate> {
  return sendJson<EmailTemplate>("/api/outreach/templates", "POST", input);
}

export function updateTemplate(id: string, input: Partial<EmailTemplateInput>): Promise<EmailTemplate> {
  return sendJson<EmailTemplate>(`/api/outreach/templates/${id}`, "PUT", input);
}

export function deleteTemplate(id: string): Promise<void> {
  return sendJson<void>(`/api/outreach/templates/${id}`, "DELETE");
}

export function previewTemplate(
  subjectTemplate: string,
  bodyTemplate: string,
): Promise<TemplateVariablePreviewResult> {
  return sendJson<TemplateVariablePreviewResult>("/api/outreach/templates/preview", "POST", {
    subject_template: subjectTemplate,
    body_template: bodyTemplate,
  });
}

// --- Availability --------------------------------------------------------

export function getAvailability(): Promise<AvailabilityResult[]> {
  return getJson<AvailabilityResult[]>("/api/outreach/availability");
}

export function listAvailabilityRules(): Promise<AvailabilityRule[]> {
  return getJson<AvailabilityRule[]>("/api/outreach/availability-rules");
}

export function createAvailabilityRule(input: AvailabilityRuleInput): Promise<AvailabilityRule> {
  return sendJson<AvailabilityRule>("/api/outreach/availability-rules", "POST", input);
}

export function updateAvailabilityRule(
  id: string,
  input: Partial<AvailabilityRuleInput>,
): Promise<AvailabilityRule> {
  return sendJson<AvailabilityRule>(`/api/outreach/availability-rules/${id}`, "PUT", input);
}

export function deleteAvailabilityRule(id: string): Promise<void> {
  return sendJson<void>(`/api/outreach/availability-rules/${id}`, "DELETE");
}

// --- Draft / preview / send -----------------------------------------------

export function previewOutreach(input: ComposeOutreachInput): Promise<OutreachDraft> {
  return sendJson<OutreachDraft>("/api/outreach/preview", "POST", input);
}

export function createOutreachDraft(input: ComposeOutreachInput): Promise<OutreachDraft> {
  return sendJson<OutreachDraft>("/api/outreach/draft", "POST", input);
}

export function getOutreachEmail(id: string): Promise<OutreachEmailRecord> {
  return getJson<OutreachEmailRecord>(`/api/outreach/${id}`);
}

export function getOutreachHistory(): Promise<OutreachEmailRecord[]> {
  return getJson<OutreachEmailRecord[]>("/api/outreach/history");
}

export function sendOutreach(outreachEmailId: string, overrideDuplicate = false): Promise<SendOutreachResult> {
  return sendJson<SendOutreachResult>("/api/outreach/send", "POST", {
    outreach_email_id: outreachEmailId,
    override_duplicate: overrideDuplicate,
  });
}

export function cancelOutreach(id: string): Promise<OutreachEmailRecord> {
  return sendJson<OutreachEmailRecord>(`/api/outreach/${id}/cancel`, "POST");
}
