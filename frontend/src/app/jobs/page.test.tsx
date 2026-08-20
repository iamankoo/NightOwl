import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import {
  addDiscoveredJobsToQueue,
  applicationsExportCsvUrl,
  cancelQueueItem,
  discoverCompanies,
  listApplications,
  listQueue,
  matchQueueItem,
  processNextQueueItem,
  resumeQueueItem,
  retryQueueItem,
  submitQueueItems,
} from "@/lib/jobsApi";
import { getGmailStatus } from "@/lib/gmailApi";
import { listResumes } from "@/lib/resumeApi";
import { getNotificationHistory } from "@/lib/whatsappApi";
import type {
  ApplicationNotification,
  CompanyDiscoveryResult,
  JobApplicationRecord,
  JobMatchResult,
  QueueItem,
  QueueSubmissionResult,
} from "@/lib/types";

import JobsPage from "./page";

jest.mock("@/lib/jobsApi");
jest.mock("@/lib/resumeApi");
jest.mock("@/lib/gmailApi");
jest.mock("@/lib/whatsappApi");

const mockedSubmitQueueItems = submitQueueItems as jest.MockedFunction<typeof submitQueueItems>;
const mockedListQueue = listQueue as jest.MockedFunction<typeof listQueue>;
const mockedListApplications = listApplications as jest.MockedFunction<typeof listApplications>;
const mockedProcessNext = processNextQueueItem as jest.MockedFunction<typeof processNextQueueItem>;
const mockedResumeQueueItem = resumeQueueItem as jest.MockedFunction<typeof resumeQueueItem>;
const mockedCancelQueueItem = cancelQueueItem as jest.MockedFunction<typeof cancelQueueItem>;
const mockedRetryQueueItem = retryQueueItem as jest.MockedFunction<typeof retryQueueItem>;
const mockedListResumes = listResumes as jest.MockedFunction<typeof listResumes>;
const mockedApplicationsExportCsvUrl = applicationsExportCsvUrl as jest.MockedFunction<
  typeof applicationsExportCsvUrl
>;
const mockedDiscoverCompanies = discoverCompanies as jest.MockedFunction<typeof discoverCompanies>;
const mockedAddDiscoveredJobsToQueue = addDiscoveredJobsToQueue as jest.MockedFunction<
  typeof addDiscoveredJobsToQueue
>;
const mockedGetGmailStatus = getGmailStatus as jest.MockedFunction<typeof getGmailStatus>;
const mockedGetNotificationHistory = getNotificationHistory as jest.MockedFunction<typeof getNotificationHistory>;
const mockedMatchQueueItem = matchQueueItem as jest.MockedFunction<typeof matchQueueItem>;

function makeMatchResult(overrides: Partial<JobMatchResult> = {}): JobMatchResult {
  return {
    job_id: "q-1",
    overall_score: 82.5,
    recommendation: "strong_match",
    confidence: 0.9,
    role_match: { status: "match", matched_roles: ["AI Engineer"], best_priority_rank: 1, reason: "Signals align." },
    skill_match: {
      status: "match", required_coverage: 1, preferred_coverage: 1,
      matched_required: ["Python", "FastAPI"], missing_required: [], matched_preferred: [],
      missing_preferred: [], unknown_skills: [], reason: "All required skills verified.",
    },
    experience_match: { status: "not_applicable", reason: "No requirement stated." },
    education_match: { status: "match", cgpa_requirement_met: null, reason: "Bachelor's on file." },
    employment_type_match: { status: "match", reason: "Internship accepted." },
    work_mode_match: { status: "match", detected_work_mode: "remote", reason: "Remote accepted." },
    location_match: { status: "match", reason: "India." },
    availability_match: {
      status: "match", requested_start_date: null, candidate_available_from: null,
      human_review_required: false, reason: "Available immediately.",
    },
    salary_match: {
      status: "unknown", job_salary_lpa_min: null, job_salary_lpa_max: null,
      candidate_expected_lpa: 20, reason: "No salary stated.",
    },
    eligibility_status: "pass",
    knockout_status: "pass",
    knockouts: [],
    resume_match: {
      recommended_resume_id: "r-1", recommended_resume_name: "AI/ML Engineer Resume",
      overall_score: 88, ambiguous: false, reason: "Confident best match.",
    },
    matched_requirements: ["Python", "FastAPI"],
    missing_requirements: [],
    unknown_requirements: [],
    warnings: [],
    reasons: [],
    human_review_required: false,
    ...overrides,
  };
}

