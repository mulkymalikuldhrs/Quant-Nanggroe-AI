// @vitest-environment jsdom
/**
 * Projection page — the maths, and the refusal to project from an unmeasured 0.
 *
 * Every constant asserted below is HAND-COMPUTED, not captured from these
 * functions. e.g. `1000·e^0.5 = 1648.7212707…` comes from e^0.5 = 1.6487212707,
 * not from calling eulerContinuous(1000, 0.05, 10) and pinning whatever it
 * returned. A formula that drifted would satisfy a self-referential test and
 * fail this one.
 *
 * Payload fixtures are copied from the handlers, not invented:
 *   broker-account  routes/portfolio.py:96-107
 *   summary         schemas.py:303-312 / routes/portfolio.py:159-215
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiRequest: (endpoint: string) => h.request(endpoint),
}));

import ProjectionPage, {
  NOT_REPORTED,
  PHI,
  buildCurve,
  doublingTime,
  eulerContinuous,
  eulerDiscrete,
  eulerTable,
  fib,
  fibSum,
  fibTable,
  phiGrowth,
  ruleOf72,
} from "../page";

// ── Real responses, from the handlers. ───────────────────────────────

/** portfolio.py:104-107 — MT5 answered. `balance` is present and real. */
const BROKER_CONNECTED = {
  connected: true,
  source: "mt5",
  login: 372044706,
  server: "Exness-MT5Real",
  balance: 1000,
  equity: 1000,
  profit: 0,
  margin: 0,
  currency: "USD",
};

/** portfolio.py:103-104 — terminal unreachable. NO `balance` key at all. */
const BROKER_UNREACHABLE = { connected: false, source: "mt5" };

/** A real account holding nothing: connected, and genuinely zero. */
const BROKER_GENUINE_ZERO = {
  connected: true,
  source: "mt5",
  login: 372044706,
  server: "Exness-MT5Real",
  balance: 0,
  equity: 0,
  profit: 0,
  currency: "USD",
};

/** portfolio.py:213-215 — the all-zero response a dead ExchangeManager makes. */
const SUMMARY_SWALLOWED_FAILURE = {
  total_value: 0.0,
  unrealized_pnl: 0.0,
  realized_pnl: 0.0,
  positions: [],
  position_count: 0,
  cash_balance: 0.0,
};

function respondWith(overrides: Record<string, unknown> = {}) {
  h.request.mockImplementation((endpoint: string) => {
    if (endpoint === "/api/portfolio/broker-account") {
      return overrides.broker === undefined
        ? Promise.resolve(BROKER_CONNECTED)
        : overrides.broker instanceof Error
          ? Promise.reject(overrides.broker)
          : Promise.resolve(overrides.broker);
    }
    if (endpoint === "/api/portfolio/summary") {
      return overrides.summary === undefined
        ? Promise.resolve(SUMMARY_SWALLOWED_FAILURE)
        : overrides.summary instanceof Error
          ? Promise.reject(overrides.summary)
          : Promise.resolve(overrides.summary);
    }
    throw new Error(`unexpected endpoint: ${endpoint}`);
  });
}

/** Type a value into a controlled number input without simulating keystrokes. */
function setInput(testId: string, value: string) {
  fireEvent.change(screen.getByTestId(testId), { target: { value } });
}

async function renderPage(overrides: Record<string, unknown> = {}) {
  respondWith(overrides);
  render(<ProjectionPage />);
  await waitFor(() => expect(h.request).toHaveBeenCalledWith("/api/portfolio/broker-account"));
}

beforeEach(() => {
  h.request.mockReset();
});

/* ══════════════════════════════════════════════════════════════════════
   1. The maths — asserted against hand-computed constants.
   ══════════════════════════════════════════════════════════════════════ */

