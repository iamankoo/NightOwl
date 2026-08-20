import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { ApiError } from "@/lib/apiClient";
import {
  analyzeForm,
  closeBrowser,
  fillFields,
  getBrowserStatus,
  inspectPage,
  openBrowser,
  resumeAfterHuman,
  submitApplication,
} from "@/lib/browserApi";
import type { BrowserAnalyzeFormResult, BrowserPageInfo, BrowserStatus } from "@/lib/types";

import BrowserPage from "./page";

jest.mock("@/lib/browserApi");

const mockedOpenBrowser = openBrowser as jest.MockedFunction<typeof openBrowser>;
const mockedInspectPage = inspectPage as jest.MockedFunction<typeof inspectPage>;
const mockedAnalyzeForm = analyzeForm as jest.MockedFunction<typeof analyzeForm>;
const mockedFillFields = fillFields as jest.MockedFunction<typeof fillFields>;
const mockedCloseBrowser = closeBrowser as jest.MockedFunction<typeof closeBrowser>;
const mockedGetBrowserStatus = getBrowserStatus as jest.MockedFunction<typeof getBrowserStatus>;
const mockedResumeAfterHuman = resumeAfterHuman as jest.MockedFunction<typeof resumeAfterHuman>;
const mockedSubmitApplication = submitApplication as jest.MockedFunction<typeof submitApplication>;

const browserStatus: BrowserStatus = {
  safe_mode: true,
  auto_submit: false,
  ai_provider: "chatgpt_browser",
};

