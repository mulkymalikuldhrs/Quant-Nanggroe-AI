import { NextResponse } from "next/server";

interface FFRow {
  date?: string;
  time?: string;
  country?: string;
  impact?: string;
  title?: string;
  forecast?: string;
  previous?: string;
}

export async function GET() {
  try {
    // FF calendar blocks default fetch UA — pretend to be a browser or get an
    // empty body that parses as raw HTML.
    const res = await fetch("https://nfs.faireconomy.media/ff_calendar_thisweek.json", {
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
      headers: {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        Accept: "application/json",
      },
    });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const rows = (await res.json()) as FFRow[];
    if (!Array.isArray(rows)) throw new Error("malformed upstream payload");
    const data = rows.map((r) => ({
      date: typeof r.date === "string" ? r.date : undefined,
      time: typeof r.time === "string" ? r.time : undefined,
      currency: typeof r.country === "string" ? r.country : undefined,
      impact: typeof r.impact === "string" ? r.impact : undefined,
      event: typeof r.title === "string" ? r.title : undefined,
      forecast: typeof r.forecast === "string" ? r.forecast : undefined,
      previous: typeof r.previous === "string" ? r.previous : undefined,
    }));
    return NextResponse.json({ data }, { status: 200 });
  } catch (e: unknown) {
    return NextResponse.json(
      { data: null, error: [e instanceof Error ? e.message : "fetch failed"] },
      { status: 502 },
    );
  }
}
