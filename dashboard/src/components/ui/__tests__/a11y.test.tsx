// @vitest-environment jsdom
// The contracts the audit found missing. Each fails against the pre-fix wrapper
// and passes against the current one, so a regression in the primitive itself —
// not only in a caller — is caught here.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "../tabs";
import { Dialog } from "../dialog";
import { Input } from "../input";
import { Select } from "../select";
import { Card } from "../card";
import { Badge } from "../badge";
import { Tooltip } from "../tooltip";
import { useState } from "react";

// Radix roving focus and the dialog focus scope both settle on a timer, so the
// assertions below have to let those effects run before reading the DOM.
const settle = () => act(() => { return new Promise((r) => { setTimeout(r, 0); }); });

describe("Tabs", () => {
  function Harness() {
    return (
      <Tabs defaultValue="one">
        <TabsList>
          <TabsTrigger value="one">One</TabsTrigger>
          <TabsTrigger value="two">Two</TabsTrigger>
        </TabsList>
        <TabsContent value="one">Panel one</TabsContent>
        <TabsContent value="two">Panel two</TabsContent>
      </Tabs>
    );
  }

  const selectedOf = (c: HTMLElement) =>
    Array.from(c.querySelectorAll('[role="tab"]')).map((t) => t.getAttribute("aria-selected"));

  it("exposes the tablist, tab and tabpanel roles", () => {
    render(<Harness />);
    expect(screen.getByRole("tablist")).toBeTruthy();
    expect(screen.getAllByRole("tab")).toHaveLength(2);
    expect(screen.getByRole("tabpanel")).toBeTruthy();
  });

  it("pairs every tab to its panel via aria-controls / aria-labelledby", () => {
    render(<Harness />);
    const tab = screen.getByRole("tab", { name: "One" });
    const panelId = tab.getAttribute("aria-controls");
    expect(panelId).toBeTruthy();
    // must resolve to the live panel, not a dangling reference
    const panel = screen.getByRole("tabpanel");
    expect(panel.id).toBe(panelId);
    expect(panel.getAttribute("aria-labelledby")).toBe(tab.id);
  });

  it("keeps the panel focusable so its content can be scrolled by keyboard", () => {
    render(<Harness />);
    expect(screen.getByRole("tabpanel").getAttribute("tabindex")).toBe("0");
  });

  it("moves selection and focus with the arrow keys", async () => {
    const { container } = render(<Harness />);
    const first = screen.getByRole("tab", { name: "One" });
    first.focus();
    fireEvent.keyDown(first, { key: "ArrowRight" });
    await settle();
    expect(selectedOf(container)).toEqual(["false", "true"]);
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Two" }));
    expect(screen.getByRole("tabpanel").textContent).toBe("Panel two");
  });

  it("collapses the tablist to a single tab stop that routes to the selected tab", async () => {
    const { container } = render(<Harness />);
    // Pre-fix, every trigger was a plain <button>, so the group contributed N
    // tab stops. Exactly one element in the subtree may be a tab stop.
    const stops = Array.from(
      container.querySelectorAll<HTMLElement>('[role="tablist"], [role="tab"]'),
    ).filter((el) => el.getAttribute("tabindex") === "0");
    expect(stops).toHaveLength(1);
    expect(stops[0].getAttribute("role")).toBe("tablist");

    // and focusing that one stop must land on the selected tab, so a keyboard
    // user arrives inside the tablist rather than before it
    stops[0].focus();
    await settle();
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "One" }));
  });
});

