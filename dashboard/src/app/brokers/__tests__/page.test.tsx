// @vitest-environment jsdom
// The first render must query the selected account. Before this test the page
// only fetched on click, so a null positions/portfolio state rendered as
// "No open positions" / "not loaded" without anything having been measured.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import BrokersPage from "../page";

const list = vi.hoisted(() => vi.fn());
const ledger = vi.hoisted(() => vi.fn());
const account = vi.hoisted(() => vi.fn());
const positions = vi.hoisted(() => vi.fn());
const portfolio = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  brokersApi: {
    list: () => list(),
    ledger: () => ledger(),
    account: (...a: unknown[]) => account(...a),
    positions: (...a: unknown[]) => positions(...a),
    portfolio: (...a: unknown[]) => portfolio(...a),
  },
}));

const ACCOUNT = {
  name: "mt5_0",
  role: "execution",
  connected: false,
  healthy: false,
  state: "offline",
};

describe("brokers page first render", () => {
  beforeEach(() => {
    list.mockReset();
    ledger.mockReset();
    account.mockReset();
    positions.mockReset();
    portfolio.mockReset();
    list.mockResolvedValue({ accounts: [ACCOUNT], count: 1 });
    ledger.mockResolvedValue({ accounts: [] });
  });

  it("queries the selected account without a click and renders offline, not flat", async () => {
    account.mockResolvedValue({ offline: true, state: "offline" });
    positions.mockResolvedValue({ account: "mt5_0", positions: [], offline: true });
    portfolio.mockResolvedValue({ account: "mt5_0", offline: true, positions: {} });

    const { container } = render(<BrokersPage />);

    await waitFor(() => expect(account).toHaveBeenCalledWith("mt5_0"));
    await waitFor(() =>
      expect(container.textContent).toContain("Balance, equity and margin were not measured"),
    );
    expect(await screen.findByText(/no exposure was measured/)).toBeTruthy();
    expect(await screen.findByText(/The portfolio was not measured/)).toBeTruthy();
    expect(screen.queryByText(/No open positions/)).toBeNull();
  });

  it("marks a never-settling portfolio as UNKNOWN, not as loaded", async () => {
    account.mockResolvedValue({ offline: true });
    positions.mockResolvedValue({ account: "mt5_0", positions: [], offline: true });
    portfolio.mockReturnValue(new Promise(() => { /* never settles */ }));

    render(<BrokersPage />);

    expect(await screen.findByText(/Portfolio request in flight — no response yet; the portfolio is UNKNOWN/)).toBeTruthy();
  });
});
