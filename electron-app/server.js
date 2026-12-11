// Read-only legazy view proxy.
//
// This file used to answer /api/status, /api/pnl, /api/risk, /api/lers with
// hard-coded numbers and /api/trade with a fabricated "executed" order id.
// None of it was measured, and the trade route implied an execution path that
// did not exist. It also spawned `qna.py daemon` on listen, so merely opening
// this view started the trading loop.
//
// Truthfulness beats convenience: GET/HEAD are forwarded unchanged to the
// canonical backend and everything else is refused. A 404 here means the
// backend has no such route — that is the real compatibility state of this
// legacy renderer, not something to paper over with defaults.
const http = require("http");
const path = require("path");
const express = require("express");

const app = express();
const API = new URL(process.env.QNA_API_URL || "http://127.0.0.1:8000");
const PORT = Number(process.env.QNA_ELECTRON_PORT || 3000);

app.disable("x-powered-by");

// No writes may originate from this surface. Orders, permission changes and
// kill-switch actions go through the sanctioned gateway, never an Electron
// view. 405 is explicit so a caller cannot mistake a proxy failure for success.
app.use((req, res, next) => {
  if (req.method !== "GET" && req.method !== "HEAD") {
    return res.status(405).json({
      error: "read_only_surface",
      detail: "The Electron view proxies reads only. Use the canonical QNA API/gateway for actions.",
    });
  }
  next();
});

app.use("/api", (req, res) => {
  const upstream = http.request(
    {
      hostname: API.hostname,
      port: API.port || 80,
      path: req.originalUrl,
      method: req.method,
      headers: { ...req.headers, host: API.host },
      timeout: 5000,
    },
    (upstreamRes) => {
      res.writeHead(upstreamRes.statusCode || 502, upstreamRes.headers);
      upstreamRes.pipe(res);
    }
  );
  upstream.on("timeout", () => upstream.destroy(new Error("upstream timeout")));
  upstream.on("error", (err) => {
    if (res.headersSent) return res.end();
    res.status(502).json({ error: "backend_unreachable", detail: err.message, api: API.origin });
  });
  req.pipe(upstream);
});

app.use(express.static(path.join(__dirname, "..")));

app.listen(PORT, "127.0.0.1", () => {
  console.log(`QNA read-only view on http://127.0.0.1:${PORT} -> ${API.origin}`);
});
