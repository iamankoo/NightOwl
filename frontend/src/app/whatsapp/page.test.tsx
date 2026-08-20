import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import {
  connectWhatsApp,
  disconnectWhatsApp,
  getNotificationHistory,
  getWhatsAppStatus,
  retryNotification,
  sendTestNotification,
} from "@/lib/whatsappApi";
import type { ApplicationNotification, WhatsAppStatus } from "@/lib/types";

import WhatsAppPage from "./page";

jest.mock("@/lib/whatsappApi");

const mockedGetWhatsAppStatus = getWhatsAppStatus as jest.MockedFunction<typeof getWhatsAppStatus>;
const mockedConnectWhatsApp = connectWhatsApp as jest.MockedFunction<typeof connectWhatsApp>;
const mockedDisconnectWhatsApp = disconnectWhatsApp as jest.MockedFunction<typeof disconnectWhatsApp>;
const mockedSendTestNotification = sendTestNotification as jest.MockedFunction<typeof sendTestNotification>;
const mockedGetNotificationHistory = getNotificationHistory as jest.MockedFunction<typeof getNotificationHistory>;
const mockedRetryNotification = retryNotification as jest.MockedFunction<typeof retryNotification>;

function makeStatus(overrides: Partial<WhatsAppStatus> = {}): WhatsAppStatus {
  return {
    status: "disconnected",
    qr: null,
    sending_account: null,
    notification_recipient: null,
    error_message: null,
    last_connected_at: null,
    ...overrides,
  };
}

function makeNotification(overrides: Partial<ApplicationNotification> = {}): ApplicationNotification {
  return {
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
    ...overrides,
  };
}

describe("WhatsAppPage", () => {
  beforeEach(() => {
    jest.resetAllMocks();
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus());
    mockedGetNotificationHistory.mockResolvedValue([]);
  });

  it("shows disconnected status by default", async () => {
    render(<WhatsAppPage />);
    expect(await screen.findByTestId("whatsapp-status-badge")).toHaveTextContent("Disconnected");
    expect(screen.getByTestId("whatsapp-sending-account")).toHaveTextContent("-");
    expect(screen.getByTestId("whatsapp-recipient")).toHaveTextContent("-");
  });

  it("shows disabled status", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus({ status: "disabled" }));
    render(<WhatsAppPage />);
    expect(await screen.findByTestId("whatsapp-status-badge")).toHaveTextContent("Disabled");
  });

  it("shows masked sending account and recipient when connected", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(
      makeStatus({ status: "connected", sending_account: "+91******5000", notification_recipient: "+91******1234" }),
    );
    render(<WhatsAppPage />);

    expect(await screen.findByTestId("whatsapp-status-badge")).toHaveTextContent("Connected");
    expect(screen.getByTestId("whatsapp-sending-account")).toHaveTextContent("+91******5000");
    expect(screen.getByTestId("whatsapp-recipient")).toHaveTextContent("+91******1234");
  });

  it("shows the QR code and a dedicated-account warning when auth is required", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(
      makeStatus({ status: "auth_required", qr: "data:image/png;base64,abc123" }),
    );
    render(<WhatsAppPage />);

    expect(await screen.findByTestId("whatsapp-qr-image")).toHaveAttribute("src", "data:image/png;base64,abc123");
    expect(screen.getByTestId("whatsapp-qr-hint")).toHaveTextContent(/dedicated/i);
  });

  it("shows an error message from status", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus({ status: "error", error_message: "Service unreachable" }));
    render(<WhatsAppPage />);

    expect(await screen.findByTestId("whatsapp-status-badge")).toHaveTextContent("Error");
    expect(screen.getByText("Service unreachable")).toBeInTheDocument();
  });

  it("connects", async () => {
    mockedConnectWhatsApp.mockResolvedValue(makeStatus({ status: "connecting" }));
    render(<WhatsAppPage />);
    await screen.findByTestId("whatsapp-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /connect whatsapp/i }));
    await waitFor(() => expect(mockedConnectWhatsApp).toHaveBeenCalled());
  });

  it("disconnects", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus({ status: "connected" }));
    mockedDisconnectWhatsApp.mockResolvedValue(makeStatus());
    render(<WhatsAppPage />);
    await screen.findByTestId("whatsapp-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /disconnect/i }));
    await waitFor(() => expect(mockedDisconnectWhatsApp).toHaveBeenCalled());
  });

  it("sends a test notification and shows success", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus({ status: "connected" }));
    mockedSendTestNotification.mockResolvedValue({ sent: true });
    render(<WhatsAppPage />);
    await screen.findByTestId("whatsapp-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /send test notification/i }));

    expect(await screen.findByTestId("whatsapp-test-success")).toBeInTheDocument();
  });

  it("shows a failure message when the test notification fails", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus({ status: "connected" }));
    mockedSendTestNotification.mockResolvedValue({ sent: false, error_message: "WhatsApp is not connected." });
    render(<WhatsAppPage />);
    await screen.findByTestId("whatsapp-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /send test notification/i }));

    expect(await screen.findByTestId("whatsapp-test-error")).toHaveTextContent("WhatsApp is not connected.");
  });

  it("disables the test button unless connected", async () => {
    mockedGetWhatsAppStatus.mockResolvedValue(makeStatus({ status: "disconnected" }));
    render(<WhatsAppPage />);
    await screen.findByTestId("whatsapp-status-badge");

    expect(screen.getByRole("button", { name: /send test notification/i })).toBeDisabled();
  });

  it("renders notification history rows", async () => {
    mockedGetNotificationHistory.mockResolvedValue([makeNotification()]);
    render(<WhatsAppPage />);

    expect(await screen.findByText("Google")).toBeInTheDocument();
    expect(screen.getByText("Software Engineer")).toBeInTheDocument();
  });

  it("shows an empty state when there is no notification history", async () => {
    render(<WhatsAppPage />);
    expect(await screen.findByTestId("notification-history-empty")).toBeInTheDocument();
  });

  it("shows a retry button only for failed notifications and retries", async () => {
    const failed = makeNotification({ id: "n2", status: "failed", error_message: "not connected", sent_at: null });
    mockedGetNotificationHistory.mockResolvedValue([makeNotification(), failed]);
    mockedRetryNotification.mockResolvedValue({ ...failed, status: "sent", error_message: null });

    render(<WhatsAppPage />);
    await screen.findAllByText("Google");

    const retryButtons = screen.getAllByRole("button", { name: /retry/i });
    expect(retryButtons).toHaveLength(1);

    fireEvent.click(retryButtons[0]);
    await waitFor(() => expect(mockedRetryNotification).toHaveBeenCalledWith("n2"));
  });

  it("shows an error message when a request fails", async () => {
    mockedConnectWhatsApp.mockRejectedValue(new Error("boom"));
    render(<WhatsAppPage />);
    await screen.findByTestId("whatsapp-status-badge");

    fireEvent.click(screen.getByRole("button", { name: /connect whatsapp/i }));
    expect(await screen.findByTestId("whatsapp-error")).toBeInTheDocument();
  });
});
