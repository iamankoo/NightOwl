import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import {
  createAvailabilityRule,
  createOutreachDraft,
  createTemplate,
  deleteTemplate,
  getAvailability,
  getOutreachHistory,
  listAvailabilityRules,
  listTemplates,
  sendOutreach,
} from "@/lib/outreachApi";
import type { AvailabilityResult, AvailabilityRule, EmailTemplate, OutreachDraft, OutreachEmailRecord } from "@/lib/types";

import OutreachPage from "./page";

jest.mock("@/lib/outreachApi");
jest.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
}));

const mockedListTemplates = listTemplates as jest.MockedFunction<typeof listTemplates>;
const mockedGetAvailability = getAvailability as jest.MockedFunction<typeof getAvailability>;
const mockedListAvailabilityRules = listAvailabilityRules as jest.MockedFunction<typeof listAvailabilityRules>;
const mockedGetOutreachHistory = getOutreachHistory as jest.MockedFunction<typeof getOutreachHistory>;
const mockedCreateOutreachDraft = createOutreachDraft as jest.MockedFunction<typeof createOutreachDraft>;
const mockedSendOutreach = sendOutreach as jest.MockedFunction<typeof sendOutreach>;
const mockedCreateTemplate = createTemplate as jest.MockedFunction<typeof createTemplate>;
const mockedDeleteTemplate = deleteTemplate as jest.MockedFunction<typeof deleteTemplate>;
const mockedCreateAvailabilityRule = createAvailabilityRule as jest.MockedFunction<typeof createAvailabilityRule>;

