import { NextResponse } from "next/server";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { readKillSwitchState } from "@/lib/kill-switch";

// ponytail: minimal status endpoint. Reads local state files; no deps beyond next.
// `next start` runs with cwd=dashboard, but kill-switch state and docs live at
// the repository root. Detect the root instead of manufacturing `dashboard/data`.
const WORKTREE = (() => {
  const cwd = process.cwd();
  if (process.env.QNA_REPO_ROOT) return process.env.QNA_REPO_ROOT;
  if (existsSync(path.join(cwd, "quant_nanggroe"))) return cwd;
  const parent = path.resolve(cwd, "..");
  return existsSync(path.join(parent, "quant_nanggroe")) ? parent : cwd;
})();
const KILL_STATE_FILE =
  process.env.QNA_KILL_SWITCH_STATE_FILE || `${WORKTREE}/data/kill_switch_state.json`;
const GRAPH_HTML =
  process.env.QNA_GRAPH_HTML_PATH || `${WORKTREE}/docs/graph.html`;
const LEDGER_MD =
  process.env.QNA_LEDGER_MD_PATH || `${WORKTREE}/docs/DECISION_LEDGER.md`;

function read(path: string): string | null {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return null;
  }
}

// F44: a missing OR corrupt state file used to return {active:false}, which the
// page renders as "Kill Switch INACTIVE" with a green ShieldCheck. Unreadable is
// not the same as inactive — it is the absence of a measurement, and the one
// state in which the kill switch must never be assumed off. `state_file_readable`
// lets the page render an explicit unknown instead of a reassuring green badge.
function killSwitch() {
  return { ...readKillSwitchState(read(KILL_STATE_FILE)), file_path: KILL_STATE_FILE };
}

function guardConfig() {
  const env = process.env;

  // These MUST be the same env var names, and the same defaults, that
  // `build_default_guard_pipeline` in quant_nanggroe/exchange/guards.py
  // actually reads. They previously were not, and every field on this page
  // was a fiction:
  //
  //   the allowlist name, the blocklist name, and the position-cap name were all
  //   WRONG — the page invented its own three names for the first two and a
  //   fourth for the cap, none of which the guard reads.
  //
  // Setting the old position-cap variable to 7.5 displayed "7.5%" while the
  // guard stayed at its 0.25 default — a limit the operator believed was loose
  // but which was never applied, and a limit the guard was enforcing that the
  // operator could not see.
  //
  // The defaults below are transcribed from guards.py, not invented. See
  // WhitelistGuard.__init__ for why an unset allowlist is `null` and not a
  // symbol list: `_allowed = None` permits EVERY symbol.
  const list = (key: string): string[] | null => {
    const v = env[key];
    if (!v || !v.trim()) return null;
    const parsed = v.split(",").map((x) => x.trim()).filter(Boolean);
    return parsed.length ? parsed : null;
  };

  return {
    // null means "no allowlist configured" — every symbol passes, except
    // anything blocked. The page must say that, not name two symbols.
    allowed_symbols: list("QNA_GUARD_ALLOWED"),
    blocked_symbols: list("QNA_GUARD_BLOCKED") ?? [],
    // `cooldown_seconds or 60.0` in guards.py: a zero/absent cooldown
    // becomes 60, so the effective value is 60 even when unset.
    cooldown: Number(env.QNA_GUARD_COOLDOWN || 60),
    // guards.py:676 `max_position_pct or 0.25` — a fraction, not a percent.
    // The page multiplies by 100 for display.
    max_position_pct: Number(env.QNA_GUARD_MAX_PCT || 0.25),
    // guards.py:677 passes None straight through, and MaxPositionGuard checks
    // `if self._max_notional` — so None/0 means NO notional cap at all.
    max_notional: env.QNA_GUARD_MAX_NOTIONAL ? Number(env.QNA_GUARD_MAX_NOTIONAL) : null,
  };
}

function graphQueue() {
  const html = read(GRAPH_HTML);
  if (!html) return [];
  const m = html.match(/queue:\s*(\[[\s\S]*?\])/);
  if (!m) return [];
  // ponytail: graph.html uses JS object literals (unquoted keys), not strict JSON.
  // DATA block is orchestrator-authored local file (no external input) -> new Function safe.
  try {
    return new Function(`return ${m[1]}`)() as unknown[];
  } catch {
    return [];
  }
}

function lastLedger() {
  const md = read(LEDGER_MD);
  if (!md) return "";
  const lines = md.split(/\r?\n/);
  let last = -1;
  lines.forEach((l, i) => {
    if (l.startsWith("## ")) last = i;
  });
  if (last < 0) return "";
  return lines.slice(last, last + 4).join("\n").trim();
}

export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json({
    kill_switch: killSwitch(),
    guard_config: guardConfig(),
    graph_queue: graphQueue(),
    last_ledger: lastLedger(),
  });
}
