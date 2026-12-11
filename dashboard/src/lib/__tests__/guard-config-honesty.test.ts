/**
 * The QNA Status page must display the guard's REAL configuration.
 *
 * This test exists because it previously did not, and the divergence was total.
 * `guardConfig()` in `src/app/api/qna-status/route.ts` read env var names the
 * guard never reads, and applied defaults the guard never uses:
 *
 *   page read QNA_GUARD_ALLOWED_SYMBOLS   guard reads QNA_GUARD_ALLOWED
 *   page read QNA_GUARD_BLOCKED_SYMBOLS   guard reads QNA_GUARD_BLOCKED
 *   page read QNA_GUARD_MAX_POSITION_PCT  guard reads QNA_GUARD_MAX_PCT
 *   page defaulted allowed_symbols to ["EURUSD.vxc", "XAUUSD.vxc"]
 *   page defaulted max_position_pct to 2.0 and rendered it as a percent
 *   page rendered max_notional 0 as a cap of 0
 *
 * Measured with every env var set to a distinct value, 4 of 5 displayed fields
 * disagreed with the live guard. The worst case: the operator sets
 * QNA_GUARD_MAX_POSITION_PCT=7.5, the page shows "7.5%", and the guard stays at
 * 0.25 — a limit believed relaxed that was never applied, and a limit actually
 * being enforced that the operator cannot see.
 *
 * These tests read the Python guard's source and assert the page agrees with it.
 * They do not import the Next.js route (it pulls in `next/server`, which the
 * vitest node environment does not provide); the function body is read as text
 * and checked against the guard's real env-var names and defaults.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const DASH = join(__dirname, "..", "..", "..");
const routeSrc = readFileSync(join(DASH, "src", "app", "api", "qna-status", "route.ts"), "utf8");
const guardsPy = readFileSync(
  join(DASH, "..", "quant_nanggroe", "exchange", "guards.py"),
  "utf8",
);

describe("the status route reads the env vars the guard actually reads", () => {
  // Each env var name must be read by BOTH sides. A name that appears only in
  // the dashboard is a display of a value the guard never sees.
  const shared = [
    "QNA_GUARD_ALLOWED",
    "QNA_GUARD_BLOCKED",
    "QNA_GUARD_COOLDOWN",
    "QNA_GUARD_MAX_NOTIONAL",
  ];

  for (const name of shared) {
    it(`both sides read ${name}`, () => {
      expect(guardsPy).toContain(name);
      expect(routeSrc).toContain(name);
    });
  }

  it("the position-cap var is the one guards.py:666 reads", () => {
    // guards.py reads QNA_GUARD_MAX_PCT (a fraction). The old page read
    // QNA_GUARD_MAX_POSITION_PCT, which appears NOWHERE in the Python.
    expect(guardsPy).toContain("QNA_GUARD_MAX_PCT");
    expect(routeSrc).toContain("QNA_GUARD_MAX_PCT");
    expect(routeSrc).not.toContain("QNA_GUARD_MAX_POSITION_PCT");
    expect(routeSrc).not.toContain("QNA_GUARD_ALLOWED_SYMBOLS");
    expect(routeSrc).not.toContain("QNA_GUARD_BLOCKED_SYMBOLS");
  });
});

describe("the status route does not invent a default the guard lacks", () => {
  it("does not hardcode an allowlist the guard does not default to", () => {
    // WhitelistGuard.__init__ sets `_allowed = None` when no list is given,
    // and None permits EVERY symbol. Naming two symbols claims a fence that
    // does not exist.
    expect(routeSrc).not.toContain("EURUSD.vxc");
    expect(routeSrc).not.toContain("XAUUSD.vxc");
  });

  it("transcribes the guard's real max_pct default of 0.25", () => {
    // guards.py:666 now reads
    //   `max_position_pct = float(os.getenv("QNA_GUARD_MAX_PCT", 0.25))`
    // The signature default changed from the literal `0.25` to `None` so the
    // env read could actually be reached -- with a literal default the
    // `if x is None` guard could never be true and the env var was dead code.
    // The VALUE the guard falls back to is still 0.25; only its spelling moved.
    expect(guardsPy).toContain('os.getenv("QNA_GUARD_MAX_PCT", 0.25)');
    expect(routeSrc).toContain("QNA_GUARD_MAX_PCT || 0.25");
  });

  it("transcribes the guard's real cooldown default of 60", () => {
    // Same correction: `float(os.getenv("QNA_GUARD_COOLDOWN", 60.0))`. The
    // previous `cooldown_seconds or 60.0` was unreachable for the env var
    // because the parameter already defaulted to the literal 60.0.
    expect(guardsPy).toContain('os.getenv("QNA_GUARD_COOLDOWN", 60.0)');
    expect(routeSrc).toContain("QNA_GUARD_COOLDOWN || 60");
  });

  it("the guard's env reads are reachable, not dead branches", () => {
    // The failure this whole file exists for: a documented override no
    // caller could trigger. A parameter whose default is a literal can never
    // satisfy the `is None` test that precedes its env read, so assert the
    // signature defaults to None instead -- that is what makes the read live.
    const sig = guardsPy.slice(
      guardsPy.indexOf("def build_default_guard_pipeline"),
      guardsPy.indexOf(") -> GuardPipeline", guardsPy.indexOf("def build_default_guard_pipeline")),
    );
    expect(sig).toContain("cooldown_seconds: Optional[float] = None");
    expect(sig).toContain("max_position_pct: Optional[float] = None");
  });

  it("treats an unset notional cap as absent, not as zero", () => {
    // guards.py:401 `if self._max_notional and ...` — a falsy cap disables the
    // check. The route must emit null so the page can say "uncapped".
    expect(guardsPy).toContain("if self._max_notional and new_notional > self._max_notional");
    expect(routeSrc).toContain("max_notional: env.QNA_GUARD_MAX_NOTIONAL");
  });

  it("treats an unset allowlist as absent, not as an empty list", () => {
    // `[]` and `null` are different facts: WhitelistGuard builds
    // `set() if allowed_symbols else None` — both falsy, but the page must
    // distinguish "no allowlist" (permissive) from "empty allowlist".
    expect(guardsPy).toContain("if allowed_symbols else None");
    expect(routeSrc).toContain('const list = (key: string): string[] | null =>');
  });
});

describe("the page renders the guard's units and its absent states", () => {
  const pageSrc = readFileSync(join(DASH, "src", "app", "qna-status", "page.tsx"), "utf8");

  it("multiplies max_position_pct by 100 to display a percentage", () => {
    // The guard stores a FRACTION (docstring: "0.10 = 10%"). The old page
    // appended "%" to the raw value, so a 0.25 cap displayed as "0.25%".
    expect(pageSrc).toContain("gc.max_position_pct * 100");
  });

  it("says a null notional cap is uncapped, not zero", () => {
    // guards.py:401 `if self._max_notional and ...` — a falsy cap means the
    // absolute ceiling is switched OFF. Rendering "0" claims a cap of zero,
    // which is both wrong and dangerously reassuring.
    expect(pageSrc).toContain('maxNotional == null ? "none (uncapped)"');
  });

  it("shows a row when no allowlist is configured", () => {
    // WhitelistGuard with `_allowed = None` permits EVERY symbol. An empty
    // table would read as "nothing can trade"; that is the opposite of the
    // truth and is the more dangerous of the two misreadings.
    expect(pageSrc).toContain("ALL SYMBOLS — no allowlist configured");
  });

  it("does not fall back to an empty allowlist", () => {
    // `gc?.allowed_symbols ?? []` alone would erase the "no allowlist" case.
    expect(pageSrc).toContain("const allowedSymbols = gc?.allowed_symbols ?? null");
  });
});
