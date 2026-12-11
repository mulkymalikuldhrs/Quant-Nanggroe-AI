import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Single server-side gateway for the dashboard.
 *
 * 1. `/api/*` (except the local-probe handlers) is rewritten to FastAPI. This
 *    replaces the old per-route proxies that each injected a server-held admin
 *    key, which granted ADMIN to any browser that could reach the dashboard.
 * 2. A caller credential is optional and comes only from the browser
 *    (`X-QNA-Api-Key` or a caller-supplied `Authorization`). The backend
 *    AuthMiddleware is the sole authority on whether it is valid.
 * 3. A small set of routes read local state rather than the backend
 *    (`qna-status` reports kill-switch/guard state, plus static market probes).
 *    Those must execute as Next route handlers, so they are not rewritten.
 */
const BACKEND = process.env.QNA_API_URL || "http://127.0.0.1:8000";
const CLIENT_KEY_HEADER = "x-qna-api-key";

const LOCAL_PATHS: Record<string, true> = {
  "/api/qna-status": true,
  "/api/candle-monitor": true,
  "/api/crypto-pulse": true,
  "/api/econcalendar": true,
  "/api/macro-pulse": true,
  "/api/news-scan": true,
  "/api/notifications": true,
  "/api/readiness": true,
  "/api/logs": true,
  "/api/logs/export": true,
};

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (pathname === "/health") {
    return NextResponse.rewrite(new URL(`${BACKEND}${pathname}${search}`), {
      request: { headers: forwardedHeaders(request) },
    });
  }
  if (LOCAL_PATHS[pathname.replace(/\/+$/, "")]) {
    return NextResponse.next({ request: { headers: forwardedHeaders(request) } });
  }
  return NextResponse.rewrite(new URL(`${BACKEND}${pathname}${search}`), {
    request: { headers: forwardedHeaders(request) },
  });
}

function forwardedHeaders(request: NextRequest): Headers {
  const headers = new Headers(request.headers);
  const key = headers.get(CLIENT_KEY_HEADER);
  headers.delete(CLIENT_KEY_HEADER);
  if (key) headers.set("Authorization", `ApiKey ${key}`);
  // A caller-supplied Authorization is passed through untouched.
  return headers;
}

export const config = {
  // /openapi.json is the read-only route inventory the API explorer renders.
  // It reveals no secret: every path and schema is already public to any
  // caller, and execution still goes through backend auth.
  matcher: ["/api/:path*", "/health", "/openapi.json"],
};
