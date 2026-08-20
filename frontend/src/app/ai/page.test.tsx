import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { analyzeJob, getAIStatus, matchResumes } from "@/lib/aiApi";
import type { AIStatus, JobAnalysis, MatchResumesResult } from "@/lib/types";

import AIPage from "./page";

jest.mock("@/lib/aiApi");

const mockedGetAIStatus = getAIStatus as jest.MockedFunction<typeof getAIStatus>;
const mockedAnalyzeJob = analyzeJob as jest.MockedFunction<typeof analyzeJob>;
const mockedMatchResumes = matchResumes as jest.MockedFunction<typeof matchResumes>;

const readyStatus: AIStatus = {
  ollama_available: true,
  configured_model: "qwen2.5:7b",
  model_available: true,
  available_models: ["qwen2.5:7b"],
};

const analysis: JobAnalysis = {
  job_title: "Backend Engineer",
  company: "Acme",
  location: "Remote",
  employment_type: "Full-time",
  experience_level: "Mid-level",
  required_skills: ["Python"],
  preferred_skills: ["Docker"],
  responsibilities: [],
  qualifications: [],
  education_requirements: [],
  keywords: [],
  raw_description: "A job description",
};

const matchResult: MatchResumesResult = {
  results: [
    {
      resume_id: "r1",
      resume_name: "resume.pdf",
      overall_score: 82.5,
      matched_required_skills: ["Python"],
      missing_required_skills: [],
      matched_preferred_skills: [],
      missing_preferred_skills: ["Docker"],
      experience_match: "Meets requirement",
      education_match: "Meets requirement",
      reasoning: "Strong match.",
      score_breakdown: {
        required_skills_score: 1,
        preferred_skills_score: 0,
        experience_score: 0.8,
        education_score: 1,
        role_relevance_score: 0.7,
        weights: {
          required_skills: 0.4,
          preferred_skills: 0.15,
          experience: 0.2,
          education: 0.1,
          role_relevance: 0.15,
        },
      },
    },
  ],
  recommended_resume_id: "r1",
  message: null,
};

describe("AIPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedGetAIStatus.mockResolvedValue(readyStatus);
  });

  it("shows the Ollama-ready status banner", async () => {
    render(<AIPage />);
    expect(await screen.findByTestId("ai-status-ready")).toBeInTheDocument();
  });

  it("analyzes a job description and displays the structured result", async () => {
    mockedAnalyzeJob.mockResolvedValue(analysis);

    render(<AIPage />);
    fireEvent.change(screen.getByPlaceholderText("Paste a job description here..."), {
      target: { value: "We need a backend engineer." },
    });
    fireEvent.click(screen.getByRole("button", { name: /analyze job/i }));

    await waitFor(() => expect(mockedAnalyzeJob).toHaveBeenCalledWith("We need a backend engineer."));
    expect(await screen.findByTestId("job-analysis-result")).toBeInTheDocument();
    expect(screen.getByText("Backend Engineer")).toBeInTheDocument();
  });

  it("shows an error message when job analysis fails", async () => {
    mockedAnalyzeJob.mockRejectedValue(new Error("Ollama unavailable"));

    render(<AIPage />);
    fireEvent.change(screen.getByPlaceholderText("Paste a job description here..."), {
      target: { value: "Some description" },
    });
    fireEvent.click(screen.getByRole("button", { name: /analyze job/i }));

    expect(await screen.findByTestId("analysis-error")).toHaveTextContent(
      "Ollama unavailable",
    );
  });

  it("matches resumes and highlights the recommended one", async () => {
    mockedMatchResumes.mockResolvedValue(matchResult);

    render(<AIPage />);
    fireEvent.change(screen.getByPlaceholderText("Paste a job description here..."), {
      target: { value: "We need a backend engineer." },
    });
    fireEvent.click(screen.getByRole("button", { name: /match resumes/i }));

    await waitFor(() => expect(mockedMatchResumes).toHaveBeenCalledTimes(1));
    expect(await screen.findByTestId("resume-match-result")).toBeInTheDocument();
    expect(screen.getByText("Recommended")).toBeInTheDocument();
    expect(screen.getByText("resume.pdf")).toBeInTheDocument();
  });

  it("shows an error message when resume matching fails", async () => {
    mockedMatchResumes.mockRejectedValue(new Error("No resumes"));

    render(<AIPage />);
    fireEvent.change(screen.getByPlaceholderText("Paste a job description here..."), {
      target: { value: "Some description" },
    });
    fireEvent.click(screen.getByRole("button", { name: /match resumes/i }));

    expect(await screen.findByTestId("match-error")).toHaveTextContent("No resumes");
  });

  it("disables the action buttons until a job description is entered", async () => {
    render(<AIPage />);
    await screen.findByTestId("ai-status-ready");

    expect(screen.getByRole("button", { name: /analyze job/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /match resumes/i })).toBeDisabled();
  });
});
