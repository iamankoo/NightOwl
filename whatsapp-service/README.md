# NightOwl WhatsApp service

A small local Node.js process that drives [Baileys](https://github.com/WhiskeySockets/Baileys)
(a WhatsApp Web protocol client) for exactly one purpose: sending
NightOwl's "application submitted" notifications from a **dedicated**
WhatsApp account you control. It is never the candidate's personal
WhatsApp account, never reads chats/contacts/groups, and never sends
anything except what NightOwl's backend explicitly asks it to send to the
one configured recipient.

The FastAPI backend never embeds a Node runtime itself - it talks to this
process over a small local HTTP API (see `src/server.js`), the same way
it talks to the local MySQL server: a separate process, a narrow
interface.

## Why a dedicated second WhatsApp number

WhatsApp Web (and Baileys) only ever links to ONE WhatsApp account at a
time. Using your own personal number here would mean NightOwl's session
lives inside your everyday WhatsApp - not something this project does.
Get a second SIM (or a WhatsApp-compatible number) you don't mind using
purely as a "bot" account, exactly like the reference ShreeJee WhatsApp
bot concept this phase is modeled on.

## Setup

```bash
cd whatsapp-service
npm install
cp .env.example .env   # then edit WHATSAPP_NOTIFICATION_NUMBER
npm start
```

The service listens on `http://127.0.0.1:3100` only - never on `0.0.0.0`,
never reachable from outside this machine.

## First-time authentication (QR scan)

1. With the service running, ask the NightOwl backend to connect
   (`POST /api/whatsapp/connect`, or click **Connect WhatsApp** on the
   `/whatsapp` dashboard).
2. `GET /status` (or the dashboard) will show `status: "auth_required"`
   with a `qr` field - a `data:image/png;base64,...` image.
3. Open WhatsApp on the **dedicated** phone/number -> Settings -> Linked
   Devices -> Link a Device -> scan that QR code.
4. Status becomes `"connected"`. This only needs to happen once - see
   "Session persistence" below.

Nothing about this step is automated: solving the QR link is a real,
human WhatsApp login on the dedicated account, exactly like linking
WhatsApp Web in a browser. NightOwl never attempts OTP interception,
phone-verification bypass, or CAPTCHA bypass here.

## Session persistence

Baileys' own multi-file auth state (keys/credentials, NOT a password) is
written to `WHATSAPP_SESSION_DIR` (default:
`backend/storage/whatsapp-session/`, alongside NightOwl's other local
session directories for Gmail/ChatGPT). Restarting this service (or all
of NightOwl) reuses that session automatically - no QR scan is needed
again unless the account is explicitly logged out (via **Disconnect**) or
Baileys itself reports the session as logged out (e.g. removed from
Linked Devices on the phone), in which case status becomes
`"auth_required"` again.

**This directory is never committed to git** - see the repo's
`.gitignore` (`storage/`, plus an explicit `whatsapp-service/storage/` /
`whatsapp-session/` entry). Treat it like a password: if you ever need to
share a machine/repo, delete or exclude it.

## API

All endpoints are local-only (bind `127.0.0.1`) and, if
`WHATSAPP_SERVICE_TOKEN` is set, require an `x-nightowl-token` header
matching it.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/status` | `{status, qr, account, errorMessage, lastConnectedAt}` |
| POST | `/connect` | Idempotent - starts (or reports) a connection attempt |
| POST | `/disconnect` | Full logout - clears the local session |
| POST | `/send` | `{to, text}` - `to` MUST equal `WHATSAPP_NOTIFICATION_NUMBER` (digits only, no "+") or this returns 403 `RECIPIENT_NOT_ALLOWED` |

`status` is one of `disconnected` \| `auth_required` \| `connecting` \|
`connected` \| `reconnecting` \| `error`. The backend's own
`WhatsAppConnectionStatus` adds a sixth value, `disabled`, for when
`WHATSAPP_ENABLED=false` - that value never comes from this service.

## Reconnection

A network drop (not a real logout) triggers a bounded exponential-backoff
reconnect (`WHATSAPP_RECONNECT_DELAY_SECONDS`,
`WHATSAPP_MAX_RECONNECT_ATTEMPTS`) - never a tight retry loop, and never
indefinite. If the account is genuinely logged out (removed from Linked
Devices, or an expired session), the local session is cleared and status
becomes `auth_required` - reconnect is never attempted for that case,
since it can never succeed without a fresh scan.

## Privacy / scope

This service exposes exactly four operations: connect, disconnect,
status, send-one-message-to-one-configured-number. It does not implement
(and never will, for this phase): reading chat history, contact sync,
group monitoring, status/story monitoring, or any inbound message
handling at all - Baileys' history-sync is explicitly disabled
(`syncFullHistory: false`) and no message-received handler is registered.

## Testing

```bash
npm test
```

Runs Node's built-in test runner (`node --test`) against `config.js`
normalization and `server.js` request validation - never against a real
WhatsApp connection (there is no automated test that scans a QR code or
sends a real message).
