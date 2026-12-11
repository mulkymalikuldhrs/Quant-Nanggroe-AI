/**
 * A file-backed page must not look live when it is not.
 *
 * Two routes here read a local state file rather than the live backend:
 * `/api/notifications` and `/api/candle-monitor`. Before this work, both
 * returned well-formed payloads with no indication of age, so a daemon that
 * had been stopped for hours still produced a page with plausible timestamps and
 * counts. The candle-monitor case was sharper still: a missing or unparsable
 * state file returned `total_events: 0, running: false` — byte-identical to a
 * scheduler that had legitimately never run.
 *
 * These tests pin the distinction. They write real temp files so the staleness
 * arithmetic is exercised against actual mtimes, not a stub.
 */

import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { mkdtempSync, writeFileSync, rmSync, utimesSync } from "fs";
import { tmpdir } from "os";
import { join } from "path";

import { readProvenance, withProvenance, DEFAULT_STALE_AFTER_SECONDS } from "@/lib/provenance";

/** Write a file and backdate it so its age is deterministic. */
function writeAged(path: string, contents: string, ageSeconds: number): void {
  writeFileSync(path, contents, "utf-8");
  const when = (Date.now() - ageSeconds * 1000) / 1000;
  utimesSync(path, when, when);
}

describe("readProvenance", () => {
  let dir: string;

  beforeEach(() => {
    dir = mkdtempSync(join(tmpdir(), "qna-prov-"));
  });

  afterEach(() => {
    rmSync(dir, { recursive: true, force: true });
  });

  it("marks a just-written file as fresh", () => {
    const file = join(dir, "state.json");
    writeAged(file, "{}", 2);

    const p = readProvenance(file);

    expect(p.stale).toBe(false);
    expect(p.source).toBe("file");
    expect(p.file).toBe(file);
  });

  it("marks an old file as stale", () => {
    const file = join(dir, "state.json");
    writeAged(file, "{}", DEFAULT_STALE_AFTER_SECONDS * 20);

    expect(readProvenance(file).stale).toBe(true);
  });

  it("never presents a missing file as fresh", () => {
    // The critical case: an absent state file is exactly what a stopped daemon
    // looks like. It must never come back looking current.
    const p = readProvenance(join(dir, "does-not-exist.json"));

    expect(p.stale).toBe(true);
    expect(p.written_at).toBeUndefined();
    expect(p.age_seconds).toBeUndefined();
    expect(p.note).toMatch(/nothing here is current/i);
  });

  it("reports the age it measured", () => {
    const file = join(dir, "state.json");
    writeAged(file, "{}", 120);

    const p = readProvenance(file);

    expect(p.age_seconds).toBeGreaterThanOrEqual(115);
    expect(p.age_seconds).toBeLessThan(200);
  });

  it("honours a caller-supplied threshold", () => {
    const file = join(dir, "state.json");
    writeAged(file, "{}", 300);

    expect(readProvenance(file, 60).stale).toBe(true);
    expect(readProvenance(file, 600).stale).toBe(false);
  });
});

describe("withProvenance", () => {
  it("attaches provenance without disturbing a measured zero", () => {
    // The repo rule: unmeasured renders as an em dash, a measured 0 renders 0.
    // Provenance annotates the reading — it must never turn a real 0 into
    // absent, which would misrepresent a genuinely empty state file.
    const payload = { notifications: [], stats: { total: 0, trades: 0 } };

    const out = withProvenance(payload, readProvenance(join(tmpdir(), "nope.json")));

    expect(out.stats.total).toBe(0);
    expect(out.notifications).toEqual([]);
    expect(out.provenance.stale).toBe(true);
  });
});