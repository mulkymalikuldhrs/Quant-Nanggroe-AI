// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
const { mockApiRequest } = vi.hoisted(() => ({
  mockApiRequest: vi.fn(async () => ({})),
}));

vi.mock("@/lib/api-client", () => ({ apiRequest: mockApiRequest }));

import PipelinePage from "../page";

describe("pipeline page — hedge fund bridge card (G-10)", () => {
  beforeEach(() => {
    mockApiRequest.mockClear();
  });

  // G-10: the card asserted `providers: 10`, `method: "weighted_vote"` and
  // status "defined" while the bridge's get_signal() raised unconditionally.
  // Re-adding the card must fail this test.
  it("does not render the Hedge Fund Bridge stage card", async () => {
    render(<PipelinePage />);
    await waitFor(() => expect(screen.getByText("Pipeline")).toBeTruthy());
    expect(screen.queryByText("Hedge Fund Bridge")).toBeNull();
    expect(screen.queryByText("Hedge Fund (Standalone)")).not.toBeNull();
  });

  it("never renders the false weighted_vote / providers:10 claims", async () => {
    render(<PipelinePage />);
    await waitFor(() => expect(screen.getByText("Pipeline")).toBeTruthy());
    // A card's config block is collapsed by default, so EVERY stage must be
    // expanded — asserting on a subset would let an unexpanded card smuggle
    // its config past the check.
    for (const heading of screen.getAllByRole("heading", { level: 3 })) {
      fireEvent.click(heading);
    }
    // Guard against a vacuous pass: if expansion failed, the "not.toContain"
    // assertions below would trivially hold because no config rendered at all.
    await waitFor(() =>
      expect(screen.queryByText("override threshold")).not.toBeNull(),
    );
    expect(screen.queryByText("max positions")).not.toBeNull();
    expect(screen.queryByText("cache ttl")).not.toBeNull();
    expect(document.body.innerHTML).not.toContain("weighted_vote");
    expect(document.body.innerHTML).not.toContain("skip qna evolved");
  });

  it("reports the stage count actually declared in source", async () => {
    render(<PipelinePage />);
    await waitFor(() => expect(screen.getByText("Pipeline")).toBeTruthy());
    // 14 cards: the 15 declared before minus the removed hf_bridge card.
    expect(screen.getByText(/14 stages declared in source/)).toBeTruthy();
  });
});
