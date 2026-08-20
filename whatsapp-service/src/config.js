import path from "node:path";
import { fileURLToPath } from "node:url";

// Resolved relative to this file (whatsapp-service/src/config.js ->
// whatsapp-service/) so the default session path is correct regardless of
// the process's current working directory - same reasoning as the
// backend's BACKEND_DIR in app/core/config.py.
const SERVICE_DIR = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

function bool(value, fallback) {
  if (value === undefined || value === "") return fallback;
  return value === "true" || value === "1";
}

function int(value, fallback) {
  const parsed = Number.parseInt(value ?? "", 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export const config = {
  port: int(process.env.PORT, 3100),
  // Where Baileys' multi-file auth state (session credentials/keys) is
  // persisted on disk - NEVER committed to git (see repo .gitignore) and
  // never exposed through any HTTP response. Defaults to the same
  // backend/storage/ tree every other NightOwl local-session directory
  // (Gmail, ChatGPT browser) already lives under.
  sessionDir:
    process.env.WHATSAPP_SESSION_DIR ||
    path.resolve(SERVICE_DIR, "..", "backend", "storage", "whatsapp-session"),
  // The ONLY number this service will ever send a message to - a
  // defense-in-depth check independent of the Python backend's own
  // allowlist enforcement (see app/whatsapp/notification_service.py).
  // Digits only, no leading "+" (E.164 minus the plus sign).
  notificationNumber: (process.env.WHATSAPP_NOTIFICATION_NUMBER || "").replace(/\D/g, ""),
  // Optional shared-secret header this service requires on every request
  // (x-nightowl-token) - unset by default for simple local development,
  // since this service is bound to 127.0.0.1 and never exposed to the
  // network, but recommended if multiple local users share the machine.
  serviceToken: process.env.WHATSAPP_SERVICE_TOKEN || "",
  reconnectEnabled: bool(process.env.WHATSAPP_RECONNECT_ENABLED, true),
  reconnectDelaySeconds: int(process.env.WHATSAPP_RECONNECT_DELAY_SECONDS, 5),
  maxReconnectAttempts: int(process.env.WHATSAPP_MAX_RECONNECT_ATTEMPTS, 5),
};
