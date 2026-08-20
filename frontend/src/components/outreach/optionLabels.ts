import type { OpportunityType, OutreachType, WorkMode } from "@/lib/types";

export const OPPORTUNITY_TYPE_OPTIONS: { value: OpportunityType; label: string }[] = [
  { value: "internship", label: "Internship" },
  { value: "full_time", label: "Full-time" },
  { value: "part_time", label: "Part-time" },
  { value: "contract", label: "Contract" },
  { value: "research", label: "Research" },
  { value: "other", label: "Other" },
];

export const WORK_MODE_OPTIONS: { value: WorkMode; label: string }[] = [
  { value: "unspecified", label: "Not specified" },
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "on_site", label: "On-site" },
];

export const OUTREACH_TYPE_OPTIONS: { value: OutreachType; label: string }[] = [
  { value: "recruiter_outreach", label: "Recruiter Outreach" },
  { value: "hiring_manager_outreach", label: "Hiring Manager Outreach" },
  { value: "referral_request", label: "Referral Request" },
  { value: "job_application", label: "Job Application" },
  { value: "follow_up", label: "Follow-Up" },
  { value: "general_introduction", label: "General Introduction" },
];

export const OPPORTUNITY_TYPE_LABEL: Record<OpportunityType, string> = Object.fromEntries(
  OPPORTUNITY_TYPE_OPTIONS.map((o) => [o.value, o.label]),
) as Record<OpportunityType, string>;

export const WORK_MODE_LABEL: Record<WorkMode, string> = Object.fromEntries(
  WORK_MODE_OPTIONS.map((o) => [o.value, o.label]),
) as Record<WorkMode, string>;

export const OUTREACH_TYPE_LABEL: Record<OutreachType, string> = Object.fromEntries(
  OUTREACH_TYPE_OPTIONS.map((o) => [o.value, o.label]),
) as Record<OutreachType, string>;

// Every {{namespace.field}} variable app/outreach/template_variables.py
// supports - shown as reference in the template editor. Kept in sync
// manually with that module's build_variables().
export const TEMPLATE_VARIABLES: string[] = [
  "candidate.name",
  "candidate.email",
  "candidate.phone",
  "candidate.github",
  "candidate.linkedin",
  "candidate.skills",
  "candidate.projects",
  "candidate.experience",
  "candidate.education",
  "candidate.availability",
  "company.name",
  "role.title",
  "role.location",
  "role.work_mode",
  "role.opportunity_type",
  "resume.name",
  "recruiter.first_name",
  "recruiter.full_name",
  "ai.personalized_intro",
];
