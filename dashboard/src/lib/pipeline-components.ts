// The declared shape of the autonomous pipeline, in source order.
//
// This is a STRUCTURAL fact -- what is declared -- and not a health
// check. Nothing probes these stages at runtime; no telemetry endpoint
// exists for them. A page that renders a stage chip as if it were live is
// asserting a measurement nobody made, so the distinction is stated at
// every place the count or the list is shown.
//
// Lives here rather than in the pipeline page so the landing page can
// read the count without importing a whole route module.

import {
  Activity,
  Brain,
  Cpu,
  DollarSign,
  Download,
  Filter,
  GitBranch,
  RefreshCw,
  ScrollText,
  Shield,
  ShieldAlert,
  Terminal,
  Users,
} from "lucide-react";

export const PIPELINE_COMPONENTS = [
  {
    id: "data_fetch", name: "Data Fetch", stage: 1, icon: Download,
    description: "OHLCV + market data from yfinance / MT5 / data providers",
    status: "defined" as const,
    config: { sources: ["yfinance", "MT5", "DataProviderManager"], cache_ttl: 300, fallback_enabled: true },
  },
  {
    id: "regime_detection", name: "Regime Detection", stage: 2, icon: Activity,
    description: "HMM-based market regime detection (trending, ranging, volatile, crisis, recovery)",
    status: "defined" as const,
    config: { method: "HMM", lookback: 100, min_confidence: 0.35 },
  },
  {
    id: "aihf_bridge", name: "AIHF Bridge", stage: 3, icon: Brain,
    description: "20 AI agents vote on market direction",
    status: "defined" as const,
    config: { agents: 20, override_threshold: 0.6, min_consensus: 0.3 },
  },
  {
    id: "strategy_loading", name: "Strategy + Genes", stage: 4, icon: GitBranch,
    description: "Auto-discover strategies + MUE-X evolved genes",
    status: "defined" as const,
    config: { auto_discover: true, gene_loader: true },
  },
  {
    id: "regime_filter", name: "RegimeFilter", stage: 5, icon: Filter,
    description: "Filters strategies by regime compatibility (min 0.35)",
    status: "defined" as const,
    config: { min_compatibility: 0.35, enabled: true },
  },
  {
    id: "ensemble_voting", name: "Ensemble Voting", stage: 6, icon: Users,
    description: "Regime-weighted voting across strategies",
    status: "defined" as const,
    config: { weights: "regime_based", max_candidates: 15, min_consensus: 0.3 },
  },
  {
    id: "council_debate", name: "Council Debate", stage: 7, icon: Users,
    description: "Multi-agent council debate when confidence < threshold",
    status: "defined" as const,
    config: { debate_threshold: 0.6, council_size: 5, debate_rounds: 3 },
  },
  {
    id: "risk_check", name: "Risk Check", stage: 8, icon: Shield,
    description: "9-gate RiskManager: KillSwitch, CooldownGuard, ATR sizing",
    status: "defined" as const,
    config: { kill_switch: true, max_risk_per_trade: 0.01, cooldown_minutes: 5, max_positions: 3 },
  },
  {
    id: "final_decider", name: "Final Decider", stage: 9, icon: ShieldAlert,
    description: "One Final Veto — portfolio + risk + kelly + SL/TP",
    status: "defined" as const,
    config: { min_confidence: 0.6, min_rr_ratio: 2.5, kelly_fraction: 0.25, min_regime_compat: 0.35 },
  },
  {
    id: "execution", name: "Execution (MT5/Paper)", stage: 10, icon: Terminal,
    description: "MT5 live execution or Paper mode",
    status: "defined" as const,
    config: { mode: "paper", broker: "MT5", slippage: 0.001, order_type: "MARKET" },
  },
  {
    id: "strategy_logger", name: "Strategy Logger", stage: 11, icon: ScrollText,
    description: "Logs EVERY triggered strategy",
    status: "defined" as const,
    config: { log_dir: "data", log_all_signals: true, log_format: "json" },
  },
  {
    id: "pnl_evaluator", name: "PnL Evaluator", stage: 12, icon: DollarSign,
    description: "Closed-PnL evaluation → fine-tune trigger",
    status: "defined" as const,
    config: { stats_dir: "data/strategy_stats", min_trades_for_eval: 3, fine_tune_win_rate: 0.4, fine_tune_sharpe: 0.5 },
  },
  {
    id: "evolve", name: "Evolve & Repeat", stage: 13, icon: RefreshCw,
    description: "Self-correcting loop — lessons recorded → auto-improve",
    status: "defined" as const,
    config: { self_correction: true, lesson_path: "data/lessons.json", auto_repeat: true },
  },
  {
    id: "hf_standalone", name: "Hedge Fund (Standalone)", stage: 14, icon: Cpu,
    description: "Original standalone — now bridged as signal provider",
    status: "bridged" as const,
    config: { file: "hedge_fund.py", lines: 6693, status: "bridge_active", paper_only: true },
  },
];