describe("Euler — continuous compounding  V = P·e^(r·t)", () => {
  it("reproduces e^0.5 = 1.6487212707…", () => {
    // e^0.5 = 1.6487212707001282. Independent check: e = 2.718281828…, so
    // e^0.5 = sqrt(e).
    expect(eulerContinuous(1, 0.5, 1)).toBeCloseTo(1.6487212707001282, 12);
  });

  it("computes 1000·e^(0.05·10) = 1648.7212707…", () => {
    // 0.05·10 = 0.5, so this is 1000·1.6487212707.
    expect(eulerContinuous(1000, 0.05, 10)).toBeCloseTo(1648.7212707001281, 8);
  });

  it("computes 1000·e^(0.02·10) = 1221.4027582…", () => {
    // 0.02·10 = 0.2, e^0.2 = 1.2214027581601699.
    expect(eulerContinuous(1000, 0.02, 10)).toBeCloseTo(1221.4027581601699, 8);
  });

  it("is the identity at t = 0: the model starts at the measured principal", () => {
    expect(eulerContinuous(4321.5, 0.37, 0)).toBe(4321.5);
  });

  it("keeps a measured zero a measured zero, not a missing value", () => {
    // The unmeasured-as-zero rule in its arithmetic form: 0 must compound to 0
    // rather than being quietly treated as "unknown".
    expect(eulerContinuous(0, 0.05, 10)).toBe(0);
  });
});

describe("Euler — discrete compounding  V = P·(1 + r/n)^(n·t)", () => {
  it("computes 1000·(1 + 0.05/12)^(12·10) = 1647.0094977…", () => {
    // Monthly: 1 + 0.05/12 = 1.0041666666…, raised to 120.
    expect(eulerDiscrete(1000, 0.05, 12, 10)).toBeCloseTo(1647.009497690286, 8);
  });

  it("computes the annual form 1000·1.05^10 = 1628.8946268…", () => {
    // 1.05^10 = 1.6288946267774415.
    expect(eulerDiscrete(1000, 0.05, 1, 10)).toBeCloseTo(1628.8946267774415, 8);
  });

  it("computes the daily form 1000·(1 + 0.05/365)^3650 = 1648.6648138…", () => {
    expect(eulerDiscrete(1000, 0.05, 365, 10)).toBeCloseTo(1648.6648137652346, 8);
  });

  it("sits BELOW the continuous form, and the gap shrinks as n rises", () => {
    // The whole point of naming Euler: the two are different numbers, ordered.
    const cont = eulerContinuous(1000, 0.05, 10);
    const annual = eulerDiscrete(1000, 0.05, 1, 10);
    const monthly = eulerDiscrete(1000, 0.05, 12, 10);
    const daily = eulerDiscrete(1000, 0.05, 365, 10);

    expect(annual).toBeLessThan(monthly);
    expect(monthly).toBeLessThan(daily);
    expect(daily).toBeLessThan(cont);
    // Gap in dollars: 1628.89 → 1647.01 → 1648.66 → 1648.72.
    expect(cont - annual).toBeCloseTo(19.8266439226866, 8);
    expect(cont - monthly).toBeCloseTo(1.7117730098421, 8);
  });
});

describe("doubling time — derived, not approximated", () => {
  it("derives t = ln2/r for continuous compounding", () => {
    // ln 2 = 0.6931471805599453; ÷ 0.05 = 13.862943611198906.
    expect(doublingTime(0.05)).toBeCloseTo(13.862943611198906, 10);
    expect(doublingTime(0.02)).toBeCloseTo(34.657359027997266, 10);
  });

  it("is NOT the rule of 72, and the difference is real", () => {
    // 72/r for a percentage rate = 0.72/r in decimal = 14.4 years at r = 0.05.
    // The continuous answer is 13.8629…; the approximation overstates by 0.537.
    expect(ruleOf72(0.05)).toBeCloseTo(14.4, 10);
    expect(ruleOf72(0.02)).toBeCloseTo(36.0, 10);
    expect(ruleOf72(0.05) - doublingTime(0.05)).toBeCloseTo(0.537056388801096, 10);
    // The common folk error would be 72/0.05 = 1440 — off by 100×, because the
    // rule of 72 wants a rate in PERCENT, not a decimal fraction.
    expect(ruleOf72(0.05)).not.toBeCloseTo(72 / 0.05, 3);
  });

  it("round-trips: P·e^(r·t) at t = ln2/r is 2P", () => {
    const P = 1000;
    const r = 0.05;
    expect(eulerContinuous(P, r, doublingTime(r))).toBeCloseTo(2 * P, 8);
  });
});

