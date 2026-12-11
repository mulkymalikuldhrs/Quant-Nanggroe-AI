// @vitest-environment jsdom
// Scoped jsdom for the component render, matching the convention documented in
// src/app/orderflow/__tests__/sourced-facts.test.tsx. No jest-dom setup file
// exists, so these assert on textContent and on the href attribute directly.
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const pathname = vi.hoisted(() => ({ current: "/" }));
vi.mock("next/navigation", () => ({ usePathname: () => pathname.current }));
// next/link must return JSX, not a real DOM node: returning a constructed
// element makes React try to render an HTMLAnchorElement as a child.
vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    className,
    ...rest
  }: {
    href: string;
    children: React.ReactNode;
    className?: string;
  }) => (
    <a href={href} className={className} {...rest}>
      {children}
    </a>
  ),
}));

import { Sidebar } from "../sidebar";
import { navItems } from "../sidebar";

/**
 * The nav data is proved by nav-routes.test.ts. What is proved HERE is that the
 * component actually renders those hrefs as links a user can click: a correct
 * navItems array that is filtered out of the render, or rendered behind a panel
 * that never opens, would leave the four new pages unreachable while every
 * data-level assertion stayed green.
 */
describe("Sidebar", () => {
  it("renders the four new pages as clickable links once the panel is open", () => {
    render(<Sidebar />);
    fireEvent.click(screen.getByLabelText("Collapse navigation"));

    for (const [href, label] of [
      ["/monitor", "Monitor"],
      ["/scheduler", "Scheduler"],
      ["/events", "Events"],
      ["/assistant", "Assistant"],
    ] as const) {
      const link = document.querySelector<HTMLAnchorElement>(`a[href="${href}"]`);
      expect(link, `no rendered link to ${href}`).not.toBeNull();
      expect(link!.textContent, `link to ${href} should be labelled`).toContain(label);
    }
  });

  it("renders every nav entry href, not just the new ones", () => {
    render(<Sidebar />);
    fireEvent.click(screen.getByLabelText("Collapse navigation"));

    const hrefs = Array.from(document.querySelectorAll("a")).map((a) =>
      a.getAttribute("href"),
    );
    // The logo link to "/" renders twice (logo + nav item); de-dupe before
    // comparing so the assertion is about coverage, not render counts.
    const unique = Array.from(new Set(hrefs));
    for (const item of navItems) {
      expect(unique, `${item.label} never rendered`).toContain(item.href);
    }
  });
});
