import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { authorizeGmailSend, connectGmail, disconnectGmail, getGmailStatus, testGmailConnection } from "@/lib/gmailApi";
import type { GmailStatus } from "@/lib/types";

import GmailPage from "./page";

jest.mock("@/lib/gmailApi");

const mockedGetGmailStatus = getGmailStatus as jest.MockedFunction<typeof getGmailStatus>;
const mockedConnectGmail = connectGmail as jest.MockedFunction<typeof connectGmail>;
const mockedDisconnectGmail = disconnectGmail as jest.MockedFunction<typeof disconnectGmail>;
const mockedTestGmailConnection = testGmailConnection as jest.MockedFunction<typeof testGmailConnection>;
const mockedAuthorizeGmailSend = authorizeGmailSend as jest.MockedFunction<typeof authorizeGmailSend>;

function makeStatus(overrides: Partial<GmailStatus> = {}): GmailStatus {
  return {
    status: "disconnected",
    email_address: null,
    scopes: [],
    last_verified_at: null,
    error_message: null,
    send_authorized: false,
    ...overrides,
  };
}

describe("GmailPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedGetGmailStatus.mockResolvedValue(makeStatus());
  });

  it("shows disconnected status by default", async () => {
    render(<GmailPage />);
    expect(await screen.findByTestId("gmail-status-badge")).toHaveTextContent("Disconnected");
    expect(screen.getByTestId("gmail-email")).toHaveTextContent("-");
  });

  it("shows the connected account and last verified time", async () => {
    mockedGetGmailStatus.mockResolvedValue(
      makeStatus({ status: "connected", email_address: "candidate@gmail.com", last_verified_at: "2026-01-01T00:00:00Z" }),
    );
    render(<GmailPage />);
    expect(await screen.findByTestId("gmail-status-badge")).toHaveTextContent("Connected");
    expect(screen.getByTestId("gmail-email")).toHaveTextContent("candidate@gmail.com");
  });

  it("starts authorization and shows the authorizing hint", async () => {
    mockedConnectGmail.mockResolvedValue({ authorization_url: "https://accounts.google.com/o/oauth2/v2/auth?x=1", status: "authorizing" });
    mockedGetGmailStatus
      .mockResolvedValueOnce(makeStatus())
      .mockResolvedValue(makeStatus({ status: "authorizing" }));

    render(<GmailPage />);
    await screen.findByTestId("gmail-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /^connect gmail$/i }));

    await waitFor(() => expect(mockedConnectGmail).toHaveBeenCalled());
    expect(await screen.findByTestId("gmail-authorizing-hint")).toBeInTheDocument();
  });

  it("disconnects", async () => {
    mockedGetGmailStatus.mockResolvedValue(makeStatus({ status: "connected", email_address: "candidate@gmail.com" }));
    mockedDisconnectGmail.mockResolvedValue(makeStatus());

    render(<GmailPage />);
    await screen.findByTestId("gmail-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /disconnect gmail/i }));
    await waitFor(() => expect(mockedDisconnectGmail).toHaveBeenCalled());
  });

  it("tests the connection", async () => {
    mockedGetGmailStatus.mockResolvedValue(makeStatus({ status: "connected" }));
    mockedTestGmailConnection.mockResolvedValue(makeStatus({ status: "connected" }));

    render(<GmailPage />);
    await screen.findByTestId("gmail-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /test connection/i }));
    await waitFor(() => expect(mockedTestGmailConnection).toHaveBeenCalled());
  });

  it("shows not-authorized for outreach sending and offers to authorize it when connected", async () => {
    mockedGetGmailStatus.mockResolvedValue(makeStatus({ status: "connected", email_address: "candidate@gmail.com" }));

    render(<GmailPage />);

    expect(await screen.findByTestId("gmail-send-authorized")).toHaveTextContent("Not authorized");
    expect(screen.getByRole("button", { name: /authorize sending/i })).toBeEnabled();
  });

  it("authorizes outreach sending", async () => {
    mockedGetGmailStatus
      .mockResolvedValueOnce(makeStatus({ status: "connected", email_address: "candidate@gmail.com" }))
      .mockResolvedValue(makeStatus({ status: "connected", email_address: "candidate@gmail.com", send_authorized: true }));
    mockedAuthorizeGmailSend.mockResolvedValue({
      authorization_url: "https://accounts.google.com/o/oauth2/v2/auth?x=1",
      status: "authorizing",
    });

    render(<GmailPage />);
    await screen.findByTestId("gmail-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /authorize sending/i }));

    await waitFor(() => expect(mockedAuthorizeGmailSend).toHaveBeenCalled());
    expect(await screen.findByTestId("gmail-send-authorized")).toHaveTextContent("Authorized");
  });

  it("shows an error message when a request fails", async () => {
    mockedConnectGmail.mockRejectedValue(new Error("boom"));
    render(<GmailPage />);
    await screen.findByTestId("gmail-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /^connect gmail$/i }));
    expect(await screen.findByTestId("gmail-error")).toBeInTheDocument();
  });
});