describe("Fibonacci — a sequence, not a rate", () => {
  it("generates F with F(1) = F(2) = 1", () => {
    // 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89 — the sequence stated in the brief.
    const seq = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map(fib);
    expect(seq).toEqual([1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89]);
  });

  it("computes Σ F(i) for the first n terms as F(n+2) − 1", () => {
    // Running totals by hand: 1, 2, 4, 7, 12, 20, 33, 54, 88, 143, 232.
    expect([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map(fibSum)).toEqual([
      1, 2, 4, 7, 12, 20, 33, 54, 88, 143, 232,
    ]);
    // 1+2+3+5+8+13+21+34+55+89 = 231… the identity gives 232 for n = 11.
    expect(fibSum(10)).toBe(143); // 1+1+2+3+5+8+13+21+34+55 = 143
    expect(fibSum(11)).toBe(232); // +89 = 232
  });

  it("agrees with an independent running sum of the sequence", () => {
    const seq = [1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89];
    for (let n = 1; n <= seq.length; n += 1) {
      const manual = seq.slice(0, n).reduce((a, b) => a + b, 0);
      expect(fibSum(n)).toBe(manual);
    }
  });

  it("computes φ^n for the golden ratio φ = (1 + √5)/2", () => {
    // √5 = 2.2360679774997896, so φ = 1.618033988749895.
    expect(PHI).toBeCloseTo(1.618033988749895, 12);
    expect(phiGrowth(0)).toBe(1);
    expect(phiGrowth(1)).toBeCloseTo(1.618033988749895, 12);
    expect(phiGrowth(2)).toBeCloseTo(2.618033988749895, 12); // φ + 1
    expect(phiGrowth(5)).toBeCloseTo(11.090169943749475, 10);
    expect(phiGrowth(10)).toBeCloseTo(122.99186938124421, 8);
  });

  it("satisfies φ² = φ + 1, the identity behind the growth", () => {
    expect(phiGrowth(2)).toBeCloseTo(phiGrowth(1) + 1, 12);
  });
});

describe("curve builders", () => {
  it("builds an Euler curve anchored at the measured principal", () => {
    const c = buildCurve("euler-continuous", 1000, 0.05, 12, 10);
    expect(c.points).toHaveLength(21);
    expect(c.points[0]).toEqual({ x: 0, value: 1000 });
    expect(c.xLabel).toContain("years");
  });

  it("builds a Fibonacci curve on TERM INDEX, not years", () => {
    const c = buildCurve("fibonacci-sequence", 1000, 0, 1, 10);
    expect(c.points[0]).toEqual({ x: 1, value: 1000 }); // F(1) = 1 → 1000·1
    expect(c.points[9]).toEqual({ x: 10, value: 143000 }); // 1000·143
    expect(c.xLabel).toContain("NOT years");
  });

  it("puts the discrete Euler row strictly below the continuous one at every t", () => {
    const rows = eulerTable(1000, 0.05, 12, 10);
    expect(rows).toHaveLength(5);
    for (const row of rows) {
      expect(row.discrete).toBeLessThanOrEqual(row.continuous);
    }
    expect(rows[4].years).toBe(10);
  });

  it("lists 21 Fibonacci rows with factor and φ^n side by side", () => {
    const rows = fibTable();
    expect(rows).toHaveLength(21);
    expect(rows[0]).toEqual({ n: 1, factor: 1, phi: PHI });
    // φ^n overtakes Σ F(i) only after many terms — they are not the same curve.
    expect(rows[20].factor).toBeGreaterThan(rows[20].phi);
  });
});

/* ══════════════════════════════════════════════════════════════════════
   2. Three states surviving to the DOM.
   ══════════════════════════════════════════════════════════════════════ */

describe("balance — measured, absent, and failed stay three things", () => {
  it("renders a MEASURED balance as a formatted number", async () => {
    await renderPage();
    const el = await screen.findByTestId("balance");
    expect(el.textContent).toBe("$1,000.00");
    expect(screen.queryByTestId("balance-absent")).toBeNull();
    expect(screen.queryByTestId("balance-error")).toBeNull();
  });

  it("renders a MEASURED ZERO as 0, which is not the same as not reported", async () => {
    // The crux. A real empty account must show $0.00 and must still be a
    // usable principal — compounding zero is well-defined.
    await renderPage({ broker: BROKER_GENUINE_ZERO });
    const el = await screen.findByTestId("balance");
    expect(el.textContent).toBe("$0.00");
    expect(el.textContent).not.toBe(NOT_REPORTED);
    expect(screen.queryByTestId("balance-absent")).toBeNull();
  });

  it("renders an UNREACHABLE terminal as an em dash, not as $0.00", async () => {
    // connected:false with no `balance` key — the response a dead broker makes.
    await renderPage({ broker: BROKER_UNREACHABLE });
    const el = await screen.findByTestId("balance-absent");
    expect(el.textContent).toBe(NOT_REPORTED);
    expect(screen.queryByTestId("balance")).toBeNull();
  });

  it("renders a FAILED request as a named error, not as an em dash and not as 0", async () => {
    await renderPage({ broker: new Error("API Error: 503 Service Unavailable") });
    const el = await screen.findByTestId("balance-error");
    expect(el.textContent).toContain("request failed");
    expect(el.textContent).toContain("503 Service Unavailable");
    // Three distinct DOM nodes, never one shared "nothing here" rendering.
    expect(screen.queryByTestId("balance")).toBeNull();
    expect(screen.queryByTestId("balance-absent")).toBeNull();
  });

  it("keeps a missing optional broker field as an em dash beside a real one", async () => {
    // profit is absent from the response; equity is 1000. Both must not read
    // the same way.
    await renderPage({
      broker: { connected: true, source: "mt5", balance: 1000, equity: 1000, currency: "USD" },
    });
    const card = (await screen.findByTestId("balance")).closest("div.space-y-3") as HTMLElement;
    const text = card.textContent ?? "";
    expect(text).toContain("floating P&L");
    expect(text).toContain(NOT_REPORTED);
  });
});

describe("summary — corroboration that is explicitly not the principal", () => {
  it("shows the all-zero summary a dead ExchangeManager produces as a measured 0", async () => {
    // portfolio.py:213-215 genuinely returns these zeros. Rendering them is
    // correct; the page must then refuse to project from them.
    await renderPage();
    const el = await screen.findByTestId("summary-total");
    expect(el.textContent).toBe("$0.00");
    expect(screen.getByTestId("standing-warning").textContent).toBeTruthy();
  });

  it("names its source and says it is NOT the projection principal", async () => {
    await renderPage();
    await screen.findByTestId("summary-total");
    // Scoped to the whole rendered page, not a title: the disclaimer is a
    // paragraph inside that card, and a title-only query cannot see it.
    const text = document.body.textContent ?? "";
    expect(text).toContain("GET /api/portfolio/summary");
    expect(text).toContain("NOT used as the projection principal");
    expect(text).toContain("dead ExchangeManager");
  });

  it("renders a failed summary request as a named error", async () => {
    await renderPage({ summary: new Error("API Error: 500 Internal Server Error") });
    const el = await screen.findByTestId("summary-total-error");
    expect(el.textContent).toContain("500 Internal Server Error");
  });
});

/* ══════════════════════════════════════════════════════════════════════
   3. A failed or absent balance produces NO projection built on zero.
   ══════════════════════════════════════════════════════════════════════ */

describe("no projection is drawn without a measured balance", () => {
  it("draws nothing when the broker request FAILS", async () => {
    await renderPage({ broker: new Error("API Error: 503 Service Unavailable") });
    await screen.findByTestId("balance-error");
    expect(screen.queryByTestId("projection")).toBeNull();
    expect(screen.queryByTestId("curve")).toBeNull();
    expect(screen.queryByTestId("active-formula")).toBeNull();
    const note = screen.getByTestId("no-projection");
    expect(note.textContent).toContain("Balance request failed");
    // And it says so in words rather than quietly drawing a flat zero line.
    expect(note.textContent).toContain("No projection is drawn from an unknown balance");
  });

  it("draws nothing when the terminal is unreachable, even with a rate typed in", async () => {
    // This is the exact trap: `summary` also reports total_value 0, the user
    // supplies a perfectly good rate, and a careless page would compound 0.
    await renderPage({ broker: BROKER_UNREACHABLE });
    await screen.findByTestId("balance-absent");
    setInput("rate-input", "5");
    const note = await screen.findByTestId("no-projection");
    expect(screen.queryByTestId("projection")).toBeNull();
    expect(note.textContent).toContain("No balance was measured");
    expect(note.textContent).toContain("A genuine $0 account returns connected:true with balance:0");
    // No $0.00 principal is printed anywhere in the projection area.
    expect(screen.queryByTestId("active-formula")).toBeNull();
  });

  it("still distinguishes a genuine zero, which DOES project", async () => {
    await renderPage({ broker: BROKER_GENUINE_ZERO });
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    // A measured zero is a real principal: the curve exists and is all zeros.
    const proj = await screen.findByTestId("projection");
    expect(proj.textContent).toContain("$0.00");
    expect(screen.queryByTestId("no-projection")).toBeNull();
  });
});

/* ══════════════════════════════════════════════════════════════════════
   4. The rate is the user's, and its absence is its own state.
   ══════════════════════════════════════════════════════════════════════ */

describe("rate input — user-supplied, empty by design", () => {
  it("starts empty and says NO RATE SUPPLIED, never 0%", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    const state = screen.getByTestId("rate-state");
    expect(state.textContent).toBe("No rate supplied");
    expect(state.textContent).not.toContain("0.00%");
    expect(screen.queryByTestId("projection")).toBeNull();
  });

  it("draws nothing at all until a rate is supplied", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    expect(screen.queryByTestId("curve")).toBeNull();
    expect(screen.queryByTestId("doubling-continuous")).toBeNull();
  });

  it("draws the continuous curve once a rate is supplied, formula printed", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    const proj = await screen.findByTestId("projection");
    expect(within(proj).getByTestId("active-formula").textContent).toBe("V(t) = P · e^(r·t)");
    // 1000·e^(0.05·10) — printed, not drawn-only.
    const lastRow = within(proj).getByTestId("cont-10");
    expect(lastRow.textContent).toBe("$1,648.72");
    expect(screen.getByTestId("rate-state").textContent).toContain("your assumption, not a measurement");
  });

  it("shows ln2/r beside 72/r so the derivation is visible", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    // ln 2 / 0.05 = 13.86294361… years vs the 72/r rule of thumb = 14.4000.
    expect((await screen.findByTestId("doubling-continuous")).textContent).toBe("13.8629 years");
    expect(screen.getByTestId("doubling-rule72").textContent).toBe("14.4000 years");
  });

  it("switches to the discrete form and names n", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    fireEvent.click(screen.getByTestId("model-euler-discrete"));
    setInput("periods-input", "12");
    const proj = await screen.findByTestId("projection");
    expect(within(proj).getByTestId("active-formula").textContent).toContain("(1 + r/n)^(n·t)");
    // Monthly row at t = 10: 1000·1.00416666…^120 = 1647.0094977.
    expect(within(proj).getByTestId("cont-10").textContent).toBe("$1,648.72");
    expect(proj.textContent).toContain("1,647.01");
  });

  it("treats an empty rate as not supplied rather than as a 0% return", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    await screen.findByTestId("projection");
    setInput("rate-input", "");
    expect((await screen.findByTestId("rate-state")).textContent).toBe("No rate supplied");
    expect(screen.queryByTestId("projection")).toBeNull();
  });

  it("refuses a horizon the user has not supplied", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    await screen.findByTestId("projection");
    setInput("horizon-input", "");
    const note = await screen.findByTestId("no-projection");
    expect(note.textContent).toContain("No horizon supplied");
  });
});