describe("Dialog", () => {
  it("is a modal dialog", () => {
    render(<Dialog open onClose={() => {}} title="Close Position"><p>Body</p></Dialog>);
    const dlg = screen.getByRole("dialog");
    expect(dlg.getAttribute("aria-modal")).toBe("true");
  });

  it("is named by its title", () => {
    render(<Dialog open onClose={() => {}} title="Close Position"><p>Body</p></Dialog>);
    const dlg = screen.getByRole("dialog");
    const labelId = dlg.getAttribute("aria-labelledby");
    expect(labelId).toBeTruthy();
    expect(document.getElementById(labelId!)!.textContent).toBe("Close Position");
  });

  it("gives the icon-only close button a name", () => {
    render(<Dialog open onClose={() => {}} title="T"><p>Body</p></Dialog>);
    expect(screen.getByRole("button", { name: /close dialog/i })).toBeTruthy();
  });

  it("closes on Escape", () => {
    const onClose = vi.fn();
    render(<Dialog open onClose={onClose} title="T"><p>Body</p></Dialog>);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("makes the background unavailable to assistive tech while open", () => {
    render(
      <div>
        <button>Background button</button>
        <Dialog open onClose={() => {}} title="T"><p>Body</p></Dialog>
      </div>,
    );
    // pre-fix, Tab escaped into the page behind because nothing was inert
    expect(screen.getByText("Background button").closest("[aria-hidden]")).toBeTruthy();
  });

  it("moves focus into the dialog", async () => {
    render(<Dialog open onClose={() => {}} title="T"><button>Inside</button></Dialog>);
    await settle();
    expect(document.activeElement?.closest('[role="dialog"]')).toBeTruthy();
  });

  it("returns focus to the opener on close", async () => {
    // Every caller keeps <Dialog> mounted and only flips `open`, so the focus
    // scope never unmounts and Radix's own restore path never runs. Without
    // an explicit hand-back, closing any dialog dropped the keyboard user on
    // <body> — the top of a long sidebar — instead of the control they used.
    function Harness() {
      const [open, setOpen] = useState(false);
      return (
        <div>
          <button onClick={() => setOpen(true)}>Open dialog</button>
          <Dialog open={open} onClose={() => setOpen(false)} title="T">
            <button>Inside</button>
          </Dialog>
        </div>
      );
    }
    render(<Harness />);
    const opener = screen.getByText("Open dialog");
    opener.focus();
    fireEvent.click(opener);
    await settle();
    expect(document.activeElement?.closest('[role="dialog"]')).toBeTruthy();

    fireEvent.keyDown(document, { key: "Escape" });
    await act(async () => { await new Promise((r) => { setTimeout(r, 20); }); });
    expect(document.activeElement).toBe(opener);
  });
});

describe("Input", () => {
  it("associates the label with the input, giving it an accessible name", () => {
    render(<Input label="Stop loss" />);
    // this throws if the label points at nothing
    const input = screen.getByLabelText("Stop loss");
    expect(input.tagName).toBe("INPUT");
    expect((screen.getByText("Stop loss") as HTMLLabelElement).htmlFor).toBe(input.id);
  });

  it("honours an explicit id over the generated one", () => {
    render(<Input label="Qty" id="qty-field" />);
    expect(screen.getByLabelText("Qty").getAttribute("id")).toBe("qty-field");
  });

  it("describes the field with the error text and marks it invalid", () => {
    render(<Input label="Qty" error="Must be positive" />);
    const input = screen.getByLabelText("Qty");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    const described = input.getAttribute("aria-describedby");
    expect(described).toBeTruthy();
    expect(document.getElementById(described!)!.textContent).toBe("Must be positive");
  });
});

describe("Select", () => {
  it("associates the label with the select", () => {
    render(<Select label="Symbol" options={[{ value: "a", label: "Alpha" }]} />);
    const select = screen.getByLabelText("Symbol");
    expect(select.tagName).toBe("SELECT");
    expect((screen.getByText("Symbol") as HTMLLabelElement).htmlFor).toBe(select.id);
  });
});

describe("Card", () => {
  it("leaves a non-interactive card out of the tab order and out of the a11y tree as a control", () => {
    const { container } = render(<Card>Static</Card>);
    const div = container.firstElementChild as HTMLElement;
    expect(div.getAttribute("role")).toBeNull();
    expect(div.getAttribute("tabindex")).toBeNull();
  });

  it("makes a clickable card reachable and operable from the keyboard", () => {
    const onClick = vi.fn();
    render(<Card onClick={onClick}>Activate</Card>);
    const card = screen.getByRole("button", { name: "Activate" });
    expect(card.getAttribute("tabindex")).toBe("0");
    fireEvent.keyDown(card, { key: "Enter" });
    expect(onClick).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(card, { key: " " });
    expect(onClick).toHaveBeenCalledTimes(2);
  });
});

describe("Badge", () => {
  it("is a polite live region only when marked live", () => {
    const { rerender } = render(<Badge live>WS LIVE</Badge>);
    const live = screen.getByRole("status");
    // role="status" implies polite; an explicit assertive here would interrupt
    expect(live.getAttribute("aria-live")).not.toBe("assertive");
    rerender(<Badge>WS LIVE</Badge>);
    expect(screen.queryByRole("status")).toBeNull();
  });
});

describe("Tooltip", () => {
  it("describes its trigger on focus, not hover alone", async () => {
    render(
      <Tooltip content="Modify SL/TP">
        <button>icon</button>
      </Tooltip>,
    );
    const trigger = screen.getByRole("button", { name: "icon" });
    expect(trigger.getAttribute("aria-describedby")).toBeNull();
    fireEvent.focus(trigger);
    await settle();
    expect(screen.getByRole("tooltip").textContent).toBe("Modify SL/TP");
    // and the trigger now points at it, so a screen reader reads the hint
    const describedBy = trigger.getAttribute("aria-describedby");
    expect(describedBy).toBeTruthy();
    expect(document.getElementById(describedBy!)!.textContent).toContain("Modify SL/TP");
  });
});
