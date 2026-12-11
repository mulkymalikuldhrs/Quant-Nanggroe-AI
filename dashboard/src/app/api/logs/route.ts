import { NextResponse } from "next/server";
import { LogCategoryError } from "@/lib/categorized-logger";
import { writeCategorizedLog } from "@/lib/categorized-logger.server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

interface LogBody {
  category?: unknown;
  status?: unknown;
  event?: unknown;
  fields?: unknown;
}

const BACKEND = process.env.QNA_API_URL || "http://127.0.0.1:8000";

/**
 * Reads come from FastAPI so the UI and the Telegram bridge share one
 * definition of "recent logs". Writes stay local: the browser event sink
 * validates and redacts on this server before touching disk.
 */
export async function GET(request: Request) {
  const incoming = new URL(request.url);
  const target = new URL("/api/logs", BACKEND);
  target.search = incoming.search;
  const headers = new Headers();
  const apiKey = request.headers.get("x-qna-api-key");
  const authorization = request.headers.get("authorization");
  if (authorization) headers.set("authorization", authorization);
  else if (apiKey) headers.set("authorization", `ApiKey ${apiKey}`);
  try {
    const upstream = await fetch(target, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        "content-type":
          upstream.headers.get("content-type") || "application/json",
        "cache-control": "no-store",
      },
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return NextResponse.json(
      { error: `log backend unavailable: ${message}`, lines: [] },
      { status: 502 },
    );
  }
}


export async function POST(request: Request) {
  let body: LogBody;
  try {
    body = (await request.json()) as LogBody;
  } catch {
    return NextResponse.json({ error: "invalid JSON" }, { status: 400 });
  }
  if (
    typeof body.category !== "string" ||
    typeof body.status !== "string" ||
    typeof body.event !== "string"
  ) {
    return NextResponse.json(
      { error: "category, status, and event are required strings" },
      { status: 400 },
    );
  }
  const fields =
    body.fields && typeof body.fields === "object" && !Array.isArray(body.fields)
      ? (body.fields as Record<string, unknown>)
      : {};
  try {
    const file = await writeCategorizedLog({
      category: body.category,
      status: body.status,
      event: body.event,
      fields,
    });
    return NextResponse.json({ ok: true, file });
  } catch (error) {
    if (error instanceof LogCategoryError) {
      return NextResponse.json({ error: error.message }, { status: 400 });
    }
    return NextResponse.json({ error: "log write failed" }, { status: 500 });
  }
}
