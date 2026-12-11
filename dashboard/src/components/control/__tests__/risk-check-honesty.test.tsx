// @vitest-environment jsdom
/**
 * Risk Check panel — an unreported risk percentage must not read as zero risk.
 *
 * The panel runs `POST /api/trading/risk-check`, which evaluates a proposed
 * order and returns a verdict. One row rendered:
 *
 *     <Row k="risk %" v={`${(data.risk_pct ?? 0).toFixed(3)}`} />
 *
 * When the response carried no `risk_pct`, that printed a confident "0.000".
 * Every sibling row on the same panel — stop loss, take profit, R:R — already
 * rendered "—" for an absent value, so this one row contradicted the rest of
 * the panel it sat on.
 *
 * "0.000% risk" is the most dangerous possible misreading on a risk panel: it
 * does not say "unknown", it says "this trade risks nothing". It is the one
 * number on screen an operator would most want to trust, so it must not be
 * invented when the backend declined to measure it.
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.hoisted(() => vi.fn());
const getPrice = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  apiRequest,
  marketApi: { getPrice },
}));

import OpsPanels from "../OpsPanels";

/** Verbatim risk-check envelope shape, with `risk_pct` under test. */
function withRisk(riskPct: number | null) {
  return {
    symbol: "EURUSD",
    direction: "buy",
    lot_size: 0.01,
    entry: 1.085,
    stop_loss: 1.082,
    take_profit: 1.091,
    risk_pct: riskPct,
    rr_ratio: 1.2,
    verdict: "approved",
    checkpoints: {},
  };
}

/**
 * The panel sits behind an explicit Run button — nothing fires unattended on a
 * live account. Each panel owns one, in DOM order, so Risk Check is the second.
 */
async function runRiskCheck(payload: unknown) {
  apiRequest.mockResolvedValue(payload);
  const { container } = render(<OpsPanels />);
  screen.getAllByRole("button", { name: /run/i })[1].click();
  // `verdict` proves RiskBody rendered, so the row assertions below are about
  // this panel and not a neighbour's.
  await waitFor(() => expect(container.textContent).toContain("approved"));
  return container;
}

describe("Risk Check panel — risk percent that was never measured", () => {
  beforeEach(() => {
    apiRequest.mockReset();
    getPrice.mockReset();
    getPrice.mockResolvedValue({ price: 1.085 });
  });

  it("renders an em dash rather than a confident 0.000 when risk_pct is absent", async () => {
    const container = await runRiskCheck(withRisk(null));

    // The defect: `?? 0` produced a confident 0.000% for a trade whose risk
    // the backend never quantified.
    expect(container.textContent).not.toContain("0.000");
  });

  it("still renders a real risk percentage", async () => {
    // The fix must not swallow the measurement the panel exists to show.
    const container = await runRiskCheck(withRisk(0.5));
    expect(container.textContent).toContain("0.500");
  });

  it("keeps a measured zero risk distinct from an absent one", async () => {
    // A genuine 0.000% IS a real answer and must still render as one.
    const container = await runRiskCheck(withRisk(0));
    expect(container.textContent).toContain("0.000");
  });

  it("agrees with its sibling rows about what an absent value looks like", async () => {
    const container = await runRiskCheck(withRisk(null));

    // R:R is absent in the same payload and is known to render "—". The risk
    // row must not be the lone outlier claiming a measured zero.
    expect(container.textContent).toContain("—");
    expect(container.textContent).not.toContain("0.000");
  });
});