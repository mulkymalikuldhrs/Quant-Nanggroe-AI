import { AlertTriangle, CheckCircle2 } from "lucide-react";

import { cn } from "@/lib/utils";
import type { Provenance } from "@/lib/provenance";

/**
 * Freshness banner for file-backed readings.
 *
 * A file-backed page can only report what was last written to disk. Without
 * this banner a daemon that stopped hours ago still renders with plausible
 * timestamps and looks live. The badge never hides a measured count; it states
 * how old the reading is.
 */
export function ProvenanceBadge({
  provenance,
  className,
}: {
  provenance: Provenance;
  className?: string;
}) {
  const stale = provenance.stale;
  return (
    <div
      role="status"
      data-provenance-source={provenance.source}
      data-provenance-stale={stale ? "true" : "false"}
      className={cn(
        "rounded-lg border p-3 text-xs",
        stale
          ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
          : "border-border/50 bg-white/[0.02] text-muted-foreground",
        className,
      )}
    >
      <span className="inline-flex items-center gap-1.5 font-medium">
        {stale ? (
          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        {stale ? "Snapshot — not live" : "Fresh"}
      </span>
      <span className="ml-2">{provenance.note}</span>
    </div>
  );
}
