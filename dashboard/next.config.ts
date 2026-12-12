import type { NextConfig } from "next";
import path from "path";

// Routing lives in src/proxy.ts: it rewrites `/api/*` to FastAPI while leaving
// local-probe handlers (`/api/qna-status`, …) executable. Keeping the rewrite
// there avoids a config/middleware ordering trap where a `beforeFiles` entry
// silently bypasses the handler that reports kill-switch state.
const nextConfig: NextConfig = {
  turbopack: {
    root: path.resolve(__dirname),
  },
  reactStrictMode: true,
  // This host exhausts its paging file during `next build`; the default worker
  // fan-out is what triggers 0xc0000142 (STATUS_DLL_INIT_FAILED). 2 workers
  // builds slower but completes. Raise this once the host has more headroom.
  experimental: {
    cpus: 2,
    workerThreads: false,
  },
  // Next 16 blocks loopback dev resources from any host it does not consider
  // same-origin, so serving on 127.0.0.1 blocked /_next/hmr and the Geist
  // font: the page rendered server-side and then never hydrated, leaving a
  // permanent spinner. Every internal URL in this repo uses 127.0.0.1, so the
  // address an operator is most likely to type is the one that was broken.
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  // The console renders account, risk, and halt state. It must not be framed
  // by another origin, and its responses must not be sniffed into another
  // type. These are app-wide; the proxy adds auth, not headers.
  async redirects() {
    // Settings were consolidated into /config. A config-level redirect keeps
    // old bookmarks working without a second page that the nav test would
    // then have to justify.
    return [{ source: "/settings", destination: "/config", permanent: true }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
    ];
  },
};

export default nextConfig;
