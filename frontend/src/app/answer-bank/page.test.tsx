import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import AnswerBankPage from "./page";

describe("AnswerBankPage", () => {
  beforeEach(() => {
    global.fetch = jest.fn((url: string, init?: RequestInit) => {
      if (!init || init.method === undefined) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      }
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            id: "ans-1",
            normalized_question: "what is your email",
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
      });
    }) as jest.Mock;
  });

  it("submits question/answer/category without a client-supplied normalized_question", async () => {
    render(<AnswerBankPage />);
    await screen.findByTestId("Answer Bank-empty");

    fireEvent.click(screen.getByRole("button", { name: "+ Add" }));
    fireEvent.change(screen.getByLabelText("Question"), {
      target: { value: "What is your email?" },
    });
    fireEvent.change(screen.getByLabelText("Answer"), {
      target: { value: "candidate@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() => {
      const postCall = (global.fetch as jest.Mock).mock.calls.find(
        ([, init]) => init?.method === "POST",
      );
      expect(postCall).toBeDefined();
      const body = JSON.parse(postCall![1].body);
      expect(body).toEqual({
        question: "What is your email?",
        category: null,
        tags: [],
        answer: "candidate@example.com",
      });
      expect(body.normalized_question).toBeUndefined();
    });
  });
});
