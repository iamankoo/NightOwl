export type RemotePreference = "remote" | "onsite" | "hybrid" | "flexible";
export type RelocationPreference = "yes" | "no" | "maybe";
export type NoticePeriodUnit = "days" | "weeks" | "months";

export interface CandidateProfile {
  id: string;
  created_at: string;
  updated_at: string;

  first_name: string | null;
  middle_name: string | null;
  last_name: string | null;
  preferred_name: string | null;
  email: string | null;
  phone: string | null;
  date_of_birth: string | null;
  // Voluntary/optional - never inferred anywhere in NightOwl.
  gender: string | null;
  nationality: string | null;

  location: string | null;
  address: string | null;
  permanent_address: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  postal_code: string | null;

  github: string | null;
  linkedin: string | null;
  portfolio: string | null;
  leetcode: string | null;
  hackerrank: string | null;
  kaggle: string | null;

  preferred_roles: string[];
  preferred_locations: string[];
  remote_preference: RemotePreference | null;
  relocation_preference: RelocationPreference | null;
  work_authorization: string | null;

  availability: string | null;
  earliest_joining_date: string | null;
  notice_period: string | null;
  preferred_duration: string | null;
  // Structured settings the browser automation engine (Phase 5.5) uses
  // to calculate a "when can you start?" application-form answer
  // deterministically - see backend/app/browser/date_calculator.py.
  notice_period_days: number | null;
  notice_period_unit: NoticePeriodUnit | null;
  immediate_joiner: boolean | null;
  preferred_start_time: string | null;

  // Free text - never invented or inferred.
  expected_salary: string | null;
  expected_stipend: string | null;
  current_compensation: string | null;
  currency: string | null;
  salary_flexible: boolean | null;

  short_term_goal: string | null;
  long_term_goal: string | null;
  preferred_career_paths: string[];
  areas_of_interest: string[];
}

export type CandidateProfileUpdate = Omit<
  CandidateProfile,
  "id" | "created_at" | "updated_at"
>;

export type ExtractionStatus = "pending" | "success" | "failed";

// --- Candidate Knowledge Base entities (Phase 4) ---
// Each of these is independently CRUD-able - education/experience/
// projects/skills used to be nested fields on CandidateProfile (Phase 2)
// but moved to their own tables so a candidate can have any number of
// each. See backend/app/models/{education,experience,project,skill}.py.

