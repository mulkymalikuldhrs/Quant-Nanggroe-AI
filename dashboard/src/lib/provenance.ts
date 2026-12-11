import { readFileSync, existsSync, statSync } from "fs";

/**
 * Provenance for handlers that read a local file instead of the live backend.
 *
 * A file-backed route can only ever report the state that was last written to
 * disk. That is a real limitation, and without saying so the page looks exactly
 * as current as a live one: if the daemon stops, the feed still renders, still
 * carries plausible timestamps, and is silently stale.
 *
 * Every such handler therefore returns a `provenance` block describing what it
 * actually read and how old that reading is. The page renders it, so "current"
 * is never implied for a snapshot.
 *
 * Note the rule this does NOT break: a measured zero is still a measured zero.
 * `age_seconds` describes the reading, not the data — an empty file that was
 * written a second ago is genuinely "0 notifications, as of 1s ago", and that is
 * a different statement from "we do not know how many notifications there are".
 */

export type ProvenanceSource = "live" | "file" | "proxy";

export interface Provenance {
  /** Where the payload came from. */
  source: ProvenanceSource;
  /** The file that was read, when source is "file". */
  file?: string;
  /** ISO timestamp of the file's last write, when source is "file". */
  written_at?: string;
  /** Seconds between that write and this response. */
  age_seconds?: number;
  /**
   * True when the reading is old enough that it should not be presented as
   * current. Callers choose their own threshold; this only reports the fact.
   */
  stale: boolean;
  /** Human-readable explanation, so a page never has to invent one. */
  note: string;
}

/** Readings older than this are flagged. A minute is generous for a daemon write. */
export const DEFAULT_STALE_AFTER_SECONDS = 60;

function isoOrNull(ms: number): string | null {
  try {
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
  } catch {
    return null;
  }
}

/**
 * Describe a file-backed reading.
 *
 * Returns a provenance block with `stale: true` when the file could not be
 * stat'd at all, so an unreadable reading is never presented as fresh.
 */
export function readProvenance(
  file: string,
  staleAfterSeconds: number = DEFAULT_STALE_AFTER_SECONDS,
): Provenance {
  let mtimeMs: number | null = null;
  try {
    if (existsSync(file)) {
      mtimeMs = statSync(file).mtimeMs;
    }
  } catch {
    mtimeMs = null;
  }

  if (mtimeMs === null) {
    return {
      source: "file",
      file,
      stale: true,
      note:
        "This page reads a local state file, not the live backend. The file " +
        "could not be read, so nothing here is current.",
    };
  }

  const ageSeconds = Math.max(0, (Date.now() - mtimeMs) / 1000);
  const stale = ageSeconds > staleAfterSeconds;
  const writtenAt = isoOrNull(mtimeMs);

  const ageText =
    ageSeconds < 90
      ? `${Math.round(ageSeconds)}s ago`
      : ageSeconds < 5400
        ? `${Math.round(ageSeconds / 60)} min ago`
        : `${Math.round(ageSeconds / 3600)} h ago`;

  return {
    source: "file",
    file,
    written_at: writtenAt ?? undefined,
    age_seconds: Math.round(ageSeconds),
    stale,
    note: stale
      ? `Read from a local state file last written ${ageText}. The daemon ` +
        "may have stopped — this is a snapshot, not a live reading."
      : `Read from a local state file last written ${ageText}.`,
  };
}


/** Attach provenance to a successful payload. */
export function withProvenance<T extends object>(
  payload: T,
  provenance: Provenance,
): T & { provenance: Provenance } {
  return { ...payload, provenance };
}