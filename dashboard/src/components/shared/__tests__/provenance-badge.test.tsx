// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { ProvenanceBadge } from "@/components/shared/provenance-badge";
import type { Provenance } from "@/lib/provenance";

const base: Provenance = {
  source: "file",
  file: "/tmp/state.json",
  written_at: "2026-11-25T00:00:00.000Z",
  age_seconds: 7200,
  stale: true,
  note: "Read from a local state file last written 2 h ago.",
};

describe("ProvenanceBadge", () => {
  it("labels a stale reading as a snapshot and uses the amber style", () => {
    render(<ProvenanceBadge provenance={base} />);

    const status = screen.getByRole("status");
    expect(status.textContent).toContain("Snapshot — not live");
    expect(status.getAttribute("data-provenance-stale")).toBe("true");
    expect(status.className).toContain("border-amber-500/30");
    expect(status.className).not.toContain("border-border/50");
  });

  it("labels a fresh reading as fresh without the stale style", () => {
    render(
      <ProvenanceBadge
        provenance={{ ...base, stale: false, age_seconds: 2 }}
      />,
    );

    const status = screen.getByRole("status");
    expect(status.textContent).toContain("Fresh");
    expect(status.getAttribute("data-provenance-stale")).toBe("false");
    expect(status.className).not.toContain("border-amber-500/30");
  });
});
