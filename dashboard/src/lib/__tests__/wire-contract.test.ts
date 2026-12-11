/**
 * Wire-contract drift guard.
 *
 * The defect this exists to catch: the dashboard's declared types were allowed
 * to disagree with what the FastAPI routes actually send. A type is a claim
 * about reality, so a wrong claim compiles cleanly and then hands consumers
 * `undefined` at runtime — which renders as a real value. `kill_switch` vs
 * `kill_switch_active` is the worst case: the dashboard was structurally
 * unable to display an engaged kill switch.
 *
 * HOW THIS CHECKS WITHOUT OPENING MT5
 * `quant_nanggroe.api.app` opens a live MT5 session at import time, so the app
 * can never be imported here. Instead this reads the route modules as TEXT and
 * extracts the keys of every dict literal the handler actually returns. That is
 * strictly stronger than a hand-written expectation: renaming a field on
 * EITHER side — a new key added to a `return {...}` in Python, or a member
 * renamed in the TypeScript interface — fails this test.
 */
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
// dashboard/src/lib/__tests__ -> dashboard -> repo root
const REPO = resolve(HERE, "..", "..", "..", "..");
const SRC = resolve(REPO, "dashboard", "src");

const WS_PY = readFileSync(resolve(REPO, "quant_nanggroe/api/routes/ws.py"), "utf8");
const SECURITY_PY = readFileSync(resolve(REPO, "quant_nanggroe/api/routes/security.py"), "utf8");
const WEBSOCKET_TS = readFileSync(resolve(SRC, "lib/websocket.ts"), "utf8");
const API_CLIENT_TS = readFileSync(resolve(SRC, "lib/api-client.ts"), "utf8");

/**
 * Body of a Python `def`/`async def` at module level, brace-matched so nested
 * dict literals stay inside it.
 */
function pythonFunctionBody(source: string, name: string): string {
  const lines = source.split("\n");
  // Payloads are built by ConnectionManager methods (indented), not only by
  // module-level route handlers, so indentation must be tolerated.
  const start = lines.findIndex(
    (l) => new RegExp(`^\\s*(?:async\\s+)?def\\s+${name}\\s*\\(`).test(l),
  );
  if (start === -1) throw new Error(`no python function named ${name}`);
  // Python has no closing brace for a function, so the boundary is the next
  // definition at the SAME indentation. Scanning to any def would truncate a
  // method at the first nested helper.
  const indent = lines[start].match(/^\s*/)![0].length;
  let end = lines.length;
  for (let i = start + 1; i < lines.length; i++) {
    const line = lines[i];
    if (!line.trim() || /^\s*#/.test(line)) continue;
    const at = line.match(/^\s*/)![0].length;
    if (at <= indent && /^(?:@|(?:async\s+)?def\s|class\s)/.test(line.trimStart())) {
      end = i;
      break;
    }
  }
  return lines.slice(start, end).join("\n");
}

/**
 * Keys of every `"key":` inside every `return <dict literal>` of a function.
 * Deliberately reads only return statements: a helper dict built earlier in the
 * body (e.g. security.py's `sev_map`) is not part of the response.
 */
function returnedKeys(source: string, fn: string): Set<string> {
  const body = pythonFunctionBody(source, fn);
  const keys = new Set<string>();
  const re = /\breturn\b/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(body)) !== null) {
    // Slice from `return` to the end of the dict literal that starts there.
    const start = m.index + m[0].length;
    const braceStart = body.indexOf("{", start);
    if (braceStart === -1) continue;
    let depth = 0;
    let end = braceStart;
    for (let j = braceStart; j < body.length; j++) {
      if (body[j] === "{") depth++;
      else if (body[j] === "}" && --depth === 0) {
        end = j;
        break;
      }
    }
    for (const k of body.slice(braceStart, end).matchAll(/"([A-Za-z_][A-Za-z0-9_]*)"\s*:/g)) {
      keys.add(k[1]);
    }
  }
  return keys;
}

/** Members of a TypeScript `interface X { ... }`, index signatures excluded. */
function interfaceMembers(source: string, name: string): Set<string> {
  const open = new RegExp(`(?:export\\s+)?interface\\s+${name}\\s*\\{`).exec(source);
  if (!open) throw new Error(`no interface named ${name} in the client`);
  const start = source.indexOf("{", open.index);
  let depth = 0;
  let end = start;
  for (let j = start; j < source.length; j++) {
    if (source[j] === "{") depth++;
    else if (source[j] === "}" && --depth === 0) {
      end = j;
      break;
    }
  }
  const members = new Set<string>();
  for (const line of source.slice(start, end).split("\n")) {
    const t = line.trim();
    if (t.startsWith("//") || t.startsWith("*") || t.startsWith("/*")) continue;
    const m = /^([A-Za-z_][A-Za-z0-9_]*)(\??)\s*:/.exec(t);
    if (m) members.add(m[1]);
  }
  return members;
}

