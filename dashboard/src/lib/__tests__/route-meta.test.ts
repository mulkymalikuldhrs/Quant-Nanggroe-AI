import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { ROUTE_META } from "../route-meta";

/**
 * Every Next.js page must have a route description.
 *
 * The operator shell reads `ROUTE_META[pathname]`; a miss falls back to
 * "No route description is registered for this path yet." That string is
 * honest, but it means a page shipped without a job description. `/logs`,
 * `/config/files` and `/api-explorer` were all reachable with that fallback.
 *
 * The walk is against the real filesystem so a new page cannot silently
 * omit metadata, and a metadata key with no page is reported as stale.
 */

const APP_DIR = path.resolve(__dirname, "../../app");

function appRoutes(dir: string, segment = ""): string[] {
  const routes: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith("(") || entry.name.startsWith("@")) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) routes.push(...appRoutes(full, `${segment}/${entry.name}`));
    else if (entry.name === "page.tsx") routes.push(segment || "/");
  }
  return routes.sort();
}

const routes = appRoutes(APP_DIR);

describe("route metadata", () => {
  it("finds the app routes", () => {
    expect(routes).toContain("/");
    expect(routes.length).toBeGreaterThan(40);
  });

  it("describes every page", () => {
    const missing = routes.filter((route) => !ROUTE_META[route]);
    expect(missing).toEqual([]);
  });

  it("has no metadata for a page that does not exist", () => {
    const stale = Object.keys(ROUTE_META).filter((route) => !routes.includes(route));
    expect(stale).toEqual([]);
  });

  it("gives every entry a non-empty title and a purpose that says what the page decides", () => {
    for (const [route, meta] of Object.entries(ROUTE_META)) {
      expect(meta.title.trim(), `title for ${route}`).not.toBe("");
      expect(meta.purpose.trim(), `purpose for ${route}`).not.toBe("");
      expect(meta.purpose, `placeholder purpose for ${route}`).not.toContain("No route description");
    }
  });
});
