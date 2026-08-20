import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { deleteResume, listResumes, uploadResume } from "@/lib/resumeApi";
import type { ResumeDetail, ResumeSummary } from "@/lib/types";

import ResumesPage from "./page";

jest.mock("@/lib/resumeApi");

const mockedListResumes = listResumes as jest.MockedFunction<typeof listResumes>;
const mockedUploadResume = uploadResume as jest.MockedFunction<typeof uploadResume>;
const mockedDeleteResume = deleteResume as jest.MockedFunction<typeof deleteResume>;

const resume: ResumeSummary = {
  id: "22222222-2222-2222-2222-222222222222",
  original_filename: "resume.pdf",
  display_name: "resume.pdf",
  file_type: "pdf",
  file_size: 1234,
  extraction_status: "success",
  extraction_error: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

describe("ResumesPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
  });

  it("shows an empty state when there are no resumes", async () => {
    mockedListResumes.mockResolvedValue([]);

    render(<ResumesPage />);

    expect(await screen.findByTestId("resumes-empty")).toBeInTheDocument();
  });

  it("renders uploaded resumes with filename, type, and extraction status", async () => {
    mockedListResumes.mockResolvedValue([resume]);

    render(<ResumesPage />);

    expect(await screen.findByText("resume.pdf")).toBeInTheDocument();
    expect(screen.getByText("pdf")).toBeInTheDocument();
    expect(screen.getByText("success")).toBeInTheDocument();
  });

  it("shows an error state when the resume list fails to load", async () => {
    mockedListResumes.mockRejectedValue(new Error("server unavailable"));

    render(<ResumesPage />);

    expect(await screen.findByTestId("resumes-error")).toHaveTextContent(
      "server unavailable",
    );
  });

  it("uploads a file and adds it to the list", async () => {
    mockedListResumes.mockResolvedValue([]);
    const uploaded: ResumeDetail = { ...resume, extracted_text: "some text" };
    mockedUploadResume.mockResolvedValue(uploaded);

    render(<ResumesPage />);
    await screen.findByTestId("resumes-empty");

    const file = new File(["dummy"], "resume.pdf", { type: "application/pdf" });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /^upload$/i }));

    await waitFor(() => expect(mockedUploadResume).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("resume.pdf")).toBeInTheDocument();
  });

  it("shows an error when upload fails without a file chosen", async () => {
    mockedListResumes.mockResolvedValue([]);

    render(<ResumesPage />);
    await screen.findByTestId("resumes-empty");

    fireEvent.click(screen.getByRole("button", { name: /^upload$/i }));

    expect(
      await screen.findByText("Choose a PDF or DOCX file first"),
    ).toBeInTheDocument();
    expect(mockedUploadResume).not.toHaveBeenCalled();
  });

  it("deletes a resume from the list", async () => {
    mockedListResumes.mockResolvedValue([resume]);
    mockedDeleteResume.mockResolvedValue(undefined);

    render(<ResumesPage />);
    await screen.findByText("resume.pdf");

    fireEvent.click(screen.getByRole("button", { name: /delete/i }));

    await waitFor(() => expect(mockedDeleteResume).toHaveBeenCalledWith(resume.id));
    await waitFor(() =>
      expect(screen.queryByText("resume.pdf")).not.toBeInTheDocument(),
    );
  });
});
