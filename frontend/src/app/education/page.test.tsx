import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import EducationPage from "./page";

describe("EducationPage", () => {
  beforeEach(() => {
    global.fetch = jest.fn((url: string, init?: RequestInit) => {
      if (!init || init.method === undefined) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      }
      if (init.method === "POST") {
        const body = JSON.parse(init.body as string);
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              id: "edu-1",
              ...body,
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            }),
        });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
    }) as jest.Mock;
  });

  it("adds an education entry with a numeric graduation year and CGPA", async () => {
    render(<EducationPage />);
    await screen.findByTestId("Education-empty");

    fireEvent.click(screen.getByRole("button", { name: "+ Add" }));
    fireEvent.change(screen.getByLabelText("Institution"), {
      target: { value: "MIT" },
    });
    fireEvent.change(screen.getByLabelText("Graduation year"), {
      target: { value: "2024" },
    });
    fireEvent.change(screen.getByLabelText("CGPA"), { target: { value: "9.1" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() => {
      const postCall = (global.fetch as jest.Mock).mock.calls.find(
        ([, init]) => init?.method === "POST",
      );
      expect(postCall).toBeDefined();
      const body = JSON.parse(postCall![1].body);
      expect(body).toEqual({
        institution: "MIT",
        degree: null,
        specialization: null,
        start_year: null,
        graduation_year: 2024,
        cgpa: 9.1,
        gpa: null,
        percentage: null,
        coursework: null,
        achievements: null,
        description: null,
      });
    });

    // form closes on successful save
    await waitFor(() =>
      expect(screen.queryByLabelText("Institution")).not.toBeInTheDocument(),
    );
  });
});
