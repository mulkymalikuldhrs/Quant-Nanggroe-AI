// Risk profile presets for the sizing tab. conservative/aggressive port
// verbatim from E:\TradeBobbyTerminal\dashboard\profiles\*.json
// (conservative: risk_per_trade_pct 0.5 → 0.005, max_positions 2, min_rr 3.0;
// aggressive: risk_per_trade_pct 2.0 → 0.02, max_positions 7, min_rr 1.5).
// scalp/swing have no source file — local interpolations. daily_loss /
// weekly_loss are not in the source files; 0.01 / 0.03 are the QNA engine
// defaults (engine/risk/constants.py MAX_DAILY_LOSS / MAX_WEEKLY_LOSS).
export interface RiskProfile {
  id: RiskProfileId;
  name: string;
  riskPerTrade: number;
  dailyLoss: number;
  weeklyLoss: number;
  maxPositions: number;
  minRr: number;
}

export type RiskProfileId = "conservative" | "scalp" | "swing" | "aggressive";

export const RISK_PROFILES: Record<RiskProfileId, RiskProfile> = {
  conservative: {
    id: "conservative",
    name: "Conservative",
    riskPerTrade: 0.005,
    dailyLoss: 0.01,
    weeklyLoss: 0.03,
    maxPositions: 2,
    minRr: 3.0,
  },
  scalp: {
    id: "scalp",
    name: "Scalp",
    riskPerTrade: 0.005,
    dailyLoss: 0.01,
    weeklyLoss: 0.03,
    maxPositions: 3,
    minRr: 1.0,
  },
  swing: {
    id: "swing",
    name: "Swing",
    riskPerTrade: 0.01,
    dailyLoss: 0.02,
    weeklyLoss: 0.05,
    maxPositions: 4,
    minRr: 2.0,
  },
  aggressive: {
    id: "aggressive",
    name: "Aggressive",
    riskPerTrade: 0.02,
    dailyLoss: 0.03,
    weeklyLoss: 0.06,
    maxPositions: 7,
    minRr: 1.5,
  },
};

export const DEFAULT_PROFILE_ID: RiskProfileId = "conservative";
const STORAGE_KEY = "qna.riskProfile";

export function isRiskProfileId(v: unknown): v is RiskProfileId {
  return typeof v === "string" && v in RISK_PROFILES;
}

export function loadRiskProfileId(): RiskProfileId {
  if (typeof window === "undefined") return DEFAULT_PROFILE_ID;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return isRiskProfileId(raw) ? raw : DEFAULT_PROFILE_ID;
  } catch {
    return DEFAULT_PROFILE_ID;
  }
}

// localStorage ONLY — no backend mutation. The profile applies to live risk
// config via the risk-config endpoint in a later wave; until then the engine
// never sees this choice.
export function saveRiskProfileId(id: RiskProfileId): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // storage unavailable (private mode) — selection stays session-local
  }
}
