import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { generateCoverLetter } from "@/lib/aiApi";
import { listResumes } from "@/lib/resumeApi";
import type { CoverLetter } from "@/lib/types";

import CoverLetterPanel from "./CoverLetterPanel";

jest.mock("@/lib/aiApi");
jest.mock("@/lib/resumeApi");

const mockedGenerate = generateCoverLetter as jest.MockedFunction<typeof generateCoverLetter>;
const mockedListResumes = listResumes as jest.MockedFunction<typeof listResumes>;

const successfulLetter: CoverLetter = {
  cover_letter: "Dear Hiring Team, I bring hands-on Python experience.",
  cover_letter_markdown: "# Cover Letter — Backend Engineer\n\nDear Hiring Team...",
  word_count: 8,
  key_points_used: ["Python skill"],
  factual_sources: ["Skill: Python"],
  requires_human_review: false,
  reason: null,
};

Object.assign(navigator, { clipboard: { writeText: jest.fn().mockResolvedValue(undefined) } });

describe("CoverLetterPanel", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedListResumes.mockResolvedValue([]);
    (navigator.clipboard.writeText as jest.Mock).mockClear();
  });

  it("generates a cover letter and shows word count + factual sources", async () => {
    mockedGenerate.mockResolvedValue(successfulLetter);

    render(<CoverLetterPanel />);
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "We need a backend engineer skilled in Python." },
    });
    fireEvent.click(screen.getByRole("button", { name: /^generate$/i }));

    expect(await screen.findByTestId("cover-letter-result")).toBeInTheDocument();
    expect(screen.getByText("8 words")).toBeInTheDocument();
    expect(screen.getByText("Skill: Python")).toBeInTheDocument();
    expect(screen.queryByTestId("requires-human-review")).not.toBeInTheDocument();

    await waitFor(() =>
      expect(mockedGenerate).toHaveBeenCalledWith(
        expect.objectContaining({
          jobDescription: "We need a backend engineer skilled in Python.",
          style: "professional",
          length: "standard",
        }),
      ),
    );
  });

  it("copies the cover letter text to the clipboard", async () => {
    mockedGenerate.mockResolvedValue(successfulLetter);

    render(<CoverLetterPanel />);
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "A job description." },
    });
    fireEvent.click(screen.getByRole("button", { name: /^generate$/i }));
    await screen.findByTestId("cover-letter-result");

    fireEvent.click(screen.getByRole("button", { name: /^copy$/i }));

    await waitFor(() =>
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(successfulLetter.cover_letter),
    );
    expect(await screen.findByRole("button", { name: /^copied$/i })).toBeInTheDocument();
  });

  it("shows a human-review reason instead of a letter when information is insufficient", async () => {
    mockedGenerate.mockResolvedValue({
      cover_letter: "",
      cover_letter_markdown: "",
      word_count: 0,
      key_points_used: [],
      factual_sources: [],
      requires_human_review: true,
      reason: "No candidate information available yet to draft a factual cover letter.",
    });

    render(<CoverLetterPanel />);
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "A job description." },
    });
    fireEvent.click(screen.getByRole("button", { name: /^generate$/i }));

    expect(await screen.findByTestId("requires-human-review")).toBeInTheDocument();
    expect(
      screen.getByText("No candidate information available yet to draft a factual cover letter."),
    ).toBeInTheDocument();
  });

  it("shows an error state when the request fails", async () => {
    mockedGenerate.mockRejectedValue(new Error("Ollama unavailable"));

    render(<CoverLetterPanel />);
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "A job description." },
    });
    fireEvent.click(screen.getByRole("button", { name: /^generate$/i }));

    expect(await screen.findByTestId("cover-letter-error")).toHaveTextContent(
      "Ollama unavailable",
    );
  });
});
