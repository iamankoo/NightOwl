import assert from "node:assert/strict";
import { after, before, test } from "node:test";

import { createServer } from "../src/server.js";

let baseUrl;
let server;

before(async () => {
  const app = createServer();
  await new Promise((resolve) => {
    server = app.listen(0, "127.0.0.1", resolve);
  });
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

after(() => {
  server.close();
});

test("GET /status returns a well-formed status payload with no WhatsApp connection attempted", async () => {
  const res = await fetch(`${baseUrl}/status`);
  const body = await res.json();

  assert.equal(res.status, 200);
  assert.equal(body.status, "disconnected");
  assert.equal(body.qr, null);
  assert.equal(body.account, null);
});

test("POST /send without a connection is rejected with NOT_CONNECTED, never fabricates success", async () => {
  const res = await fetch(`${baseUrl}/send`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ to: "919999999999", text: "hello" }),
  });
  const body = await res.json();

  assert.equal(res.status, 409);
  assert.equal(body.code, "NOT_CONNECTED");
});

test("POST /send requires both to and text", async () => {
  const res = await fetch(`${baseUrl}/send`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ to: "919999999999" }),
  });

  assert.equal(res.status, 400);
});

test("POST /status is not a route (status is read-only)", async () => {
  const res = await fetch(`${baseUrl}/status`, { method: "POST" });
  assert.equal(res.status, 404);
});