/** Symmetric difference, with a readable report. */
function drift(declared: Set<string>, actual: Set<string>): string[] {
  return [
    ...[...declared].filter((k) => !actual.has(k)).map((k) => `client declares "${k}" but the route never sends it`),
    ...[...actual].filter((k) => !declared.has(k)).map((k) => `route sends "${k}" but the client does not declare it`),
  ];
}

describe("WSMessage vs ws.py", () => {
  // Each pair is (python payload builder, the interface that must match it).
  const cases: Array<[string, string, string]> = [
    ["_get_regime", "WSRegime", "ws.py:234-263"],
    ["_get_risk", "WSRisk", "ws.py:311-348"],
    ["_get_portfolio", "WSPortfolio", "ws.py:354-381"],
  ];

  for (const [fn, iface, where] of cases) {
    it(`${iface} declares exactly the keys ${fn} returns (${where})`, () => {
      const mismatches = drift(interfaceMembers(WEBSOCKET_TS, iface), returnedKeys(WS_PY, fn));
      expect(mismatches).toEqual([]);
    });
  }

  it("WSMessage routes regime/risk/portfolio through those interfaces, not inline copies", () => {
    // One declaration per shape. An inline copy is how the two drifted apart.
    const msg = interfaceMembers(WEBSOCKET_TS, "WSMessage");
    for (const key of ["price", "regime", "risk", "portfolio"]) {
      expect(msg.has(key)).toBe(true);
    }
    for (const iface of ["WSTicker", "WSRegime", "WSRisk", "WSPortfolio"]) {
      expect(new RegExp(`${iface}\\b`).test(WEBSOCKET_TS), `${iface} is declared but never referenced`).toBe(true);
    }
  });

  it("the price ticker keeps the volume the route sends", () => {
    // ws.py:222-226 builds `result[s] = {...}` rather than returning a
    // literal, so anchor on that assignment instead of the whole body (which
    // also contains logger kwargs like symbol= and error=).
    const body = pythonFunctionBody(WS_PY, "_get_prices");
    const assign = /result\[s\]\s*=\s*\{([\s\S]*?)\n\s{12}\}/.exec(body);
    expect(assign, "could not locate the result[s] dict in _get_prices").not.toBeNull();
    const actual = new Set(
      [...assign![1].matchAll(/"([A-Za-z_][A-Za-z0-9_]*)"\s*:/g)].map((m) => m[1]),
    );
    expect([...actual].sort()).toEqual(["change_24h", "price", "volume"]);
    // `volume` is sent by the server but was absent from the declared ticker,
    // so a consumer reading it got undefined.
    const declared = interfaceMembers(WEBSOCKET_TS, "WSTicker");
    for (const key of actual) expect(declared.has(key), `${key} is sent but not declared`).toBe(true);
  });
});


describe("securityApi vs security.py", () => {
  it("SecurityEventsResponse declares exactly the envelope security_events returns", () => {
    const mismatches = drift(
      interfaceMembers(API_CLIENT_TS, "SecurityEventsResponse"),
      returnedKeys(SECURITY_PY, "security_events"),
    );
    expect(mismatches).toEqual([]);
  });

  it("SecurityEvent declares exactly the row keys security_events returns", () => {
    const mismatches = drift(
      interfaceMembers(API_CLIENT_TS, "SecurityEvent"),
      returnedKeys(SECURITY_PY, "security_events"),
    );
    // The envelope keys live on the parent, not on the row.
    const envelope = ["events", "total", "source"];
    const relevant = mismatches.filter((m) => !envelope.some((e) => m.includes(`"${e}"`)));
    expect(relevant).toEqual([]);
  });

  it("SecurityStatus declares exactly the keys security_status returns", () => {
    const mismatches = drift(
      interfaceMembers(API_CLIENT_TS, "SecurityStatus"),
      returnedKeys(SECURITY_PY, "security_status"),
    );
    expect(mismatches).toEqual([]);
  });

  it("the audit envelope's `source` is a modelled field, not dropped", () => {
    // `source` is the only thing separating "no AuditLogger attached" from
    // "a logger is attached and recorded nothing". Losing it makes an
    // unmeasured system and a measured-silent one indistinguishable.
    expect(interfaceMembers(API_CLIENT_TS, "SecurityEventsResponse").has("source")).toBe(true);
    expect(returnedKeys(SECURITY_PY, "security_events").has("source")).toBe(true);
  });

  it("both source values the route can emit are represented in the union", () => {
    const union = /SecurityEventsSource\s*=\s*([^;]+);/.exec(API_CLIENT_TS);
    expect(union).not.toBeNull();
    const declared = new Set(
      [...(union![1].matchAll(/"([a-z_]+)"/g))].map((m) => m[1]),
    );
    expect([...declared].sort()).toEqual(["audit_logger", "none"]);
  });
});
