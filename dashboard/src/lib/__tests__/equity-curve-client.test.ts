import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { portfolioApi } from "../api-client";

// The page test mocks `@/lib/api-client`, so it proves the page renders the
// disclosure but proves NOTHING about the client actually reading
// `unresolved_exits` off the response. Mutation proving caught exactly that:
// hardcoding `unresolvedExits: 0` in the client, and deleting the mapping
// entirely, both left all four page tests green.
//
// These test the real boundary, mocking global fetch the way the sibling
// `api-client.test.ts` does.

// Field-for-field from routes/portfolio.py::equity_curve.
function curveBody(over: Record<string, unknown> = {}) {
  return {
    points: [],
    total_pnl: 0,
    total_trades: 0,
    unresolved_exits: 364,
    journal: "qna_trade_journal.db",
    journal_missing: false,
    ...over,
  };
}

beforeEach(() => {
  vi.spyOn(globalThis, "fetch").mockImplementation(
    () => Promise.resolve(new Response()),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
});

function respondWith(body: unknown) {
  vi.mocked(fetch).mockResolvedValueOnce({
    ok: true,
    status: 200,
    json: () => Promise.resolve(body),
    statusText: "OK",
  } as Response);
}

describe("getEquityCurve maps the broker-omission count", () => {
  it("reads unresolved_exits off the response", async () => {
    respondWith(curveBody());
    expect((await portfolioApi.getEquityCurve()).unresolvedExits).toBe(364);
  });

  it("reads the camelCase spelling too", async () => {
    respondWith({ points: [], unresolvedExits: 7, journalMissing: false });
    expect((await portfolioApi.getEquityCurve()).unresolvedExits).toBe(7);
  });

  it("maps a genuinely zero count to 0, not to null", async () => {
    // 0 is a measurement: the broker reported every exit. Collapsing it to
    // null would make a complete book indistinguishable from a missing one.
    respondWith(curveBody({ unresolved_exits: 0 }));
    expect((await portfolioApi.getEquityCurve()).unresolvedExits).toBe(0);
  });

  it("maps the backend's explicit null to null so the page renders no number", async () => {
    // routes/portfolio.py:561 returns unresolved_exits: null when the journal
    // is missing -- a different fact from zero.
    respondWith(curveBody({ unresolved_exits: null, journal_missing: true }));
    const r = await portfolioApi.getEquityCurve();
    expect(r.unresolvedExits).toBeNull();
    expect(r.journalMissing).toBe(true);
  });

  it("surfaces journal_missing", async () => {
    respondWith(curveBody({ unresolved_exits: 12, journal_missing: true }));
    expect((await portfolioApi.getEquityCurve()).journalMissing).toBe(true);
  });

  it("requests the equity-curve endpoint", async () => {
    respondWith(curveBody());
    await portfolioApi.getEquityCurve();
    expect(vi.mocked(fetch).mock.calls[0][0]).toContain("/api/portfolio/equity-curve");
  });
});
