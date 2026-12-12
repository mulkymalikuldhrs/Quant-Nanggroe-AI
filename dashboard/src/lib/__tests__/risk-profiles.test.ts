import { describe, expect, it } from "vitest";
import { RISK_PROFILES } from "@/lib/risk-profiles";

// Values ported verbatim from E:\TradeBobbyTerminal\dashboard\profiles\
// (conservative.json: risk_per_trade_pct 0.5, max_positions 2, min_rr 3.0;
// aggressive.json: risk_per_trade_pct 2.0, max_positions 7, min_rr 1.5).
// If the source presets change, re-port them here deliberately.
describe("risk profiles match source preset files", () => {
  it("conservative ports risk_per_trade_pct 0.5 → 0.005", () => {
    expect(RISK_PROFILES.conservative.riskPerTrade).toBe(0.005);
  });
  it("conservative ports max_positions 2 and min_rr 3.0", () => {
    expect(RISK_PROFILES.conservative.maxPositions).toBe(2);
    expect(RISK_PROFILES.conservative.minRr).toBe(3.0);
  });
  it("aggressive ports risk_per_trade_pct 2.0 → 0.02", () => {
    expect(RISK_PROFILES.aggressive.riskPerTrade).toBe(0.02);
  });
  it("aggressive ports max_positions 7 and min_rr 1.5", () => {
    expect(RISK_PROFILES.aggressive.maxPositions).toBe(7);
    expect(RISK_PROFILES.aggressive.minRr).toBe(1.5);
  });
});
