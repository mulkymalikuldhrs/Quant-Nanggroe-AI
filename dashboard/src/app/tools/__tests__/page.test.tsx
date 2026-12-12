// @vitest-environment jsdom
// Component tests need a DOM. The global vitest env is "node" (correct for the
// src/lib logic tests); scoping jsdom per-file keeps those untouched.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import ToolsPage from "../page";

const list = vi.hoisted(() => vi.fn());
const execute = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api-client", () => ({
  toolsApi: {
    list: () => list(),
    execute: (...args: unknown[]) => execute(...args),
  },
}));

// Shape copied verbatim from quant_nanggroe/api/routes/tools.py::tools_execute.
const KNOWN_TOOL_NOT_EXECUTED = {
  success: true,
  tool_id: "backtest",
  executed: false,
  message: "Tool recognized. Wire concrete callable in agents.tools dispatch.",
  params_received: true,
  source: "agent_toolkit",
};

const UNKNOWN_TOOL = { success: false, tool_id: "nope", error: "unknown_tool" };

const TOOLS = [
  {
    id: "backtest",
    name: "Backtest",
    description: "Backtest engine runner",
    status: "active",
    category: "agent",
    executions: 0,
    lastUsed: null,
  },
];

// Drives the real UI: click the tool card, then the Execute button.
async function executeAndSettle(response: unknown): Promise<HTMLElement> {
  execute.mockResolvedValue(response);
  const { container } = render(<ToolsPage />);
  await screen.findByText("Backtest");
  screen.getByText("Backtest").click();
  (await screen.findByRole("button", { name: /execute/i })).click();
  (await screen.findByRole("button", { name: /click again to confirm/i })).click();
  await waitFor(() => expect(execute).toHaveBeenCalled());
  return container;
}

describe("tools page execution verdict", () => {
  beforeEach(() => {
    list.mockReset();
    execute.mockReset();
    list.mockResolvedValue(TOOLS);
  });

  it("must not render a success badge when the backend reports executed: false", async () => {
    const container = await executeAndSettle(KNOWN_TOOL_NOT_EXECUTED);
    // The response carries success: true — the badge must still read as a failure.
    expect(screen.getByText("Failed")).toBeTruthy();
    expect(container.textContent).not.toMatch(/^success$/im);
    // No green health claim anywhere on the page for a non-execution.
    expect(container.querySelector(".text-emerald-400")).toBeNull();
    // tools.py hardcodes status:"active" for every tool; that is a registration
    // flag, so it must not be dressed up as a passing health badge.
    expect(container.textContent).toContain("registered");
    expect(container.textContent).not.toMatch(/\bactive\b/);
  });

  it("surfaces the backend message for a recognized-but-not-executed tool", async () => {
    await executeAndSettle(KNOWN_TOOL_NOT_EXECUTED);
    expect(
      await screen.findByText(/Wire concrete callable in agents\.tools dispatch\./),
    ).toBeTruthy();
  });

  it("renders the backend error for an unknown tool id", async () => {
    const container = await executeAndSettle(UNKNOWN_TOOL);
    expect(container.textContent).toContain("unknown_tool");
    expect(container.textContent).not.toMatch(/^success$/im);
  });

  it("reads an absent verdict as Unknown, never as a pass", async () => {
    // success:true with no `executed` field is an unknown verdict, not a run.
    const container = await executeAndSettle({ success: true, tool_id: "backtest" });
    expect(screen.getByText("Unknown")).toBeTruthy();
    expect(container.textContent).not.toMatch(/^success$/im);
    expect(container.textContent).toContain("No reason reported");
  });

  it("marks placeholder run counts and lastUsed as not recorded", async () => {
    list.mockResolvedValue(TOOLS);
    const { container } = render(<ToolsPage />);
    await screen.findByText("Backtest");
    // executions:0 and lastUsed:null are placeholders from tools.py, not
    // measurements — neither may render as a real count or timestamp.
    expect(container.textContent).toContain("runs not recorded");
    expect(container.textContent).not.toMatch(/0 runs/);
  });

  it("shows Failed when the execute request itself throws", async () => {
    execute.mockRejectedValue(new Error("API Error: 500 Server error"));
    render(<ToolsPage />);
    await screen.findByText("Backtest");
    screen.getByText("Backtest").click();
    (await screen.findByRole("button", { name: /execute/i })).click();
    (await screen.findByRole("button", { name: /click again to confirm/i })).click();
    expect(await screen.findByText("Failed")).toBeTruthy();
    expect(screen.getByText(/Server error/)).toBeTruthy();
  });
});