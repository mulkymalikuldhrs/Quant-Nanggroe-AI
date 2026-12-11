export type KillSwitchReading = {
  active: boolean | null;
  state_file_readable: boolean;
};

/**
 * Interpret a persisted kill-switch state file.
 *
 * Schema v2 (live) nests the global switch under `global`; the legacy shape
 * used a top-level `status`. Both are accepted. A missing or unparseable file
 * is "unknown", never "inactive" — the one state in which the switch must not
 * be assumed off.
 */
export function readKillSwitchState(raw: string | null): KillSwitchReading {
  const unknown: KillSwitchReading = { active: null, state_file_readable: false };
  if (!raw) return unknown;
  try {
    const s = JSON.parse(raw);
    const status = typeof s?.global?.status === "string" ? s.global.status : s?.status;
    if (typeof status !== "string") return unknown;
    return { active: status === "active", state_file_readable: true };
  } catch {
    return unknown;
  }
}
