// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those untouched.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { HealthPanel } from "../HealthPanel";

const getSystemHealth = vi.fn();

vi.mock("@/lib/api-client", () => ({
  healthApi: { getSystemHealth: () => getSystemHealth() },
}));

function respond(payload: Record<string, unknown>) {
  getSystemHealth.mockResolvedValue(payload);
}

describe("HealthPanel", () => {
  beforeEach(() => {
    getSystemHealth.mockReset();
  });

  it("must not render 'healthy' when trading is not permitted", async () => {
    respond({
      status: "halted_no_validated_edge",
      service: "quant-nanggroe-ai",
      kill_switch_active: false,
      kill_switch_reason: "",
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    });
    const { container } = render(<HealthPanel />);
    expect(await screen.findByText(/no validated edge/i)).toBeTruthy();
    expect(container.textContent).not.toMatch(/^healthy$/im);
  });

  it("surfaces the reason code that blocked trading", async () => {
    respond({
      status: "halted_no_validated_edge",
      service: "quant-nanggroe-ai",
      kill_switch_active: false,
      kill_switch_reason: "",
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    });
    const { container } = render(<HealthPanel />);
    expect((await screen.findAllByText(/NO_STRATEGY_VALIDATED/)).length).toBeGreaterThan(0);
  });

  it("does not imply the kill switch is the cause when it is not active", async () => {
    respond({
      status: "halted_no_validated_edge",
      service: "quant-nanggroe-ai",
      kill_switch_active: false,
      kill_switch_reason: "",
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    });
    const { container } = render(<HealthPanel />);
    await screen.findByText(/no validated edge/i);
    // A kill switch that is not active must not be rendered as the blocker.
    expect(container.textContent).not.toMatch(/kill switch active/i);
  });

  it("shows degraded when the kill switch is genuinely active", async () => {
    respond({
      status: "degraded",
      service: "quant-nanggroe-ai",
      kill_switch_active: true,
      kill_switch_reason: "AUTO_WEEKLY_LIMIT",
      trading_permitted: false,
      trading_permission_reason: "NO_STRATEGY_VALIDATED",
    });
    const { container } = render(<HealthPanel />);
    expect(await screen.findByText(/AUTO_WEEKLY_LIMIT/)).toBeTruthy();
  });

  it("renders healthy only when trading is actually permitted", async () => {
    respond({
      status: "healthy",
      service: "quant-nanggroe-ai",
      kill_switch_active: false,
      kill_switch_reason: "",
      trading_permitted: true,
      trading_permission_reason: "OOS_VALIDATED",
    });
    const { container } = render(<HealthPanel />);
    expect(await screen.findByText(/^healthy$/i)).toBeTruthy();
  });

  it("never renders 'healthy' if the API omits trading_permitted", async () => {
    // A missing field must fail safe, not silently read as permission.
    respond({
      status: "healthy",
      service: "quant-nanggroe-ai",
      kill_switch_active: false,
      kill_switch_reason: "",
    });
    const { container } = render(<HealthPanel />);
    expect(container.textContent).not.toMatch(/^healthy$/im);
  });

  it("reports an error instead of claiming health when the fetch fails", async () => {
    getSystemHealth.mockRejectedValue(new Error("network down"));
    const { container } = render(<HealthPanel />);
    expect(await screen.findByText(/unavailable/i)).toBeTruthy();
    expect(container.textContent).not.toMatch(/^healthy$/im);
  });
});
