/**
 * Tiny local HTTP API in front of whatsappClient.js - bound to 127.0.0.1
 * only (see index.js), never exposed to the network. This is the whole
 * service boundary the Python backend's LocalWhatsAppServiceProvider talks
 * to (see backend/app/whatsapp/local_service_provider.py) - a thin REST
 * client on the Python side, mirroring GoogleGmailProvider's pattern of
 * "Python owns nothing about the underlying protocol, just calls a narrow
 * interface".
 */
import express from "express";

import { config } from "./config.js";
import { connect, disconnect, getStatus, sendMessage } from "./whatsappClient.js";

export function createServer() {
  const app = express();
  app.use(express.json());

  if (config.serviceToken) {
    app.use((req, res, next) => {
      if (req.get("x-nightowl-token") !== config.serviceToken) {
        res.status(401).json({ error: "Missing or invalid service token." });
        return;
      }
      next();
    });
  }

  app.get("/status", (req, res) => {
    res.json(getStatus());
  });

  app.post("/connect", async (req, res) => {
    try {
      res.json(await connect());
    } catch (err) {
      res.status(500).json({ error: String(err?.message || err) });
    }
  });

  app.post("/disconnect", async (req, res) => {
    try {
      res.json(await disconnect());
    } catch (err) {
      res.status(500).json({ error: String(err?.message || err) });
    }
  });

  app.post("/send", async (req, res) => {
    const { to, text } = req.body || {};
    if (typeof to !== "string" || typeof text !== "string" || !to.trim() || !text.trim()) {
      res.status(400).json({ error: "Both 'to' and 'text' are required." });
      return;
    }
    try {
      const result = await sendMessage(to, text);
      res.json(result);
    } catch (err) {
      if (err.code === "NOT_CONNECTED") {
        res.status(409).json({ error: err.message, code: err.code });
        return;
      }
      if (err.code === "RECIPIENT_NOT_ALLOWED") {
        res.status(403).json({ error: err.message, code: err.code });
        return;
      }
      res.status(502).json({ error: String(err?.message || err) });
    }
  });

  return app;
}
