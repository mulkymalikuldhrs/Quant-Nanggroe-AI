// @vitest-environment jsdom
/**
 * An undecidable decay must never render as a green KEEP.
 *
 * `/backtest/strategies` returns each strategy with a `walk_forward` blob
 * whose `decayed` field is TRI-STATE:
 *
 *   true      — it decayed
 *   false     — it did not decay (a comparison was actually possible)
 *   null      — decay was NOT DECIDABLE (no fold had a training reference,
 *               backtest.py:330). The backend additionally reports a
 *               `decayed_unknown` count precisely so the client can honour
 *               this third state (backtest.py:879).
 *
 * The mapper did:
 *
 *     const decayed = wf.decayed === true;
 *     verdict: validated ? (decayed ? "REJECT" : "KEEP") : "UNTESTED",
 *     gate:    validated ? (decayed ? "REJECT" : "PASS")  : "HOLD",
 *
 * `null === true` is false, so an undecidable decay became `false` and then a
 * green KEEP and a green PASS. Feeding the verifier's payload
 * `{validated:true, oos_sharpe:1.25, decayed:null, n_windows:3}` through the
 * real mapper returned `{"verdict":"KEEP","gate":"PASS"}`.
 *
 * That is the most actionable claim a strategy registry can make, asserted
 * about a comparison the data cannot support. walkforward/page.tsx:685 already
 * rendered the same null as an amber UNKNOWN badge, so the client contradicted
 * itself: one surface consumed the third state, the other discarded it.
 *
 * KEEP must mean "we checked and it held". PASS must mean "the gate was
 * evaluated and passed". Neither can be earned by an absent measurement.
 */

import { afterEach, describe, expect, it, vi } from "vitest";

// Deliberately NO vi.mock of "@/lib/api-client": the point of this file is to
// drive the REAL mapper. `apiRequest` goes through global `fetch`, so stubbing
// fetch exercises the production path end to end. Mocking the mapper itself
// would only prove the test agrees with its own reimplementation — which is
// exactly the gap that let this defect survive 420 tests.
import { backtestApi } from "@/lib/api-client";

/** The exact payload the adversarial verifier used. */
function row(decayed: boolean | null) {
  return {
    id: "s1",
    name: "ema-cross",
    description: "",
    category: "trend",
    asset_classes: [],
    timeframes: ["1h"],
    enabled: true,
    walk_forward: { validated: true, oos_sharpe: 1.25, decayed, n_windows: 3 },
  };
}

/** Answer `/backtest/strategies` with `payload`, then run the real mapper. */
async function map(overrides: Record<string, unknown> = {}) {
  const payload = [overrides.walk_forward
    ? { ...row(false), ...overrides }
    : row(null)];
  vi.stubGlobal("fetch", vi.fn(async () => ({
    ok: true,
    status: 200,
    json: async () => payload,
  })));
  const out = await backtestApi.getStrategies();
  return out[0].backtest!;
}

describe("decay is tri-state — an undecidable decay is not a KEEP", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("maps decayed:null to an explicit UNKNOWN, never KEEP", async () => {
    const bt = await map();

    // The defect returned "KEEP"/"PASS" for exactly this payload.
    expect(bt.verdict).not.toBe("KEEP");
    expect(bt.gate).not.toBe("PASS");
    expect(bt.verdict).toBe("UNKNOWN");
    expect(bt.gate).toBe("UNKNOWN");
  });

  it("still marks a derived UNKNOWN with the tilde marker", async () => {
    // The partial mitigation must survive: nothing here came from the backend,
    // so a reader needs to know the value was inferred client-side.
    const bt = await map();
    expect(bt.verdictDerived).toBe(true);
  });

  it("still keeps the real out-of-sample Sharpe on an undecidable row", async () => {
    // Decay being undecidable says nothing about the Sharpe. Dropping it
    // would trade one fabrication for another.
    const bt = await map();
    expect(bt.btc_sharpe).toBe(1.25);
  });

  // ── Controls: a fix that merely INVERTS the logic fails here. ──────────

  it("control: decayed:false is still a green KEEP and PASS", async () => {
    const bt = await map({ walk_forward: { validated: true, oos_sharpe: 1.25, decayed: false, n_windows: 3 } });

    expect(bt.verdict).toBe("KEEP");
    expect(bt.gate).toBe("PASS");
    expect(bt.verdict).not.toBe("UNKNOWN");
  });

  it("control: decayed:true is still a REJECT", async () => {
    const bt = await map({ walk_forward: { validated: true, oos_sharpe: 1.25, decayed: true, n_windows: 3 } });

    expect(bt.verdict).toBe("REJECT");
    expect(bt.gate).toBe("REJECT");
  });

  it("control: a genuine backend verdict overrides the derived one", async () => {
    // The mapper must still prefer what the backend actually said, and must
    // not claim it was derived. Without this, a fix could quietly start
    // overwriting authoritative backend verdicts with a guess.
    const bt = await map({
      walk_forward: { validated: true, oos_sharpe: 1.25, decayed: null, n_windows: 3 },
      backtest: { verdict: "KEEP", gate: "PASS" },
    });

    expect(bt.verdict).toBe("KEEP");
    expect(bt.verdictDerived).toBe(false);
  });

  it("control: an unvalidated strategy stays UNTESTED/HOLD regardless of decay", async () => {
    const bt = await map({ walk_forward: { validated: false, decayed: false } });

    expect(bt.verdict).toBe("UNTESTED");
    expect(bt.gate).toBe("HOLD");
  });

  it("control: a MISSING decayed key is also unknown, not KEEP", async () => {
    // `undefined` is a fourth spelling of "no verdict" and the old `=== true`
    // collapsed it identically to null.
    const bt = await map({ walk_forward: { validated: true, oos_sharpe: 1.25 } });

    expect(bt.verdict).not.toBe("KEEP");
    expect(bt.gate).not.toBe("PASS");
  });
});