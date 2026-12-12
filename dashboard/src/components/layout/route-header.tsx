"use client";

import { usePathname } from "next/navigation";
import { navItems } from "./sidebar";
import { routeMeta } from "@/lib/route-meta";

const WORKSPACE_LABEL: Record<string, string> = {
  main: "OPERATIONS",
  oversight: "OVERSIGHT",
  trading: "EXECUTION",
  analysis: "RESEARCH",
  system: "SYSTEM",
};

/**
 * The document's single H1.
 *
 * It lives in the shell rather than in each page for one reason: every route
 * has loading and refusal states that return early, and those states used to
 * render with no heading at all. A route whose data is down still has to name
 * itself. Pages keep their large section heading as an H2.
 *
 * No dynamic measurement appears here. A live figure in the shell would be a
 * second, differently-aged copy of what the page and the header HUD already
 * show; "CAPITAL NO-GO" is policy, and policy has no age.
 */
export function RouteHeader() {
  const pathname = usePathname() || "/";
  const normalized = pathname.length > 1 ? pathname.replace(/\/$/, "") : pathname;
  const meta = routeMeta(normalized);
  const nav = navItems.find((item) => item.href === normalized);
  const workspace = WORKSPACE_LABEL[nav?.category ?? "main"];

  return (
    <div className="route-head">
      <div className="min-w-0">
        <p className="route-crumb">
          <span>QNA</span>
          <span aria-hidden="true">/</span>
          <span>{workspace}</span>
        </p>
        <h1 className="route-title">{meta.title}</h1>
        <p className="route-purpose">{meta.purpose}</p>
      </div>
      <div className="route-meta">
        <span className="route-path">{normalized}</span>
        <span className="route-capital" title="Capital authorization is a founder decision; policy gate not met">
          CAPITAL NO-GO
        </span>
      </div>
    </div>
  );
}