function makeTemplate(overrides: Partial<EmailTemplate> = {}): EmailTemplate {
  return {
    id: "t-1",
    name: "Internship Recruiter Outreach",
    description: null,
    opportunity_type: "internship",
    outreach_type: "recruiter_outreach",
    work_mode: null,
    subject_template: "Application for {{role.title}}",
    body_template: "Hi {{recruiter.first_name}},",
    is_active: true,
    is_default: true,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function makeDraft(overrides: Partial<OutreachDraft> = {}): OutreachDraft {
  return {
    id: "draft-1",
    recipient_email: "recruiter@acme.com",
    recipient_name: null,
    company_name: "Acme",
    role_title: "Backend Engineer",
    role_location: "Remote",
    job_url: null,
    queue_item_id: null,
    opportunity_type: "full_time",
    work_mode: "remote",
    outreach_type: "recruiter_outreach",
    template_id: "t-1",
    template_name: "Internship Recruiter Outreach",
    resume_id: null,
    resume_name: null,
    attach_resume: false,
    subject: "Application for Backend Engineer",
    body: "Hi there, ...",
    availability_message: "I am currently available immediately.",
    ai_personalization_used: false,
    status: "ready",
    is_valid: true,
    validation_errors: [],
    requires_human_review: false,
    review_reason: null,
    duplicate_warning: null,
    template_ambiguous: false,
    template_candidates: [],
    ...overrides,
  };
}

function makeAvailability(overrides: Partial<AvailabilityResult> = {}): AvailabilityResult {
  return {
    opportunity_type: "internship",
    work_mode: "unspecified",
    available: true,
    availability_date: null,
    reason: "Available immediately.",
    human_review_required: false,
    message: "I am available to start an internship immediately.",
    ...overrides,
  };
}

function makeRule(overrides: Partial<AvailabilityRule> = {}): AvailabilityRule {
  return {
    id: "rule-1",
    opportunity_type: "internship",
    work_mode: null,
    available_immediately: true,
    available_from: null,
    notes: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function makeSentRecord(overrides: Partial<OutreachEmailRecord> = {}): OutreachEmailRecord {
  return {
    id: "draft-1",
    recipient_email: "recruiter@acme.com",
    recipient_name: null,
    company_name: "Acme",
    role_title: "Backend Engineer",
    job_url: null,
    queue_item_id: null,
    opportunity_type: "full_time",
    work_mode: "remote",
    outreach_type: "recruiter_outreach",
    template_id: "t-1",
    resume_id: null,
    attach_resume: false,
    subject: "Application for Backend Engineer",
    body: "Hi there, ...",
    availability_message: "I am currently available immediately.",
    ai_personalization_used: false,
    status: "sent",
    requires_human_review: false,
    review_reason: null,
    gmail_message_id: "gm-1",
    gmail_thread_id: "gm-1",
    sent_at: "2026-01-01T00:00:00Z",
    error_message: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

describe("OutreachPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedListTemplates.mockResolvedValue([makeTemplate()]);
    mockedGetAvailability.mockResolvedValue([makeAvailability()]);
    mockedListAvailabilityRules.mockResolvedValue([makeRule()]);
    mockedGetOutreachHistory.mockResolvedValue([]);
  });

  it("renders all five dashboard sections", async () => {
    render(<OutreachPage />);

    expect(await screen.findByTestId("create-outreach-section")).toBeInTheDocument();
    expect(screen.getByTestId("email-preview-section")).toBeInTheDocument();
    expect(screen.getByTestId("templates-section")).toBeInTheDocument();
    expect(screen.getByTestId("sent-history-section")).toBeInTheDocument();
    expect(screen.getByTestId("availability-section")).toBeInTheDocument();
  });

  it("shows availability results from the backend", async () => {
    render(<OutreachPage />);

    const summary = await screen.findByTestId("availability-summary");
    expect(summary).toHaveTextContent("I am available to start an internship immediately.");
  });

  it("generates a draft and shows it in the preview section", async () => {
    mockedCreateOutreachDraft.mockResolvedValue(makeDraft());

    render(<OutreachPage />);
    await screen.findByTestId("create-outreach-section");

    fireEvent.change(screen.getByLabelText(/recipient email/i), { target: { value: "recruiter@acme.com" } });
    fireEvent.change(screen.getByLabelText(/^company$/i), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: /generate draft/i }));

    await waitFor(() => expect(mockedCreateOutreachDraft).toHaveBeenCalled());
    expect(mockedCreateOutreachDraft.mock.calls[0][0]).toMatchObject({
      recipient_email: "recruiter@acme.com",
      company_name: "Acme",
    });
    expect(await screen.findByTestId("preview-subject")).toHaveTextContent("Application for Backend Engineer");
    expect(screen.getByTestId("preview-body")).toHaveTextContent("Hi there");
  });

  it("approves and sends a valid draft", async () => {
    mockedCreateOutreachDraft.mockResolvedValue(makeDraft());
    mockedSendOutreach.mockResolvedValue({ outreach_email: makeSentRecord(), duplicate_warning: null });

    render(<OutreachPage />);
    await screen.findByTestId("create-outreach-section");

    fireEvent.change(screen.getByLabelText(/recipient email/i), { target: { value: "recruiter@acme.com" } });
    fireEvent.change(screen.getByLabelText(/^company$/i), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: /generate draft/i }));
    await screen.findByTestId("preview-subject");

    fireEvent.click(screen.getByRole("button", { name: /approve & send/i }));

    await waitFor(() => expect(mockedSendOutreach).toHaveBeenCalledWith("draft-1", false));
    expect(await screen.findByTestId("preview-send-result")).toHaveTextContent("sent");
  });

  it("disables sending when the draft requires human review", async () => {
    mockedCreateOutreachDraft.mockResolvedValue(
      makeDraft({ is_valid: false, requires_human_review: true, review_reason: "Availability not configured." }),
    );

    render(<OutreachPage />);
    await screen.findByTestId("create-outreach-section");

    fireEvent.change(screen.getByLabelText(/recipient email/i), { target: { value: "recruiter@acme.com" } });
    fireEvent.change(screen.getByLabelText(/^company$/i), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: /generate draft/i }));

    await screen.findByTestId("preview-human-review");
    expect(screen.getByRole("button", { name: /approve & send/i })).toBeDisabled();
  });

  it("creates a new template", async () => {
    mockedCreateTemplate.mockResolvedValue(makeTemplate({ id: "t-2", name: "New Template" }));

    render(<OutreachPage />);
    await screen.findByTestId("templates-section");

    fireEvent.click(screen.getByRole("button", { name: /^create$/i }));
    fireEvent.change(screen.getByLabelText(/template name/i), { target: { value: "New Template" } });
    fireEvent.change(screen.getByLabelText(/^subject$/i), { target: { value: "Hi {{candidate.name}}" } });
    fireEvent.change(screen.getByLabelText(/^body$/i), { target: { value: "Body {{candidate.name}}" } });
    fireEvent.click(screen.getByRole("button", { name: /save template/i }));

    await waitFor(() => expect(mockedCreateTemplate).toHaveBeenCalled());
  });

  it("deletes a template", async () => {
    mockedDeleteTemplate.mockResolvedValue(undefined);

    render(<OutreachPage />);
    const table = await screen.findByTestId("templates-table");
    await waitFor(() => expect(table).toHaveTextContent("Internship Recruiter Outreach"));

    fireEvent.click(within(table).getByRole("button", { name: /^delete$/i }));

    await waitFor(() => expect(mockedDeleteTemplate).toHaveBeenCalledWith("t-1"));
  });

  it("adds an availability rule", async () => {
    mockedCreateAvailabilityRule.mockResolvedValue(makeRule({ id: "rule-2" }));

    render(<OutreachPage />);
    await screen.findByTestId("availability-section");

    fireEvent.click(screen.getByRole("button", { name: /add rule/i }));

    await waitFor(() => expect(mockedCreateAvailabilityRule).toHaveBeenCalled());
  });
});
