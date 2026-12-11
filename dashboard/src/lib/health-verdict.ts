/**
 * The health verdict the dashboard shows for the engine, and for the
 * WebSocket badge beside it.
 *
 * Extracted from the landing page so it can be tested directly. The rule it
 * exists to enforce: three different facts must never share one rendering.
 *
 *   - the backend said healthy              -> ONLINE      (success)
 *   - the backend said something else        -> that verdict (danger)
 *   - the backend did not answer at all      -> UNKNOWN     (warning)
 *
 * The second and third used to be one amber warning, and the first used to be
 * a hardcoded "ONLINE" with a permanent green icon regardless of any of them.
 * Merging "measured a fault" with "never measured" is the specific error here:
 * an operator cannot tell a broken system from a silent one.
 */

export type HealthVariant = "success" | "danger" | "warning";

export interface HealthVerdict {
  variant: HealthVariant;
  color: string;
  label: string;
}

export interface SystemHealthLike {
  status: string;
}

/** The backend's own `status` field, or null when /health never answered. */
export function engineVerdict(
  health: SystemHealthLike | null | undefined,
): HealthVerdict {
  if (!health) {
    return { variant: "warning", color: "text-amber-400", label: "UNKNOWN" };
  }
  if (health.status === "healthy") {
    return { variant: "success", color: "text-emerald-400", label: "ONLINE" };
  }
  // Measured, and not healthy. Name the verdict rather than showing OFFLINE,
  // which reads as "the process is down" -- a different fault entirely.
  return {
    variant: "danger",
    color: "text-red-400",
    label: health.status.replace(/_/g, " ").toUpperCase(),
  };
}

/**
 * The WebSocket badge. `connected` is what the store actually holds; an error
 * means the socket was tried and failed, which is not the same as a socket
 * that was never established.
 */
export function socketVerdict(
  connected: boolean,
  connectionError: string | null | undefined,
): HealthVerdict {
  if (connected) {
    return { variant: "success", color: "text-emerald-400", label: "WS LIVE" };
  }
  if (connectionError) {
    return { variant: "warning", color: "text-amber-400", label: "WS FAILED" };
  }
  return { variant: "warning", color: "text-amber-400", label: "WS OFFLINE" };
}