interface WithId {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface EducationEntry extends WithId {
  institution: string;
  degree: string | null;
  specialization: string | null;
  start_year: number | null;
  graduation_year: number | null;
  // cgpa/gpa/percentage are independent - never cross-converted.
  cgpa: number | null;
  gpa: number | null;
  percentage: number | null;
  achievements: string | null;
  coursework: string | null;
  description: string | null;
}
export type EducationInput = Omit<EducationEntry, keyof WithId>;

export interface SchoolEducationEntry extends WithId {
  school: string;
  board: string | null;
  class_level: string | null;
  passing_year: number | null;
  percentage: number | null;
  cgpa: number | null;
}
export type SchoolEducationInput = Omit<SchoolEducationEntry, keyof WithId>;

export type ExperienceType =
  | "internship"
  | "full_time"
  | "part_time"
  | "contract"
  | "freelance"
  | "other";

export interface ExperienceEntry extends WithId {
  experience_type: ExperienceType;
  company: string;
  title: string | null;
  location: string | null;
  start_date: string | null;
  end_date: string | null;
  description: string | null;
}
export type ExperienceInput = Omit<ExperienceEntry, keyof WithId>;

export interface ProjectEntry extends WithId {
  name: string;
  description: string | null;
  problem_solved: string | null;
  link: string | null;
  github_url: string | null;
  live_url: string | null;
  technologies: string[];
  architecture: string | null;
  responsibilities: string | null;
  challenges: string | null;
}
export type ProjectInput = Omit<ProjectEntry, keyof WithId>;

export interface SkillEntry extends WithId {
  name: string;
  category: string | null;
}
export type SkillInput = Omit<SkillEntry, keyof WithId>;

export interface CertificationEntry extends WithId {
  name: string;
  issuing_organization: string | null;
  issue_date: string | null;
  expiration_date: string | null;
  credential_id: string | null;
  credential_url: string | null;
}
export type CertificationInput = Omit<CertificationEntry, keyof WithId>;

export interface AchievementEntry extends WithId {
  title: string;
  organization: string | null;
  description: string | null;
  // Free text - only ever what the candidate actually entered.
  metrics: string | null;
  achieved_date: string | null;
}
export type AchievementInput = Omit<AchievementEntry, keyof WithId>;

export interface OpenSourceEntry extends WithId {
  project_name: string;
  organization: string | null;
  contribution: string | null;
  pull_requests: number | null;
  issues: number | null;
  technologies: string[];
  description: string | null;
  url: string | null;
}
export type OpenSourceInput = Omit<OpenSourceEntry, keyof WithId>;

export interface ResearchPublicationEntry extends WithId {
  title: string;
  publication_type: string | null;
  organization: string | null;
  role: string | null;
  description: string | null;
  url: string | null;
  publication_date: string | null;
}
export type ResearchPublicationInput = Omit<ResearchPublicationEntry, keyof WithId>;

export interface ExtracurricularEntry extends WithId {
  organization: string;
  role: string | null;
  activity: string | null;
  start_date: string | null;
  end_date: string | null;
  responsibilities: string | null;
  achievements: string | null;
}
export type ExtracurricularInput = Omit<ExtracurricularEntry, keyof WithId>;

export interface LanguageEntry extends WithId {
  language: string;
  proficiency: string | null;
  reading: string | null;
  writing: string | null;
  speaking: string | null;
}
export type LanguageInput = Omit<LanguageEntry, keyof WithId>;

export interface AnswerBankEntry extends WithId {
  question: string;
  normalized_question: string;
  answer: string;
  category: string | null;
  tags: string[];
}
export type AnswerBankInput = Omit<
  AnswerBankEntry,
  keyof WithId | "normalized_question"
>;

// --- Resume library (Phase 2) ---

export interface ResumeSummary {
  id: string;
  original_filename: string;
  display_name: string;
  file_type: string;
  file_size: number;
  extraction_status: ExtractionStatus;
  extraction_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResumeDetail extends ResumeSummary {
  extracted_text: string | null;
}

// --- AI layer (Phase 3) ---

export interface JobAnalysis {
  job_title: string | null;
  company: string | null;
  location: string | null;
  employment_type: string | null;
  experience_level: string | null;
  required_skills: string[];
  preferred_skills: string[];
  responsibilities: string[];
  qualifications: string[];
  education_requirements: string[];
  keywords: string[];
  raw_description: string;
}

export interface ScoreBreakdown {
  required_skills_score: number;
  preferred_skills_score: number;
  experience_score: number;
  education_score: number;
  role_relevance_score: number;
  weights: Record<string, number>;
}

export interface ResumeMatchResult {
  resume_id: string;
  resume_name: string;
  overall_score: number;
  matched_required_skills: string[];
  missing_required_skills: string[];
  matched_preferred_skills: string[];
  missing_preferred_skills: string[];
  experience_match: string;
  education_match: string;
  reasoning: string;
  score_breakdown: ScoreBreakdown;
}

export interface MatchResumesResult {
  results: ResumeMatchResult[];
  recommended_resume_id: string | null;
  message: string | null;
}

export interface AIStatus {
  ollama_available: boolean;
  configured_model: string;
  model_available: boolean;
  available_models: string[];
}

// --- Application Question Agent + Cover Letter Agent (Phase 4) ---

// Taxonomy informed by NightOwl/masterquestion.txt's 55 real-world
// application-question categories - "other" is always the fallback for
// anything unrecognized, never a rejection.
export type QuestionCategory =
  | "personal_information"
  | "address_location"
  | "links"
  | "resume_documents"
  | "education"
  | "school_education"
  | "academic_eligibility"
  | "experience"
  | "internship"
  | "technical_skills"
  | "ai_ml"
  | "projects"
  | "coding_dsa"
  | "job_preferences"
  | "availability"
  | "relocation"
  | "work_authorization"
  | "salary"
  | "notice_period"
  | "company_specific"
  | "role_specific"
  | "company_values"
  | "behavioral"
  | "leadership"
  | "teamwork"
  | "strengths"
  | "weaknesses"
  | "career_goals"
  | "higher_education"
  | "certifications"
  | "achievements"
  | "extracurricular"
  | "open_source"
  | "research"
  | "publications"
  | "motivation"
  | "sensitive"
  | "background_verification"
  | "legal_compliance"
  | "conflict_of_interest"
  | "previous_application"
  | "referral"
  | "product_business"
  | "startup"
  | "remote_work"
  | "office_hybrid"
  | "shift_timing"
  | "languages"
  | "situational"
  | "application_essay"
  | "employment_offer"
  | "references"
  | "final_declaration"
  | "knockout"
  | "resume_specific"
  | "other"
  | "human_review";

export type AnswerSource =
  | "profile"
  | "education"
  | "experience"
  | "internship"
  | "project"
  | "skills"
  | "resume"
  | "answer_bank"
  | "job_context"
  | "llm"
  | "human_required";

export type AnswerLength = "short" | "medium" | "long";

export interface QuestionAnswer {
  question: string;
  normalized_question: string;
  category: QuestionCategory;
  answer: string | null;
  source: AnswerSource;
  confidence: number;
  requires_human_review: boolean;
  reason: string | null;
}

export type CoverLetterStyle = "professional" | "concise" | "enthusiastic" | "technical";
export type CoverLetterLength = "short" | "standard" | "long";

export interface CoverLetter {
  cover_letter: string;
  cover_letter_markdown: string;
  word_count: number;
  key_points_used: string[];
  factual_sources: string[];
  requires_human_review: boolean;
  reason: string | null;
}

// --- Browser automation (Phase 5) -----------------------------------------
// Dev-only types for /browser. NightOwl never auto-submits a real
// application - any button classified "final_submission" is detected and
// blocked, never clicked. See backend/app/browser/form_filler.py.

export type BrowserSessionStatus =
  | "created"
  | "navigating"
  | "ready"
  | "inspecting"
  | "filling"
  | "waiting_for_human"
  | "waiting_for_captcha"
  | "waiting_for_auth"
  | "waiting_for_email_verification"
  | "ready_to_submit"
  | "submitting"
  | "submitted"
  | "submission_unconfirmed"
  | "completed"
  | "failed"
  | "closed";

export type BrowserElementType =
  | "text_input"
  | "email_input"
  | "phone_input"
  | "password_input"
  | "number_input"
  | "date_input"
  | "datetime_local_input"
  | "month_input"
  | "time_input"
  | "textarea"
  | "select"
  | "custom_dropdown"
  | "autocomplete"
  | "radio"
  | "checkbox"
  | "file_input"
  | "button"
  | "link"
  | "other";

export type ButtonRole = "navigation_next" | "navigation_back" | "final_submission" | "other";

export type CheckboxIntent = "factual" | "consent_legal" | "marketing" | "unknown";

export interface BrowserSessionInfo {
  session_id: string;
  status: BrowserSessionStatus;
  current_url: string | null;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface BrowserField {
  field_id: string;
  element_type: BrowserElementType;
  input_type: string | null;
  name: string | null;
  id: string | null;
  label: string | null;
  placeholder: string | null;
  aria_label: string | null;
  required: boolean;
  visible: boolean;
  enabled: boolean;
  options: string[];
  checked: boolean | null;
  button_role: ButtonRole | null;
  confidence: number;
  mapped_candidate_field: string | null;
  question: string | null;
  category: string | null;
  source: string | null;
  requires_human_review: boolean;
  review_reason: string | null;
  filled: boolean;
  resolved_value: string | null;
  resolved_bool: boolean | null;
  checkbox_intent: CheckboxIntent | null;
}

export interface HumanInterventionEvent {
  status: string;
  reason: string;
  field: string | null;
  question: string | null;
}

export interface BrowserPageInfo {
  session: BrowserSessionInfo;
  visible_text_excerpt: string;
  likely_form_present: boolean;
  likely_authentication_page: boolean;
  likely_captcha_present: boolean;
}

export interface BrowserAnalyzeFormResult {
  session: BrowserSessionInfo;
  fields: BrowserField[];
  navigation_buttons: BrowserField[];
  final_submission_buttons: BrowserField[];
  form_confidence: number;
  intervention_events: HumanInterventionEvent[];
}

export interface BrowserFillResult {
  session: BrowserSessionInfo;
  filled: BrowserField[];
  skipped: BrowserField[];
  intervention_events: HumanInterventionEvent[];
  final_submission_blocked: boolean;
}

export interface BrowserSubmitResult {
  session: BrowserSessionInfo;
  passed: boolean;
  checks: Record<string, boolean>;
  failure_reasons: string[];
  submitted: boolean;
  confirmed: boolean;
  confirmation_signal: string | null;
  submission_reason: string | null;
}

export interface BrowserStatus {
  safe_mode: boolean;
  auto_submit: boolean;
  ai_provider: string;
}

// --- Job queue (Phase 6A) ---------------------------------------------
// Dev/production dashboard at /jobs. Processes exactly one job at a time
// - see backend/app/jobs/processor.py.

export type QueueInputType = "url" | "company";

export type QueueStatus =
  | "pending"
  | "processing"
  | "waiting_for_human"
  | "waiting_for_captcha"
  | "waiting_for_auth"
  | "waiting_for_email_verification"
  | "ready_to_apply"
  | "applying"
  | "ready_to_submit"
  | "submitting"
  | "submitted"
  | "submission_unconfirmed"
  | "completed"
  | "failed"
  | "skipped"
  | "cancelled"
  | "company_discovery_required";

export type EmailVerificationStatus =
  | "email_verification_found"
  | "email_otp_required"
  | "email_link_required"
  | "email_verification_completed"
  | "email_verification_failed";

export interface QueueItem {
  id: string;
  input_type: QueueInputType;
  input_value: string;
  normalized_url: string | null;
  status: QueueStatus;
  company_name: string | null;
  role_title: string | null;
  job_url: string | null;
  career_url: string | null;
  application_url: string | null;
  source: string | null;
  selected_resume_id: string | null;
  match_score: number | null;
  match_reasoning: string | null;
  error_message: string | null;
  human_review_reason: string | null;
  email_verification_status: EmailVerificationStatus | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface QueueItemDetail extends QueueItem {
  job_description: string | null;
  browser_session_id: string | null;
  email_verification_message_id: string | null;
}

export interface QueueItemInput {
  type: QueueInputType;
  value: string;
}

export interface QueueSubmissionResultItem {
  input: QueueItemInput;
  created: boolean;
  item: QueueItem | null;
  duplicate_of: string | null;
  reason: string | null;
}

export interface QueueSubmissionResult {
  results: QueueSubmissionResultItem[];
}

export type ApplicationStatus =
  | "ready_to_submit"
  | "submitting"
  | "submitted"
  | "submission_unconfirmed"
  | "failed"
  | "completed";

export interface JobApplicationRecord {
  id: string;
  queue_item_id: string | null;
  company_name: string | null;
  role_title: string | null;
  job_url: string | null;
  application_url: string | null;
  resume_id: string | null;
  resume_name: string | null;
  status: ApplicationStatus;
  submitted_at: string | null;
  submission_confirmed: boolean;
  confirmation_text: string | null;
  confirmation_url: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

// --- Phase 7C: Job Matching & Opportunity Intelligence -----------------

export type MatchStatus = "match" | "partial" | "mismatch" | "unknown" | "not_applicable";
export type KnockoutStatus = "pass" | "fail" | "unknown";
export type Recommendation =
  | "strong_match"
  | "good_match"
  | "weak_match"
  | "not_recommended"
  | "human_review";

export interface KnockoutCheck {
  requirement: string;
  status: KnockoutStatus;
  reason: string;
}

export interface RoleMatch {
  status: MatchStatus;
  matched_roles: string[];
  best_priority_rank: number | null;
  reason: string;
}

export interface SkillMatch {
  status: MatchStatus;
  required_coverage: number;
  preferred_coverage: number;
  matched_required: string[];
  missing_required: string[];
  matched_preferred: string[];
  missing_preferred: string[];
  unknown_skills: string[];
  reason: string;
}

export interface SimpleMatch {
  status: MatchStatus;
  reason: string;
}

export interface EducationMatch extends SimpleMatch {
  cgpa_requirement_met: boolean | null;
}

export interface WorkModeMatch extends SimpleMatch {
  detected_work_mode: string | null;
}

export interface AvailabilityMatch extends SimpleMatch {
  requested_start_date: string | null;
  candidate_available_from: string | null;
  human_review_required: boolean;
}

export interface SalaryMatch extends SimpleMatch {
  job_salary_lpa_min: number | null;
  job_salary_lpa_max: number | null;
  candidate_expected_lpa: number | null;
}

export interface ResumeMatchSummary {
  recommended_resume_id: string | null;
  recommended_resume_name: string | null;
  overall_score: number | null;
  ambiguous: boolean;
  reason: string;
}

export interface JobMatchResult {
  job_id: string | null;
  overall_score: number;
  recommendation: Recommendation;
  confidence: number;
  role_match: RoleMatch;
  skill_match: SkillMatch;
  experience_match: SimpleMatch;
  education_match: EducationMatch;
  employment_type_match: SimpleMatch;
  work_mode_match: WorkModeMatch;
  location_match: SimpleMatch;
  availability_match: AvailabilityMatch;
  salary_match: SalaryMatch;
  eligibility_status: KnockoutStatus;
  knockout_status: KnockoutStatus;
  knockouts: KnockoutCheck[];
  resume_match: ResumeMatchSummary;
  matched_requirements: string[];
  missing_requirements: string[];
  unknown_requirements: string[];
  warnings: string[];
  reasons: string[];
  human_review_required: boolean;
}

// --- Company & career discovery (Phase 6B) ------------------------------
// A bare company name -> verified official domain -> careers page ->
// discovered jobs. Read-only: discovery never queues or applies to
// anything by itself - see /discover-company/add-to-queue below and
// backend/app/discovery/company_discovery_service.py.

export type CareerSourceType =
  | "official_site"
  | "greenhouse"
  | "lever"
  | "workday"
  | "ashby"
  | "smartrecruiters"
  | "other_verified";

export interface DiscoveredJob {
  title: string;
  location: string | null;
  employment_type: string | null;
  job_url: string;
  application_url: string | null;
  source: string;
  date_posted: string | null;
}

export interface DomainCandidate {
  title: string;
  url: string;
  domain: string;
  confidence: number;
}

export interface CompanyDiscoveryResult {
  company_name: string;
  official_domain: string | null;
  careers_url: string | null;
  career_source_type: CareerSourceType | null;
  confidence: number;
  discovered_jobs: DiscoveredJob[];
  requires_human_review: boolean;
  review_reason: string | null;
  candidates: DomainCandidate[];
  from_cache: boolean;
}

export interface DiscoverCompanyBatchResult {
  results: CompanyDiscoveryResult[];
}

// --- Gmail integration (Phase 6C) ---------------------------------------
// READ-ONLY application-verification email reading - never a general
// mailbox reader, never sends email. See backend/app/gmail/.

export type GmailConnectionStatus = "disconnected" | "authorizing" | "connected" | "auth_required" | "error";

export interface GmailStatus {
  status: GmailConnectionStatus;
  email_address: string | null;
  scopes: string[];
  last_verified_at: string | null;
  error_message: string | null;
  // Phase 6D - whether this connection also holds the separate gmail.send
  // scope (see /api/gmail/authorize-send). False for a read-only-only
  // (Phase 6C) connection.
  send_authorized: boolean;
}

export interface GmailConnectResult {
  authorization_url: string;
  status: GmailConnectionStatus;
}

// --- Cold email / recruiter outreach (Phase 6D) -------------------------
// /outreach. Generalized outreach (internships, full-time, part-time,
// contract, research; remote/hybrid/on-site) - never internship-only. See
// backend/app/outreach/ for the availability engine, template rendering,
// and send pipeline this page is a thin client for; the frontend never
// invents a candidate fact, recruiter name, or availability sentence -
// it only displays what the backend draft/preview returns.

export type OpportunityType = "internship" | "full_time" | "part_time" | "contract" | "research" | "other";

export type WorkMode = "remote" | "hybrid" | "on_site" | "unspecified";

export type OutreachType =
  | "recruiter_outreach"
  | "hiring_manager_outreach"
  | "referral_request"
  | "job_application"
  | "follow_up"
  | "general_introduction";

export type OutreachEmailStatus = "draft" | "ready" | "awaiting_approval" | "sending" | "sent" | "failed" | "cancelled";

export interface EmailTemplate {
  id: string;
  name: string;
  description: string | null;
  opportunity_type: OpportunityType | null;
  outreach_type: OutreachType;
  work_mode: WorkMode | null;
  subject_template: string;
  body_template: string;
  is_active: boolean;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export type EmailTemplateInput = {
  name: string;
  description?: string | null;
  opportunity_type?: OpportunityType | null;
  outreach_type: OutreachType;
  work_mode?: WorkMode | null;
  subject_template: string;
  body_template: string;
  is_active?: boolean;
  is_default?: boolean;
};

export interface TemplateVariablePreviewResult {
  subject: string;
  body: string;
  unresolved_variables: string[];
  referenced_variables: string[];
}

export interface AvailabilityResult {
  opportunity_type: OpportunityType;
  work_mode: WorkMode;
  available: boolean;
  availability_date: string | null;
  reason: string;
  human_review_required: boolean;
  message: string;
}

export interface AvailabilityRule {
  id: string;
  opportunity_type: OpportunityType;
  work_mode: WorkMode | null;
  available_immediately: boolean;
  available_from: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type AvailabilityRuleInput = {
  opportunity_type: OpportunityType;
  work_mode?: WorkMode | null;
  available_immediately?: boolean;
  available_from?: string | null;
  notes?: string | null;
};

export interface ComposeOutreachInput {
  recipient_email: string;
  recipient_first_name?: string | null;
  recipient_full_name?: string | null;
  company_name: string;
  role_title?: string | null;
  role_location?: string | null;
  job_url?: string | null;
  queue_item_id?: string | null;
  opportunity_type: OpportunityType;
  outreach_type: OutreachType;
  work_mode?: WorkMode;
  template_id?: string | null;
  resume_id?: string | null;
  attach_resume?: boolean;
  use_ai_personalization?: boolean;
}

export interface OutreachTemplateCandidate {
  id: string;
  name: string;
}

export interface OutreachDraft {
  id: string | null;
  recipient_email: string;
  recipient_name: string | null;
  company_name: string;
  role_title: string | null;
  role_location: string | null;
  job_url: string | null;
  queue_item_id: string | null;
  opportunity_type: OpportunityType;
  work_mode: WorkMode;
  outreach_type: OutreachType;
  template_id: string | null;
  template_name: string | null;
  resume_id: string | null;
  resume_name: string | null;
  attach_resume: boolean;
  subject: string;
  body: string;
  availability_message: string;
  ai_personalization_used: boolean;
  status: OutreachEmailStatus | null;
  is_valid: boolean;
  validation_errors: string[];
  requires_human_review: boolean;
  review_reason: string | null;
  duplicate_warning: string | null;
  template_ambiguous: boolean;
  template_candidates: OutreachTemplateCandidate[];
}

export interface OutreachEmailRecord {
  id: string;
  recipient_email: string;
  recipient_name: string | null;
  company_name: string;
  role_title: string | null;
  job_url: string | null;
  queue_item_id: string | null;
  opportunity_type: OpportunityType;
  work_mode: WorkMode;
  outreach_type: OutreachType;
  template_id: string | null;
  resume_id: string | null;
  attach_resume: boolean;
  subject: string;
  body: string;
  availability_message: string | null;
  ai_personalization_used: boolean;
  status: OutreachEmailStatus;
  requires_human_review: boolean;
  review_reason: string | null;
  gmail_message_id: string | null;
  gmail_thread_id: string | null;
  sent_at: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface SendOutreachResult {
  outreach_email: OutreachEmailRecord;
  duplicate_warning: string | null;
}

// --- WhatsApp notifications (Phase 6E) -----------------------------------
// /whatsapp. A DEDICATED WhatsApp account (never the candidate's personal
// one) sends a notification only when a queued application reaches a
// confirmed SUBMITTED state - see backend/app/whatsapp/. Notification-only:
// never reads personal chats, never accepts a recipient from the UI (the
// recipient is fixed server-side configuration).

export type WhatsAppConnectionStatus =
  | "disabled"
  | "disconnected"
  | "auth_required"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "error";

export interface WhatsAppStatus {
  status: WhatsAppConnectionStatus;
  // Base64 data-URL QR image, set only while status is "auth_required".
  qr: string | null;
  // Masked, e.g. "+91******5000" - never the full number.
  sending_account: string | null;
  notification_recipient: string | null;
  error_message: string | null;
  last_connected_at: string | null;
}

export interface TestNotificationResult {
  sent: boolean;
  error_message?: string | null;
}

export type NotificationChannel = "whatsapp";
export type NotificationDeliveryStatus = "pending" | "sent" | "failed";
// Phase 7E: CAPTCHA_REQUIRED added alongside the original submitted-
// application notification.
export type NotificationType = "application_submitted" | "captcha_required";

export interface ApplicationNotification {
  id: string;
  queue_item_id: string;
  job_application_id: string | null;
  notification_type: NotificationType;
  company_name: string | null;
  role_title: string | null;
  application_status: string | null;
  channel: NotificationChannel;
  recipient: string;
  status: NotificationDeliveryStatus;
  message_id: string | null;
  error_message: string | null;
  attempts: number;
  sent_at: string | null;
  created_at: string;
  updated_at: string;
}
