import { render, screen } from "@testing-library/react";

import Home from "./page";

describe("Home page", () => {
  beforeEach(() => {
    global.fetch = jest.fn(() =>
      Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ status: "ok" }),
      }),
    ) as jest.Mock;
  });

  it("renders the NightOwl heading and system status panel", async () => {
    render(<Home />);

    expect(screen.getByRole("heading", { name: "NightOwl" })).toBeInTheDocument();
    expect(screen.getByText("System status")).toBeInTheDocument();

    expect(await screen.findAllByText("ok")).toHaveLength(2);
  });
});
