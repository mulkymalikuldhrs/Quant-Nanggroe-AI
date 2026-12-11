import { NextResponse } from "next/server";
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { promisify } from "node:util";
import { dashboardLogRoot, REPO_ROOT } from "@/lib/categorized-logger.server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const run = promisify(execFile);
const lastExport = new Map<string, number>();
const EXPORT_COOLDOWN_MS = 300_000;

function pythonExecutable(): string {
  if (process.env.QNA_PYTHON) return process.env.QNA_PYTHON;
  const local =
    process.platform === "win32"
      ? path.join(REPO_ROOT, ".venv", "Scripts", "python.exe")
      : path.join(REPO_ROOT, ".venv", "bin", "python");
  return existsSync(local) ? local : "python";
}

export async function POST() {
  const day = new Date().toISOString().slice(0, 10);
  const key = `${dashboardLogRoot()}|${day}`;
  const now = Date.now();
  const previous = lastExport.get(key);
  if (previous && now - previous < EXPORT_COOLDOWN_MS) {
    return NextResponse.json({ ok: true, throttled: true });
  }
  lastExport.set(key, now);
  try {
    const { stdout } = await run(
      pythonExecutable(),
      ["qna.py", "--logs", "export", "--date", day],
      {
        cwd: REPO_ROOT,
        env: { ...process.env, QNA_LOG_DIR: dashboardLogRoot() },
        timeout: 60_000,
        windowsHide: true,
      },
    );
    return NextResponse.json({ ok: true, archive: stdout.trim() });
  } catch (error) {
    lastExport.delete(key);
    const message = error instanceof Error ? error.message : String(error);
    return NextResponse.json(
      { ok: false, error: `export failed: ${message}` },
      { status: 500 },
    );
  }
}
