"use client";

import { useState, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { Select } from "@/components/ui/select";
import { RISK_PROFILES, type RiskProfileId, loadRiskProfileId, saveRiskProfileId } from "@/lib/risk-profiles";

export function ProfileSwitcher() {
  const [profileId, setProfileId] = useState<RiskProfileId>("conservative");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setProfileId(loadRiskProfileId());
    setMounted(true);
  }, []);

  if (!mounted) {
    return (
      <ChartCard title="Risk Profile" subtitle="preset selection — local only">
        <p className="text-xs text-white/30 py-4 text-center">Loading…</p>
      </ChartCard>
    );
  }

  const profile = RISK_PROFILES[profileId];

  return (
    <ChartCard title="Risk Profile" subtitle="preset selection — local only">
      <div className="space-y-3">
        <Select
          label="Profile"
          value={profileId}
          onChange={(e) => {
            const next = e.target.value as RiskProfileId;
            setProfileId(next);
            saveRiskProfileId(next);
          }}
          options={(Object.keys(RISK_PROFILES) as RiskProfileId[]).map((id) => ({
            value: id,
            label: RISK_PROFILES[id].name,
          }))}
        />
        <div className="grid grid-cols-2 gap-2">
          {[
            { label: "Risk / Trade", value: `${(profile.riskPerTrade * 100).toFixed(2)}%` },
            { label: "Daily Loss Cap", value: `${(profile.dailyLoss * 100).toFixed(0)}%` },
            { label: "Weekly Loss Cap", value: `${(profile.weeklyLoss * 100).toFixed(0)}%` },
            { label: "Max Positions", value: profile.maxPositions.toString() },
            { label: "Min R:R", value: profile.minRr.toFixed(1) },
          ].map((m) => (
            <div key={m.label} className="bbg-cell">
              <p className="text-[9px] text-white/30 mb-0.5">{m.label}</p>
              <p className="text-sm font-mono font-bold text-amber-400">{m.value}</p>
            </div>
          ))}
        </div>
        <p className="text-[10px] text-amber-400/70">
          Stored in localStorage only — not yet applied to the live risk
          engine. Wired via the risk-config endpoint in a later wave.
        </p>
      </div>
    </ChartCard>
  );
}

export default ProfileSwitcher;