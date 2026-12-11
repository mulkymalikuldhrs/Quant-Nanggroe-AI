/**
 * Server-only writer for the §51 log tree.
 *
 * The browser must never send an already-formatted line: the server validates
 * the category/status pair and redacts before touching disk.
 */

import { appendFile, mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import {
  formatLogLine,
  normalizeCategory,
  normalizeStatus,
} from "@/lib/categorized-logger";

const WORKTREE = (() => {
  if (process.env.QNA_REPO_ROOT) return process.env.QNA_REPO_ROOT;
  const cwd = process.cwd();
  if (existsSync(path.join(cwd, "quant_nanggroe"))) return cwd;
  const parent = path.resolve(cwd, "..");
  return existsSync(path.join(parent, "quant_nanggroe")) ? parent : cwd;
})();

export const REPO_ROOT = WORKTREE;

export function dashboardLogRoot(): string {
  return process.env.QNA_LOG_DIR
    ? path.resolve(process.env.QNA_LOG_DIR)
    : path.join(WORKTREE, "logs");
}

export interface LogInput {
  category: string;
  status: string;
  event: string;
  fields?: Record<string, unknown>;
}

export async function writeCategorizedLog(input: LogInput): Promise<string> {
  const category = normalizeCategory(input.category);
  const status = normalizeStatus(input.status);
  if (!input.event || input.event.length > 500) {
    throw new Error("event must be a non-empty string <= 500 chars");
  }
  const root = dashboardLogRoot();
  const day = new Date().toISOString().slice(0, 10);
  const directory = path.join(root, ...category.split("/"), status);
  const file = path.join(directory, `${day}.log`);
  const relative = path.relative(root, file);
  if (relative.startsWith("..") || path.isAbsolute(relative)) {
    throw new Error("log path escaped the log root");
  }
  await mkdir(directory, { recursive: true });
  await appendFile(file, `${formatLogLine(input)}\n`, "utf8");
  return path.join(category, status, `${day}.log`);
}