function makeDiscoveryResult(overrides: Partial<CompanyDiscoveryResult> = {}): CompanyDiscoveryResult {
  return {
    company_name: "Acme Robotics",
    official_domain: "acmerobotics.com",
    careers_url: "https://acmerobotics.com/careers",
    career_source_type: "official_site",
    confidence: 0.95,
    discovered_jobs: [
      {
        title: "Senior Backend Engineer",
        location: "Bangalore, IN",
        employment_type: "Full-Time",
        job_url: "https://acmerobotics.com/careers/backend",
        application_url: "https://acmerobotics.com/careers/backend",
        source: "official_site",
        date_posted: null,
      },
    ],
    requires_human_review: false,
    review_reason: null,
    candidates: [],
    from_cache: false,
    ...overrides,
  };
}

function makeItem(overrides: Partial<QueueItem> = {}): QueueItem {
  return {
    id: "q-1",
    input_type: "url",
    input_value: "https://example.com/job/1",
    normalized_url: "https://example.com/job/1",
    status: "pending",
    company_name: null,
    role_title: null,
    job_url: "https://example.com/job/1",
    career_url: null,
    application_url: null,
    source: null,
    selected_resume_id: null,
    match_score: null,
    match_reasoning: null,
    error_message: null,
    human_review_reason: null,
    email_verification_status: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    started_at: null,
    completed_at: null,
    ...overrides,
  };
}