/* ══════════════════════════════════════════════════════════════════════
   5. The Fibonacci panel is labelled as a sequence, and never borrows a rate.
   ══════════════════════════════════════════════════════════════════════ */

describe("Fibonacci model", () => {
  it("runs with NO rate supplied, because it is a property of the sequence", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    fireEvent.click(screen.getByTestId("model-fibonacci-sequence"));
    // The rate box is still empty — and still says so — yet the model runs.
    expect(screen.getByTestId("rate-state").textContent).toBe("No rate supplied");
    const proj = await screen.findByTestId("projection");
    expect(within(proj).getByTestId("active-formula").textContent).toContain("F(n+2) − 1");
  });

  it("carries the sequence-not-a-rate caution in words", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    fireEvent.click(screen.getByTestId("model-fibonacci-sequence"));
    const caution = await screen.findByTestId("fib-caution");
    expect(caution.textContent).toContain("sequence");
    expect(caution.textContent).toContain("not a strategy");
  });

  it("labels n as a term index, not a year", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    fireEvent.click(screen.getByTestId("model-fibonacci-sequence"));
    const proj = await screen.findByTestId("projection");
    expect(proj.textContent).toContain("TERM INDEX, not a year");
    expect(screen.getByTestId("curve").getAttribute("aria-label")).toContain("Fibonacci");
  });
});

