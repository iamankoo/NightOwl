import assert from "node:assert/strict";
import { test } from "node:test";

process.env.WHATSAPP_NOTIFICATION_NUMBER = "+91 99999-99999";
const { config } = await import("../src/config.js");

test("notificationNumber is normalized to digits only", () => {
  assert.equal(config.notificationNumber, "919999999999");
});

test("reconnect settings have sensible bounded defaults", () => {
  assert.equal(config.reconnectEnabled, true);
  assert.ok(config.reconnectDelaySeconds > 0);
  assert.ok(config.maxReconnectAttempts > 0 && config.maxReconnectAttempts < 100);
});
