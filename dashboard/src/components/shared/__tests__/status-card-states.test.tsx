// @vitest-environment jsdom
/**
 * StatusCard — the four data states must be visually distinguishable.
 *
 * The card is the dashboard's highest-density numeric surface; dozens of them
 * render at once on the portfolio and risk pages. Before this, the value
 * element rendered:
 *
 *     {loading ? "—" : formattedValue()}
 *
 * so "we have not fetched this yet" and "the backend did not report this"
 * produced the SAME CHARACTER — a lone em dash — with the same white text. The
 * shimmer overlay was the only difference, and it is a transient animation an
 * operator's eye skips. A card that has finished loading and holds no data is
 * visually indistinguishable from a card still in flight.
 *
 * That is the fail-open error restated visually: silence was drawn as silence,
 * so an operator could not tell a system that knows nothing from a system that
 * is still working.
 *
 * These four are genuinely different facts and must read differently:
 *   loading  — a fetch is in flight; no number exists yet
 *   measured — a real number
 *   empty    — measured, and the answer is genuinely "nothing"
 *   unknown  — measured attempt, backend sent no value
 */

import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusCard } from "../status-card";

/** The value element is the only `<p>` carrying the mono/bold treatment. */
function valueEl(container: Element): HTMLElement {
  const el = Array.from(container.querySelectorAll("p")).find((p) =>
    p.className.includes("font-mono"),
  );
  if (!el) throw new Error("StatusCard rendered no value element");
  return el as HTMLElement;
}

describe("StatusCard — four states must not look alike", () => {
  it("renders a loading skeleton, not the unmeasured glyph", () => {
    // The defect: loading drew "—", byte-identical to the unknown state.
    const { container } = render(<StatusCard title="Net Liq" value={1250} loading />);
    const el = valueEl(container);

    expect(el.textContent).not.toContain("—");
    expect(el.querySelector(".animate-pulse")).not.toBeNull();
  });

  it("marks a loading card busy for assistive tech", () => {
    const { container } = render(<StatusCard title="Net Liq" value={1250} loading />);
    expect(valueEl(container).getAttribute("aria-busy")).toBe("true");
  });

  it("announces value updates politely for screen readers", () => {
    // An operator watching a risk panel needs the new number spoken; without
    // aria-live the region updates silently.
    const { container } = render(<StatusCard title="Net Liq" value={1250} />);
    expect(valueEl(container).getAttribute("aria-live")).toBe("polite");
  });

  it("renders a measured value in white", () => {
    const { container } = render(<StatusCard title="Net Liq" value={1250} />);
    const el = valueEl(container);

    // StatusCard compacts large currency ("$1.3K"); what matters is that a
    // measured value carries digits and is NOT the reserved unknown glyph.
    expect(el.textContent).toContain("$1.3K");
    expect(el.textContent).not.toContain("—");
    expect(el.querySelector(".text-white")).not.toBeNull();
    expect(el.querySelector(".text-amber-400\\/80")).toBeNull();
  });

  it("renders an unmeasured value as an amber em dash", () => {
    const { container } = render(<StatusCard title="Net Liq" value={undefined} />);
    const el = valueEl(container);

    expect(el.textContent).toContain("—");
    // Amber is the established unknown colour in this design language.
    expect(el.querySelector(".text-amber-400\\/80")).not.toBeNull();
  });

  it("distinguishes measured-and-empty from unmeasured", () => {
    // The pair the brief calls out. Zero open positions is an ANSWER; an
    // absent field is not. Both previously rendered "—".
    const { container: empty } = render(
      <StatusCard title="Open Positions" value={0} empty emptyLabel="none" />,
    );
    const { container: unknown } = render(
      <StatusCard title="Open Positions" value={undefined} />,
    );

    const emptyText = valueEl(empty).textContent ?? "";
    const unknownText = valueEl(unknown).textContent ?? "";

    expect(emptyText).toContain("none");
    expect(emptyText).not.toContain("—");
    expect(unknownText).toContain("—");
    expect(emptyText).not.toBe(unknownText);
  });

  it("still shows a measured zero as a real zero when not marked empty", () => {
    // `empty` is opt-in: a caller that did not declare emptiness keeps the
    // numeric rendering, so a genuine zero is never swallowed by the label.
    const { container } = render(<StatusCard title="Trades" value={0} />);
    expect(valueEl(container).textContent).toContain("$0.00");
  });

  it("lets the skeleton override an empty label", () => {
    // loading wins: an in-flight fetch has not measured emptiness yet.
    const { container } = render(
      <StatusCard title="Open Positions" value={0} empty emptyLabel="none" loading />,
    );
    expect(valueEl(container).textContent).not.toContain("none");
  });
});