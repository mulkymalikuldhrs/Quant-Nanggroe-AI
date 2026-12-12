import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { navItems } from "../sidebar";

/**
 * Sidebar navigation ↔ Next.js app routes.
 *
 * The bug this pins: a nav entry that renders, looks finished, and points at a
 * route with no page.tsx behind it. That is the same "reads as present but
 * cannot work" class as a panel that renders and calls an endpoint that does not
 * exist — the user clicks a labelled link and lands on a 404 with no way to tell
 * the nav is at fault. A nav entry must only exist if the page behind it exists.
 *
 * The walk is done against the real filesystem rather than a hand-kept list, so
 * a page added without a nav entry shows up as a failure too: the four pages
 * built this session (monitor, scheduler, events, assistant) were all
 * unreachable before this test existed.
 *
 * Runs in the global "node" environment: it imports navItems, which is plain
 * data, and never renders the client component.
 */

const APP_DIR = path.resolve(__dirname, "../../../app");

/** Every route Next.js will serve from app/: a directory holding page.tsx. */
function appRoutes(dir: string, segment = ""): string[] {
  const routes: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    // Route groups and parallel slots do not contribute a URL segment.
    if (entry.name.startsWith("(") || entry.name.startsWith("@")) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      routes.push(...appRoutes(full, `${segment}/${entry.name}`));
    } else if (entry.name === "page.tsx") {
      routes.push(segment || "/");
    }
  }
  return routes.sort();
}

const routes = appRoutes(APP_DIR);

// Compatibility routes may intentionally redirect to a canonical workspace.
const routeAliases = new Map<string, string>([["/colony", "/agents"]]);

describe("sidebar navItems", () => {
  it("has at least the app routes it claims to cover", () => {
    // A silent walk failure (wrong dir, renamed folder) would make every other
    // assertion here vacuously true, so pin that the walk actually found pages.
    expect(routes.length).toBeGreaterThan(0);
    expect(routes).toContain("/");
    expect(routes).toContain("/trading");
  });

  it("every nav entry resolves to an existing page", () => {
    const dangling = navItems
      .map((i) => i.href)
      .filter((href) => !routes.includes(href));
    expect(dangling).toEqual([]);
  });

  it("every app page is reachable from the nav", () => {
    const reachable = new Set(navItems.map((i) => i.href));
    const unreachable = routes.filter((r) => !reachable.has(routeAliases.get(r) ?? r));
    expect(unreachable).toEqual([]);
  });

  it("keeps the legacy colony route as a redirect to the canonical agents workspace", () => {
    const source = fs.readFileSync(path.join(APP_DIR, "colony", "page.tsx"), "utf8");
    expect(source).toContain('redirect("/agents")');
  });

  it("has no duplicate hrefs (a duplicate silently shadows the first)", () => {
    const seen = new Set<string>();
    const dupes = navItems
      .map((i) => i.href)
      .filter((h) => (seen.has(h) ? true : (seen.add(h), false)));
    expect(dupes).toEqual([]);
  });

  it("gives every entry a label, a real category, and a component icon", () => {
    for (const item of navItems) {
      expect(item.label.trim(), `label for ${item.href}`).not.toBe("");
      expect(["main", "oversight", "trading", "analysis", "system"]).toContain(item.category);
      // Not a string: an emoji or a raw URL here would render as the icon and
      // break the sizing/class contract the JSX relies on.
      expect(typeof item.icon, `icon for ${item.href}`).not.toBe("string");
      expect(item.icon, `icon for ${item.href}`).toBeTruthy();
    }
  });

  it("uses icons that are distinct from a react component lookup failure", () => {
    // Each icon must be a function or object (a forwardRef component), which is
    // what lucide exports. An undefined import would render nothing at all,
    // leaving a link with no glyph and no error.
    for (const item of navItems) {
      const t = typeof item.icon;
      expect(
        t === "function" || t === "object",
        `icon for ${item.href} is a ${t}`,
      ).toBe(true);
    }
  });
});
