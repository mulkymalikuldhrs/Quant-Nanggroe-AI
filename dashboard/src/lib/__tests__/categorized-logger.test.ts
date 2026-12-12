import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  formatLogLine,
  LogCategoryError,
  normalizeCategory,
  normalizeStatus,
  redact,
} from "@/lib/categorized-logger";
import { writeCategorizedLog } from "@/lib/categorized-logger.server";

const roots: string[] = [];

async function tempRoot(): Promise<string> {
  const root = await mkdtemp(path.join(tmpdir(), "qna-ui-logs-"));
  roots.push(root);
  vi.stubEnv("QNA_LOG_DIR", root);
  return root;
}

afterEach(async () => {
  vi.unstubAllEnvs();
  await Promise.all(roots.splice(0).map((root) => rm(root, { recursive: true, force: true })));
});

describe("category contract", () => {
  it("accepts slash categories and rejects traversal", () => {
    expect(normalizeCategory("ui/page")).toBe("ui/page");
    expect(normalizeCategory("backend/strategies")).toBe("backend/strategies");
    for (const bad of ["../escape", "/absolute", "ui/../x", "ui\\button", "ui//button", "UI/Button", ""]) {
      expect(() => normalizeCategory(bad)).toThrow(LogCategoryError);
    }
  });

  it("rejects unknown status", () => {
    expect(normalizeStatus("ok")).toBe("OK");
    expect(() => normalizeStatus("SUCCESS")).toThrow(LogCategoryError);
  });
});

describe("redaction", () => {
  it("removes secrets and personal data before disk", () => {
    const line = redact(
      "email trader@example.com key sk-abcdefghijklmnopqrstuv token eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl ip 10.1.2.3",  // secret-scan-fixture
    );
    expect(line).not.toContain("trader@example.com");
    expect(line).not.toContain("sk-abcdefghijklmnopqrstuv");  // secret-scan-fixture
    expect(line).not.toContain("10.1.2.3");
    expect(line).toContain("[REDACTED_EMAIL]");
    expect(line).toContain("[REDACTED_API_KEY]");
    expect(line).toContain("[REDACTED_JWT]");
  });
});

describe("server writer", () => {
  it("writes matching OK and ERROR daily files in the shared tree", async () => {
    const root = await tempRoot();
    const ok = await writeCategorizedLog({
      category: "ui/page",
      status: "OK",
      event: "page_view",
      fields: { path: "/risk" },
    });
    const error = await writeCategorizedLog({
      category: "ui/page",
      status: "ERROR",
      event: "page_render_failed",
      fields: { error: "boom" },
    });
    const day = new Date().toISOString().slice(0, 10);
    expect(ok).toBe(path.join("ui/page/OK", `${day}.log`));
    expect(error).toBe(path.join("ui/page/ERROR", `${day}.log`));
    const content = await readFile(path.join(root, error), "utf8");
    expect(content).toContain("[ERROR] ui/page page_render_failed");
  });

  it("refuses to escape the log root", async () => {
    await tempRoot();
    await expect(
      writeCategorizedLog({ category: "../../etc", status: "OK", event: "x" }),
    ).rejects.toThrow(LogCategoryError);
  });

  it("formats a stable line with JSON fields", () => {
    const line = formatLogLine({
      category: "ui/button",
      status: "OK",
      event: "button_click",
      fields: { label: "Run" },
      timestamp: new Date("2026-12-04T00:00:00Z"),
    });
    expect(line).toBe('2026-12-04T00:00:00.000Z [OK] ui/button button_click {"label":"Run"}');
  });
});
