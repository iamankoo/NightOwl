import { config } from "./config.js";
import { createServer } from "./server.js";

const app = createServer();

// 127.0.0.1 only - this service is never meant to be reachable from
// outside the machine it runs on (see the Phase 6E spec's "clean service
// boundary" requirement).
app.listen(config.port, "127.0.0.1", () => {
  // eslint-disable-next-line no-console
  console.log(`NightOwl WhatsApp service listening on http://127.0.0.1:${config.port}`);
});
