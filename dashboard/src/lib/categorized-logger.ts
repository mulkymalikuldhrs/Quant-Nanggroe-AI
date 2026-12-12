/**
 * Categorized logging contract (master plan §51).
 *
 * Browser-safe: no `node:fs` import. Server writes go through
 * `categorized-logger.server.ts`; client events POST to `/api/logs`.
 *
 *   logs/<category>/<status>/<YYYY-MM-DD>.log
 */

export const LOG_STATUSES = ["OK", "ERROR", "WARN", "INFO", "DEBUG"] as const;
export type LogStatus = (typeof LOG_STATUSES)[number];

const SEGMENT = /^[a-z0-9][a-z0-9_-]*$/;

export class LogCategoryError extends Error {}

export function normalizeCategory(category: string): string {
  if (!category || category.startsWith("/") || category.includes("\\")) {
    throw new LogCategoryError(`invalid category: ${category}`);
  }
  const segments = category.trim().split("/");
  if (segments.some((s) => !s || s === "." || s === "..")) {
    throw new LogCategoryError(`invalid category segment: ${category}`);
  }
  for (const segment of segments) {
    if (!SEGMENT.test(segment)) {
      throw new LogCategoryError(`unsafe category segment: ${segment}`);
    }
  }
  return segments.join("/");
}

export function normalizeStatus(status: string): LogStatus {
  const value = status.trim().toUpperCase() as LogStatus;
  if (!LOG_STATUSES.includes(value)) {
    throw new LogCategoryError(`invalid status: ${status}`);
  }
  return value;
}

const REDACTIONS: Array<[RegExp, string]> = [
  [/\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b/g, "[REDACTED_JWT]"],
  [/\bsk-[A-Za-z0-9_-]{20,}\b/g, "[REDACTED_API_KEY]"],
  [/\bghp_[A-Za-z0-9]{36,}\b/g, "[REDACTED_API_KEY]"],
  [/\bapi_key\s*[=:]\s*['"]?[A-Za-z0-9_-]{8,}['"]?/gi, "[REDACTED_API_KEY]"],
  [/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/g, "[REDACTED_EMAIL]"],
  [/\b(?:\d[ -]?){12,18}\d\b/g, "[REDACTED_CC]"],
  [/\b(?:\d{1,3}\.){3}\d{1,3}\b/g, "[REDACTED_IP]"],
  [/(?<![A-Za-z0-9_-])(?:\+?\d{1,3}[\s\-.]?)?\(?\d{2,4}\)?[\s\-.]?\d{3,4}[\s\-.]?\d{3,4}(?![A-Za-z0-9_-])/g, "[REDACTED_PHONE]"],
];

export function redact(text: string): string {
  return REDACTIONS.reduce((value, [pattern, token]) => value.replace(pattern, token), text);
}

export function formatLogLine(input: {
  category: string;
  status: string;
  event: string;
  fields?: Record<string, unknown>;
  timestamp?: Date;
}): string {
  const category = normalizeCategory(input.category);
  const status = normalizeStatus(input.status);
  const timestamp = (input.timestamp ?? new Date()).toISOString();
  let line = `${timestamp} [${status}] ${category} ${input.event}`;
  if (input.fields && Object.keys(input.fields).length > 0) {
    line += ` ${JSON.stringify(input.fields)}`;
  }
  return redact(line);
}

/** Fire-and-forget browser event. Never throws into the UI path. */
export function logClientEvent(
  category: string,
  status: LogStatus,
  event: string,
  fields: Record<string, unknown> = {},
): void {
  if (typeof window === "undefined" || typeof window.fetch !== "function") return;
  try {
    normalizeCategory(category);
    normalizeStatus(status);
  } catch {
    return;
  }
  void fetch("/api/logs", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ category, status, event, fields }),
    keepalive: true,
  }).catch(() => undefined);
}

/** Log a timeout and ask the server to export today's log bundle. */
export function logClientTimeout(
  category: string,
  event: string,
  seconds: number,
  fields: Record<string, unknown> = {},
): void {
  logClientEvent(category, "ERROR", event, { ...fields, timeout_seconds: seconds });
  if (typeof window === "undefined" || typeof window.fetch !== "function") return;
  void fetch("/api/logs/export", { method: "POST", keepalive: true }).catch(
    () => undefined,
  );
}
