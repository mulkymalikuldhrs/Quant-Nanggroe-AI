import { describe, expect, it } from "vitest";
import { engineVerdict, socketVerdict } from "../health-verdict";

/**
 * These tests exist because the landing page once carried a literal
 * `status: "ONLINE" as const` with a permanent `text-emerald-400` icon, while
 * the store held the backend's real verdict in an unused field. The badge was
 * green and said ONLINE whether the server said healthy, said degraded, or was
 * not running at all.
 *
 * The specific failure worth guarding is the two-way merge: "we measured a
 * fault" and "we never got a measurement" both rendered as the same amber
 * warning. A green ONLINE over a halted engine, and an amber that cannot
 * distinguish broken from silent, are both ways an operator is misled about
 * whether trading is happening.
 */
describe("engineVerdict", () => {
  it("reports ONLINE only when the backend says healthy", () => {
    const v = engineVerdict({ status: "healthy" });
    expect(v.label).toBe("ONLINE");
    expect(v.variant).toBe("success");
  });

  it("reports UNKNOWN, never success, when the backend did not answer", () => {
    const v = engineVerdict(null);
    expect(v.label).toBe("UNKNOWN");
    expect(v.variant).toBe("warning");
    // The exact original defect: a null reading rendering as green/ONLINE.
    expect(v.variant).not.toBe("success");
    expect(v.label).not.toBe("ONLINE");
  });

  it("distinguishes a measured fault from a missing measurement", () => {
    const degraded = engineVerdict({ status: "degraded" });
    const unknown = engineVerdict(null);
    expect(degraded.variant).toBe("danger");
    expect(unknown.variant).toBe("warning");
    expect(degraded.variant).not.toBe(unknown.variant);
    expect(degraded.label).not.toBe(unknown.label);
  });

  it("names a halted engine rather than calling it OFFLINE", () => {
    const v = engineVerdict({ status: "halted_no_validated_edge" });
    expect(v.variant).toBe("danger");
    expect(v.label).toBe("HALTED NO VALIDATED EDGE");
    // OFFLINE reads as "process is down", which is a different fault.
    expect(v.label).not.toBe("OFFLINE");
  });

  it("treats any unrecognised status as a measured fault, not a success", () => {
    // An unknown future status must not silently render green.
    for (const status of ["starting", "weird", "", "HEALTHY"]) {
      expect(engineVerdict({ status }).variant).toBe("danger");
    }
  });

  it("gives a measured fault a different colour from an unmeasured one", () => {
    expect(engineVerdict({ status: "degraded" }).color).not.toBe(
      engineVerdict(null).color,
    );
  });
});

describe("socketVerdict", () => {
  it("reports WS LIVE when the socket is connected", () => {
    const v = socketVerdict(true, null);
    expect(v.label).toBe("WS LIVE");
    expect(v.variant).toBe("success");
  });

  it("never says WS LIVE when the socket is down", () => {
    // The original badge was hardcoded variant="success" with the literal
    // text "WS LIVE" over a price grid that had stopped updating.
    for (const err of [null, "connect failed", ""]) {
      const v = socketVerdict(false, err);
      expect(v.label).not.toBe("WS LIVE");
      expect(v.variant).not.toBe("success");
    }
  });

  it("separates a failed connection from one never established", () => {
    expect(socketVerdict(false, "ECONNREFUSED").label).toBe("WS FAILED");
    expect(socketVerdict(false, null).label).toBe("WS OFFLINE");
  });
});
