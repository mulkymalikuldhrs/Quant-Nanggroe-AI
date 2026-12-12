import { NextRequest, NextResponse } from "next/server";

// Same shape as every other dashboard proxy: the backend URL stays
// server-side; the browser only ever talks to this Next route. The backend
// answers 200 even when there is no record, so the status is passed through
// unchanged and the page decides how to render an unknown. The caller's
// credential is forwarded as-is; the backend AuthMiddleware decides validity.
const BACKEND = process.env.QNA_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function GET(request: NextRequest) {
  const url = new URL(request.url);
  const target = `${BACKEND}/api/readiness${url.search}`;
  try {
    const r = await fetch(target, {
      headers: request.headers.has("authorization")
        ? { Authorization: request.headers.get("authorization") as string }
        : {},
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    const data = await r.json().catch(() => ({}));
    return NextResponse.json(data, { status: r.status });
  } catch (e) {
    // The backend being unreachable is NOT "no findings". Keep the contract's
    // vocabulary so the page renders an explicit unknown instead of an empty
    // table that reads as a clean bill of health.
    return NextResponse.json(
      {
        state: "insufficient_data",
        score: 0,
        max_score: 0,
        verdict: "CAPITAL: NO-GO",
        components: [],
        proxy_error: e instanceof Error ? e.message : "unknown",
      },
      { status: 502 },
    );
  }
}