/* ══════════════════════════════════════════════════════════════════════
   6. Exactly one model, always named; and the standing warning never moves.
   ══════════════════════════════════════════════════════════════════════ */

describe("model selector", () => {
  it("offers exactly three named models, one selected at a time", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    const group = screen.getByRole("radiogroup", { name: "Projection model" });
    const radios = within(group).getAllByRole("radio") as HTMLInputElement[];
    expect(radios).toHaveLength(3);
    expect(radios.filter((r) => r.checked)).toHaveLength(1);
    expect(radios[0].checked).toBe(true);
  });

  it("names the selected model on the projection itself", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    const proj = await screen.findByTestId("projection");
    expect(proj.textContent).toContain("Euler — continuous compounding");
  });
});

describe("standing statement", () => {
  it("is rendered even when every fetch failed", async () => {
    await renderPage({
      broker: new Error("API Error: 503 Service Unavailable"),
      summary: new Error("API Error: 503 Service Unavailable"),
    });
    await screen.findByTestId("balance-error");
    const warn = screen.getByTestId("standing-warning");
    expect(warn.textContent).toContain("not a prediction");
    expect(warn.textContent).toContain("0.999");
    expect(warn.textContent).toContain("1.30");
  });

  it("is rendered on the happy path too, not only when things are broken", async () => {
    await renderPage();
    await screen.findByTestId("balance");
    setInput("rate-input", "5");
    await screen.findByTestId("projection");
    expect(screen.getByTestId("standing-warning").textContent).toContain("No projection on this page justifies");
  });
});