describe("JobsPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedListQueue.mockResolvedValue([]);
    mockedListApplications.mockResolvedValue([]);
    mockedListResumes.mockResolvedValue([]);
    mockedApplicationsExportCsvUrl.mockReturnValue("http://localhost:8000/api/jobs/applications/export.csv");
    mockedGetGmailStatus.mockResolvedValue({
      status: "disconnected",
      email_address: null,
      scopes: [],
      last_verified_at: null,
      error_message: null,
      send_authorized: false,
    });
    mockedGetNotificationHistory.mockResolvedValue([]);
  });

  it("shows an empty state for the queue and application history", async () => {
    render(<JobsPage />);
    expect(await screen.findByTestId("queue-empty")).toBeInTheDocument();
    expect(screen.getByTestId("applications-empty")).toBeInTheDocument();
  });

  it("adds a single URL to the queue", async () => {
    const result: QueueSubmissionResult = {
      results: [
        {
          input: { type: "url", value: "https://example.com/job/1" },
          created: true,
          item: makeItem(),
          duplicate_of: null,
          reason: null,
        },
      ],
    };
    mockedSubmitQueueItems.mockResolvedValue(result);
    mockedListQueue.mockResolvedValueOnce([]).mockResolvedValue([makeItem()]);

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.change(screen.getByPlaceholderText(/paste job urls/i), {
      target: { value: "https://example.com/job/1" },
    });
    fireEvent.click(screen.getByRole("button", { name: /add to queue/i }));

    await waitFor(() =>
      expect(mockedSubmitQueueItems).toHaveBeenCalledWith([{ type: "url", value: "https://example.com/job/1" }]),
    );
    expect(await screen.findByText("https://example.com/job/1")).toBeInTheDocument();
  });

  it("classifies multiple lines as URLs and company names", async () => {
    mockedSubmitQueueItems.mockResolvedValue({ results: [] });

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.change(screen.getByPlaceholderText(/paste job urls/i), {
      target: { value: "https://company.com/job/123\nGoogle\nMicrosoft" },
    });
    fireEvent.click(screen.getByRole("button", { name: /add to queue/i }));

    await waitFor(() =>
      expect(mockedSubmitQueueItems).toHaveBeenCalledWith([
        { type: "url", value: "https://company.com/job/123" },
        { type: "company", value: "Google" },
        { type: "company", value: "Microsoft" },
      ]),
    );
  });

  it("displays queue items with status icons and company/role", async () => {
    mockedListQueue.mockResolvedValue([
      makeItem({ company_name: "Acme Robotics", role_title: "Backend Engineer", status: "ready_to_submit" }),
    ]);

    render(<JobsPage />);

    expect(await screen.findByText("Acme Robotics")).toBeInTheDocument();
    expect(screen.getByText("Backend Engineer")).toBeInTheDocument();
    expect(screen.getByText("ready_to_submit")).toBeInTheDocument();
  });

  it("computes and displays a job match recommendation without changing queue status", async () => {
    const item = makeItem({ id: "q-1", company_name: "Acme Robotics", status: "pending" });
    mockedListQueue.mockResolvedValue([item]);
    mockedMatchQueueItem.mockResolvedValue(makeMatchResult());

    render(<JobsPage />);
    fireEvent.click(await screen.findByTestId("match-button-q-1"));

    expect(await screen.findByTestId("match-result-q-1")).toBeInTheDocument();
    expect(mockedMatchQueueItem).toHaveBeenCalledWith("q-1");
    expect(screen.getByText("Strong Match")).toBeInTheDocument();
    expect(screen.getByText(/Match score: 82.5/)).toBeInTheDocument();
    // Never mutates the queue item's own status as a side effect of matching.
    expect(screen.getByText("pending")).toBeInTheDocument();
  });

  it("shows an error instead of crashing when matching fails", async () => {
    mockedListQueue.mockResolvedValue([makeItem({ id: "q-1" })]);
    mockedMatchQueueItem.mockRejectedValue(new Error("boom"));

    render(<JobsPage />);
    fireEvent.click(await screen.findByTestId("match-button-q-1"));

    expect(await screen.findByText(/could not compute a match/i)).toBeInTheDocument();
  });

  it("links each queue item to the outreach page pre-filled with its details", async () => {
    mockedListQueue.mockResolvedValue([
      makeItem({ id: "q-42", company_name: "Acme Robotics", role_title: "Backend Engineer" }),
    ]);

    render(<JobsPage />);

    const link = await screen.findByRole("link", { name: /email recruiter/i });
    const href = link.getAttribute("href") ?? "";
    expect(href).toContain("/outreach?");
    expect(href).toContain("queue_item_id=q-42");
    expect(href).toContain("company=Acme");
    expect(href).toContain("role=Backend");
  });

  it("processes the next job and shows it as the current job", async () => {
    const processed = makeItem({ company_name: "Acme Robotics", role_title: "Backend Engineer", status: "ready_to_submit" });
    mockedProcessNext.mockResolvedValue(processed);

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.click(screen.getByRole("button", { name: /^process next$/i }));

    await waitFor(() => expect(mockedProcessNext).toHaveBeenCalled());
    expect(await screen.findByTestId("current-job")).toHaveTextContent("Acme Robotics");
  });

  it("shows a human-review banner with a resume-processing control", async () => {
    mockedListQueue.mockResolvedValue([
      makeItem({
        status: "waiting_for_human",
        company_name: "Beta Analytics",
        human_review_reason: "1 field(s) need review: certify: requires human review",
      }),
    ]);
    mockedResumeQueueItem.mockResolvedValue(makeItem({ status: "ready_to_submit", company_name: "Beta Analytics" }));

    render(<JobsPage />);

    const banner = await screen.findByTestId("human-review-banner");
    expect(banner).toHaveTextContent("Beta Analytics");
    expect(banner).toHaveTextContent("certify");

    fireEvent.click(screen.getByRole("button", { name: /resume processing/i }));
    await waitFor(() => expect(mockedResumeQueueItem).toHaveBeenCalledWith("q-1"));
  });

  it("shows an email-verification-required banner with Check Now and Cancel controls", async () => {
    mockedGetGmailStatus.mockResolvedValue({
      status: "connected",
      email_address: "candidate@gmail.com",
      scopes: [],
      last_verified_at: null,
      error_message: null,
      send_authorized: false,
    });
    mockedListQueue.mockResolvedValue([
      makeItem({
        status: "waiting_for_email_verification",
        company_name: "Acme Robotics",
        role_title: "Backend Engineer",
        human_review_reason: "No verification email arrived within 120s.",
      }),
    ]);
    mockedResumeQueueItem.mockResolvedValue(
      makeItem({ status: "ready_to_submit", company_name: "Acme Robotics" }),
    );
    mockedCancelQueueItem.mockResolvedValue(makeItem({ status: "cancelled" }));

    render(<JobsPage />);

    const banner = await screen.findByTestId("email-verification-banner");
    expect(banner).toHaveTextContent("Acme Robotics");
    expect(banner).toHaveTextContent("Backend Engineer");
    expect(screen.getByTestId("email-verification-gmail-status")).toHaveTextContent("Connected");

    fireEvent.click(screen.getByRole("button", { name: /check now/i }));
    await waitFor(() => expect(mockedResumeQueueItem).toHaveBeenCalledWith("q-1"));
  });

  it("cancels a pending job", async () => {
    mockedListQueue.mockResolvedValue([makeItem({ status: "pending" })]);
    mockedCancelQueueItem.mockResolvedValue(makeItem({ status: "cancelled" }));

    render(<JobsPage />);
    await screen.findByText("https://example.com/job/1");

    fireEvent.click(screen.getByRole("button", { name: /^cancel$/i }));
    await waitFor(() => expect(mockedCancelQueueItem).toHaveBeenCalledWith("q-1"));
  });

  it("retries a failed job", async () => {
    mockedListQueue.mockResolvedValue([makeItem({ status: "failed", error_message: "Something broke" })]);
    mockedRetryQueueItem.mockResolvedValue(makeItem({ status: "pending" }));

    render(<JobsPage />);
    await screen.findByText("https://example.com/job/1");

    fireEvent.click(screen.getByRole("button", { name: /^retry$/i }));
    await waitFor(() => expect(mockedRetryQueueItem).toHaveBeenCalledWith("q-1"));
  });

  it("shows application history rows", async () => {
    const application: JobApplicationRecord = {
      id: "app-1",
      queue_item_id: "q-1",
      company_name: "Acme Robotics",
      role_title: "Backend Engineer",
      job_url: "https://example.com/job/1",
      application_url: "https://example.com/apply/1",
      resume_id: "r-1",
      resume_name: "ada_resume.pdf",
      status: "submitted",
      submitted_at: "2026-01-05T00:00:00Z",
      submission_confirmed: true,
      confirmation_text: "Thank you for applying!",
      confirmation_url: "https://example.com/confirmation",
      error_message: null,
      created_at: "2026-01-05T00:00:00Z",
      updated_at: "2026-01-05T00:00:00Z",
    };
    mockedListApplications.mockResolvedValue([application]);

    render(<JobsPage />);

    expect(await screen.findByText("ada_resume.pdf")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /export csv/i })).toHaveAttribute(
      "href",
      expect.stringContaining("/api/jobs/applications/export.csv"),
    );
  });

  it("discovers jobs for a company and shows the verified result", async () => {
    mockedDiscoverCompanies.mockResolvedValue({ results: [makeDiscoveryResult()] });

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.change(screen.getByPlaceholderText(/^company names, one per line/i), {
      target: { value: "Acme Robotics" },
    });
    fireEvent.click(screen.getByRole("button", { name: /discover jobs/i }));

    await waitFor(() => expect(mockedDiscoverCompanies).toHaveBeenCalledWith(["Acme Robotics"]));
    const resultBlock = await screen.findByTestId("discovery-result-Acme Robotics");
    expect(resultBlock).toHaveTextContent("acmerobotics.com");
    expect(resultBlock).toHaveTextContent("Senior Backend Engineer");
  });

  it("shows a verification-required banner and resolves it via a chosen candidate", async () => {
    const ambiguous = makeDiscoveryResult({
      official_domain: null,
      careers_url: null,
      career_source_type: null,
      requires_human_review: true,
      review_reason: "NightOwl found multiple possible websites for this company.",
      discovered_jobs: [],
      candidates: [
        { title: "Acme Robotics", url: "https://acmerobotics.com", domain: "acmerobotics.com", confidence: 0.5 },
        { title: "Acme Robotics", url: "https://acmerobotics.io", domain: "acmerobotics.io", confidence: 0.5 },
      ],
    });
    const resolved = makeDiscoveryResult({ official_domain: "acmerobotics.io" });
    mockedDiscoverCompanies.mockResolvedValueOnce({ results: [ambiguous] }).mockResolvedValueOnce({
      results: [resolved],
    });

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.change(screen.getByPlaceholderText(/^company names, one per line/i), {
      target: { value: "Acme Robotics" },
    });
    fireEvent.click(screen.getByRole("button", { name: /discover jobs/i }));

    const banner = await screen.findByTestId("discovery-review-required");
    expect(banner).toHaveTextContent("COMPANY VERIFICATION REQUIRED");
    expect(banner).toHaveTextContent("acmerobotics.io");

    fireEvent.click(screen.getAllByRole("button", { name: /use this one/i })[1]);

    await waitFor(() =>
      expect(mockedDiscoverCompanies).toHaveBeenLastCalledWith(["Acme Robotics"], {
        chosenDomain: "acmerobotics.io",
      }),
    );
    expect(await screen.findByText("acmerobotics.io")).toBeInTheDocument();
  });

  it("adds selected discovered jobs to the queue", async () => {
    mockedDiscoverCompanies.mockResolvedValue({ results: [makeDiscoveryResult()] });
    mockedAddDiscoveredJobsToQueue.mockResolvedValue({ results: [] });

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.change(screen.getByPlaceholderText(/^company names, one per line/i), {
      target: { value: "Acme Robotics" },
    });
    fireEvent.click(screen.getByRole("button", { name: /discover jobs/i }));
    await screen.findByTestId("discovered-jobs-table");

    fireEvent.click(screen.getByRole("checkbox", { name: /select senior backend engineer/i }));
    fireEvent.click(screen.getByRole("button", { name: /add selected to queue/i }));

    await waitFor(() =>
      expect(mockedAddDiscoveredJobsToQueue).toHaveBeenCalledWith(["https://acmerobotics.com/careers/backend"]),
    );
  });

  it("shows a discovery error without crashing", async () => {
    mockedDiscoverCompanies.mockRejectedValue(new Error("boom"));

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    fireEvent.change(screen.getByPlaceholderText(/^company names, one per line/i), {
      target: { value: "Acme Robotics" },
    });
    fireEvent.click(screen.getByRole("button", { name: /discover jobs/i }));

    expect(await screen.findByTestId("jobs-error")).toBeInTheDocument();
  });

  it("shows a WhatsApp notification summary badge linking to /whatsapp when notifications exist", async () => {
    const notification: ApplicationNotification = {
      id: "n1",
      queue_item_id: "q1",
      job_application_id: "app1",
      notification_type: "application_submitted",
      company_name: "Google",
      role_title: "Software Engineer",
      application_status: "submitted",
      channel: "whatsapp",
      recipient: "+91******5000",
      status: "sent",
      message_id: "msg1",
      error_message: null,
      attempts: 1,
      sent_at: "2026-08-17T16:30:00Z",
      created_at: "2026-08-17T16:29:00Z",
      updated_at: "2026-08-17T16:30:00Z",
    };
    mockedGetNotificationHistory.mockResolvedValue([notification]);

    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    const badge = await screen.findByTestId("whatsapp-summary-badge");
    expect(badge).toHaveTextContent("WhatsApp: 1 sent, 0 failed");
    expect(badge).toHaveAttribute("href", "/whatsapp");
  });

  it("does not show the WhatsApp summary badge when there is no notification history", async () => {
    render(<JobsPage />);
    await screen.findByTestId("queue-empty");

    expect(screen.queryByTestId("whatsapp-summary-badge")).not.toBeInTheDocument();
  });
});
