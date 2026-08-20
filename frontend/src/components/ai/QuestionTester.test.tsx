import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { answerQuestion } from "@/lib/aiApi";
import { listResumes } from "@/lib/resumeApi";
import type { QuestionAnswer } from "@/lib/types";

import QuestionTester from "./QuestionTester";

jest.mock("@/lib/aiApi");
jest.mock("@/lib/resumeApi");

const mockedAnswerQuestion = answerQuestion as jest.MockedFunction<typeof answerQuestion>;
const mockedListResumes = listResumes as jest.MockedFunction<typeof listResumes>;

describe("QuestionTester", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedListResumes.mockResolvedValue([]);
  });

  it("generates a deterministic profile answer", async () => {
    const answer: QuestionAnswer = {
      question: "What is your email?",
      normalized_question: "what is your email",
      category: "personal_information",
      answer: "ada@example.com",
      source: "profile",
      confidence: 1.0,
      requires_human_review: false,
      reason: null,
    };
    mockedAnswerQuestion.mockResolvedValue(answer);

    render(<QuestionTester />);
    fireEvent.change(screen.getByLabelText("Question"), {
      target: { value: "What is your email?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /generate answer/i }));

    expect(await screen.findByTestId("question-result")).toBeInTheDocument();
    expect(screen.getByText("ada@example.com")).toBeInTheDocument();
    expect(screen.getByText("source: profile")).toBeInTheDocument();
    expect(screen.getByTestId("normalized-question")).toHaveTextContent(
      "Normalized: what is your email",
    );
    expect(screen.queryByTestId("requires-human-review")).not.toBeInTheDocument();

    await waitFor(() =>
      expect(mockedAnswerQuestion).toHaveBeenCalledWith(
        expect.objectContaining({ question: "What is your email?", answerLength: "medium" }),
      ),
    );
  });

  it("shows a human-review badge and reason when review is required", async () => {
    const answer: QuestionAnswer = {
      question: "What is your gender?",
      normalized_question: "what is your gender",
      category: "sensitive",
      answer: null,
      source: "human_required",
      confidence: 0.0,
      requires_human_review: true,
      reason: "Sensitive/demographic questions always require human review.",
    };
    mockedAnswerQuestion.mockResolvedValue(answer);

    render(<QuestionTester />);
    fireEvent.change(screen.getByLabelText("Question"), {
      target: { value: "What is your gender?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /generate answer/i }));

    expect(await screen.findByTestId("requires-human-review")).toBeInTheDocument();
    expect(
      screen.getByText("Sensitive/demographic questions always require human review."),
    ).toBeInTheDocument();
  });

  it("shows an error state when the request fails", async () => {
    mockedAnswerQuestion.mockRejectedValue(new Error("Ollama unavailable"));

    render(<QuestionTester />);
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "Why this job?" } });
    fireEvent.click(screen.getByRole("button", { name: /generate answer/i }));

    expect(await screen.findByTestId("question-error")).toHaveTextContent("Ollama unavailable");
  });
});