const session = {
  session_id: "s-1",
  status: "ready" as const,
  current_url: "http://127.0.0.1:8080/application_form.html",
  title: "NightOwl Test Application Form",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const pageInfo: BrowserPageInfo = {
  session,
  visible_text_excerpt: "Apply for Software Engineer",
  likely_form_present: true,
  likely_authentication_page: false,
  likely_captcha_present: false,
};

describe("BrowserPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedGetBrowserStatus.mockResolvedValue(browserStatus);
  });

  it("shows safe-mode and auto-submit indicators up front", async () => {
    render(<BrowserPage />);
    expect(await screen.findByText("SAFE MODE: ON")).toBeInTheDocument();
    expect(screen.getByText("AUTO SUBMIT: OFF")).toBeInTheDocument();
    expect(screen.getByText(/AI PROVIDER: chatgpt_browser/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /submit application/i })).not.toBeInTheDocument();
  });

  it("opens a browser session and displays session info", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));

    await waitFor(() => expect(mockedOpenBrowser).toHaveBeenCalledWith("http://127.0.0.1:8080/application_form.html"));
    expect(await screen.findByText("s-1")).toBeInTheDocument();
    expect(screen.getByText("ready")).toBeInTheDocument();
  });

  it("inspects the page after opening", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);
    mockedInspectPage.mockResolvedValue(pageInfo);

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("s-1");

    fireEvent.click(screen.getByRole("button", { name: /inspect page/i }));
    await waitFor(() => expect(mockedInspectPage).toHaveBeenCalledWith("s-1"));
  });

  it("analyzes the form and renders the detected-fields table with a final-submission warning", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);
    const analysis: BrowserAnalyzeFormResult = {
      session,
      fields: [
        {
          field_id: "f1",
          element_type: "text_input",
          input_type: "text",
          name: "first_name",
          id: "first_name",
          label: "First Name",
          placeholder: null,
          aria_label: null,
          required: true,
          visible: true,
          enabled: true,
          options: [],
          checked: null,
          button_role: null,
          confidence: 1,
          mapped_candidate_field: "first_name",
          question: null,
          category: null,
          source: "profile",
          requires_human_review: false,
          review_reason: null,
          filled: false,
          resolved_value: "Ada",
          resolved_bool: null,
          checkbox_intent: null,
        },
      ],
      navigation_buttons: [],
      final_submission_buttons: [
        {
          field_id: "f2",
          element_type: "button",
          input_type: "submit",
          name: null,
          id: "submit_btn",
          label: "Submit Application",
          placeholder: null,
          aria_label: null,
          required: false,
          visible: true,
          enabled: true,
          options: [],
          checked: null,
          button_role: "final_submission",
          confidence: 0,
          mapped_candidate_field: null,
          question: null,
          category: null,
          source: null,
          requires_human_review: false,
          review_reason: null,
          filled: false,
          resolved_value: null,
          resolved_bool: null,
          checkbox_intent: null,
        },
      ],
      form_confidence: 0.8,
      intervention_events: [],
    };
    mockedAnalyzeForm.mockResolvedValue(analysis);

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("s-1");

    fireEvent.click(screen.getByRole("button", { name: /analyze form/i }));

    expect(await screen.findByText("First Name")).toBeInTheDocument();
    expect(screen.getByText(/final submission blocked by safe mode/i)).toBeInTheDocument();
  });

  it("shows human-intervention events prominently", async () => {
    mockedOpenBrowser.mockResolvedValue({
      ...pageInfo,
      session: { ...session, status: "waiting_for_human" },
      likely_captcha_present: true,
    });
    mockedAnalyzeForm.mockResolvedValue({
      session: { ...session, status: "waiting_for_human" },
      fields: [],
      navigation_buttons: [],
      final_submission_buttons: [],
      form_confidence: 0,
      intervention_events: [
        { status: "human_required", reason: "CAPTCHA or bot-verification challenge detected.", field: null, question: null },
      ],
    });

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/captcha_page.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("waiting_for_human");

    fireEvent.click(screen.getByRole("button", { name: /analyze form/i }));
    expect(await screen.findByText(/CAPTCHA or bot-verification challenge detected/i)).toBeInTheDocument();
    expect(screen.getByText(/human action required/i)).toBeInTheDocument();
  });

  it("fills safe fields", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);
    mockedFillFields.mockResolvedValue({
      session,
      filled: [],
      skipped: [],
      intervention_events: [],
      final_submission_blocked: false,
    });

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("s-1");

    fireEvent.click(screen.getByRole("button", { name: /fill safe fields/i }));
    await waitFor(() => expect(mockedFillFields).toHaveBeenCalledWith({ sessionId: "s-1" }));
  });

  it("closes the browser and clears session info", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);
    mockedCloseBrowser.mockResolvedValue({ ...session, status: "closed" });

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("s-1");

    fireEvent.click(screen.getByRole("button", { name: /close browser/i }));
    await waitFor(() => expect(mockedCloseBrowser).toHaveBeenCalledWith("s-1"));
    await waitFor(() => expect(screen.queryByText("s-1")).not.toBeInTheDocument());
  });

  it("shows an error message when opening fails", async () => {
    mockedOpenBrowser.mockRejectedValue(new ApiError(400, "URL must use http:// or https://"));

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "file:///etc/passwd" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));

    expect(await screen.findByTestId("browser-error")).toHaveTextContent(
      "URL must use http:// or https://",
    );
  });

  it("shows a Resume button and resumes when paused for CAPTCHA", async () => {
    mockedOpenBrowser.mockResolvedValue({
      ...pageInfo,
      session: { ...session, status: "waiting_for_captcha" },
      likely_captcha_present: true,
    });
    mockedResumeAfterHuman.mockResolvedValue({
      ...pageInfo,
      session: { ...session, status: "ready" },
    });

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/captcha_page.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("waiting_for_captcha");

    const resumeButton = screen.getByRole("button", { name: /resume/i });
    fireEvent.click(resumeButton);
    await waitFor(() => expect(mockedResumeAfterHuman).toHaveBeenCalledWith("s-1"));
    await screen.findByText("ready");
  });

  it("submits the application and shows a blocked result when checks fail", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);
    mockedSubmitApplication.mockResolvedValue({
      session,
      passed: false,
      checks: { required_fields_resolved: false },
      failure_reasons: ["1 required field(s) are not filled."],
      submitted: false,
      confirmed: false,
      confirmation_signal: null,
      submission_reason: null,
    });

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("s-1");

    fireEvent.click(screen.getByRole("button", { name: /^submit application$/i }));
    await waitFor(() => expect(mockedSubmitApplication).toHaveBeenCalledWith("s-1"));

    expect(await screen.findByTestId("submit-result")).toHaveTextContent(
      "1 required field(s) are not filled.",
    );
  });

  it("shows a confirmed submission result", async () => {
    mockedOpenBrowser.mockResolvedValue(pageInfo);
    mockedSubmitApplication.mockResolvedValue({
      session: { ...session, status: "submitted" },
      passed: true,
      checks: {},
      failure_reasons: [],
      submitted: true,
      confirmed: true,
      confirmation_signal: "text:application submitted",
      submission_reason: null,
    });

    render(<BrowserPage />);
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/example.com/i), {
      target: { value: "http://127.0.0.1:8080/application_form.html" },
    });
    fireEvent.click(screen.getByRole("button", { name: /open browser/i }));
    await screen.findByText("s-1");

    fireEvent.click(screen.getByRole("button", { name: /^submit application$/i }));

    expect(await screen.findByTestId("submit-result")).toHaveTextContent(
      "Application submitted and confirmed",
    );
  });
});
