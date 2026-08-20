/**
 * Owns the single Baileys (WhatsApp Web) socket for NightOwl's dedicated
 * notification account. This is intentionally the ONLY module in this
 * service that touches Baileys directly - server.js only ever calls the
 * plain functions exported here (connect/disconnect/status/sendMessage),
 * mirroring the Python backend's provider-abstraction pattern.
 *
 * Never reads chat history, contacts, groups, or any message NightOwl
 * didn't itself send - only connection lifecycle + outbound sendMessage
 * are used. `logger` is pinned to an error-only pino instance so nothing
 * about the session (keys, messages, QR payloads) is ever written to logs
 * - see the Phase 6E spec's "credentials never written to logs" rule.
 */
import fs from "node:fs";
import pino from "pino";
import QRCode from "qrcode";
import {
  DisconnectReason,
  fetchLatestBaileysVersion,
  makeWASocket,
  useMultiFileAuthState,
} from "@whiskeysockets/baileys";

import { config } from "./config.js";

const logger = pino({ level: "error" });

export const Status = Object.freeze({
  DISABLED: "disabled",
  DISCONNECTED: "disconnected",
  AUTH_REQUIRED: "auth_required",
  CONNECTING: "connecting",
  CONNECTED: "connected",
  RECONNECTING: "reconnecting",
  ERROR: "error",
});

const state = {
  status: fs.existsSync(config.sessionDir) ? Status.DISCONNECTED : Status.DISCONNECTED,
  qrDataUrl: null,
  account: null, // e.g. "919876543210" - the DEDICATED sending account, never the recipient
  errorMessage: null,
  lastConnectedAt: null,
  reconnectAttempts: 0,
};

let sock = null;
let connecting = false;
let reconnectTimer = null;

function setState(patch) {
  Object.assign(state, patch);
}

export function getStatus() {
  return {
    status: state.status,
    qr: state.qrDataUrl,
    account: state.account,
    errorMessage: state.errorMessage,
    lastConnectedAt: state.lastConnectedAt,
  };
}

function clearReconnectTimer() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

async function scheduleReconnect() {
  if (!config.reconnectEnabled) {
    setState({ status: Status.ERROR, errorMessage: "Disconnected and automatic reconnect is disabled." });
    return;
  }
  if (state.reconnectAttempts >= config.maxReconnectAttempts) {
    setState({
      status: Status.ERROR,
      errorMessage: `Could not reconnect after ${config.maxReconnectAttempts} attempts - use Connect to retry manually.`,
    });
    return;
  }
  state.reconnectAttempts += 1;
  // Bounded exponential backoff, never a tight loop - see the Phase 6E
  // spec's WHATSAPP_RECONNECT_DELAY_SECONDS/WHATSAPP_MAX_RECONNECT_ATTEMPTS.
  const delayMs = config.reconnectDelaySeconds * 1000 * 2 ** (state.reconnectAttempts - 1);
  setState({ status: Status.RECONNECTING, errorMessage: null });
  clearReconnectTimer();
  reconnectTimer = setTimeout(() => {
    startSocket().catch((err) => setState({ status: Status.ERROR, errorMessage: String(err?.message || err) }));
  }, delayMs);
}

async function startSocket() {
  if (connecting) return;
  connecting = true;
  try {
    fs.mkdirSync(config.sessionDir, { recursive: true });
    const { state: authState, saveCreds } = await useMultiFileAuthState(config.sessionDir);
    const { version } = await fetchLatestBaileysVersion();

    setState({ status: Status.CONNECTING, errorMessage: null, qrDataUrl: null });

    sock = makeWASocket({
      auth: authState,
      version,
      logger,
      // This service sends notifications only - never a synced chat
      // history is needed, and skipping it keeps startup fast and avoids
      // pulling any personal-chat content into this process at all.
      syncFullHistory: false,
      markOnlineOnConnect: false,
    });

    sock.ev.on("creds.update", saveCreds);

    sock.ev.on("connection.update", async (update) => {
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        state.qrDataUrl = await QRCode.toDataURL(qr);
        setState({ status: Status.AUTH_REQUIRED });
      }

      if (connection === "open") {
        clearReconnectTimer();
        setState({
          status: Status.CONNECTED,
          qrDataUrl: null,
          account: sock?.user?.id ? sock.user.id.split(":")[0].split("@")[0] : null,
          errorMessage: null,
          lastConnectedAt: new Date().toISOString(),
          reconnectAttempts: 0,
        });
      }

      if (connection === "close") {
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const loggedOut = statusCode === DisconnectReason.loggedOut;
        sock = null;

        if (loggedOut) {
          // The dedicated account was logged out (or never linked) -
          // the stored session is no longer valid, so it's removed and a
          // fresh QR scan is required. Never silently retried, since
          // retrying a logged-out session can never succeed.
          fs.rmSync(config.sessionDir, { recursive: true, force: true });
          setState({
            status: Status.AUTH_REQUIRED,
            account: null,
            qrDataUrl: null,
            errorMessage: "The dedicated WhatsApp account was logged out - reconnect and scan again.",
          });
          clearReconnectTimer();
        } else {
          await scheduleReconnect();
        }
      }
    });
  } finally {
    connecting = false;
  }
}

export async function connect() {
  if (state.status === Status.CONNECTED || state.status === Status.CONNECTING) {
    return getStatus();
  }
  state.reconnectAttempts = 0;
  await startSocket();
  return getStatus();
}

export async function disconnect() {
  clearReconnectTimer();
  if (sock) {
    try {
      await sock.logout();
    } catch {
      // Already disconnected/unreachable - fall through to clearing local
      // state regardless, so "Disconnect" always leaves a clean slate.
    }
    sock = null;
  }
  fs.rmSync(config.sessionDir, { recursive: true, force: true });
  setState({
    status: Status.DISCONNECTED,
    qrDataUrl: null,
    account: null,
    errorMessage: null,
    reconnectAttempts: 0,
  });
  return getStatus();
}

export async function sendMessage(to, text) {
  if (state.status !== Status.CONNECTED || !sock) {
    const err = new Error("WhatsApp is not connected.");
    err.code = "NOT_CONNECTED";
    throw err;
  }
  // Defense-in-depth: this service independently refuses to send to any
  // number other than its own configured recipient, even though the
  // Python backend never asks it to (see app/whatsapp/notification_service.py).
  const digitsOnly = to.replace(/\D/g, "");
  if (!config.notificationNumber || digitsOnly !== config.notificationNumber) {
    const err = new Error("Refusing to send to a number other than the configured notification recipient.");
    err.code = "RECIPIENT_NOT_ALLOWED";
    throw err;
  }
  const jid = `${digitsOnly}@s.whatsapp.net`;
  const result = await sock.sendMessage(jid, { text });
  return { messageId: result?.key?.id || null };
}
