/**
 * One place that states what each operator route is FOR.
 *
 * The purpose line is deliberately a job description, not a feature list:
 * a route whose panel is unavailable still tells the operator what they came
 * here to decide. Keep these honest — "live" belongs only on a route whose
 * numbers come from a running backend probe.
 */
export interface RouteMeta {
  title: string;
  purpose: string;
}

export const ROUTE_META: Record<string, RouteMeta> = {
  "/": {
    title: "Dashboard",
    purpose: "One screen for capital state, open risk, the research pipeline and feed health.",
  },
  "/assistant": {
    title: "Assistant",
    purpose: "Ask the local operator copilot; every answer is advisory, never an order path.",
  },

  // ── Oversight ────────────────────────────────────────────────────
  "/monitor": {
    title: "Monitor",
    purpose: "Liveness of the API, scheduler and agents — is anything running at all?",
  },
  "/qna-status": {
    title: "QNA Status",
    purpose: "Constitutional state: permission, halt, admission and the gates that decide them.",
  },
  "/runtime": {
    title: "Runtime",
    purpose: "Process probes: component health with remediation, readiness, liveness and metrics.",
  },
  "/scheduler": {
    title: "Scheduler",
    purpose: "Start or stop the signal cycle, set the interval, and read the last run outcome.",
  },
  "/events": {
    title: "Events",
    purpose: "The system's recent operational events, newest first, with their source.",
  },
  "/projection": {
    title: "Projection",
    purpose: "Forward scenarios under stated assumptions — a model output, not a forecast.",
  },
  "/notifications": {
    title: "Notifications",
    purpose: "Alerts raised by the backend, and whether they were delivered.",
  },
  "/brokers": {
    title: "Brokers",
    purpose: "Which broker adapters exist, which one is bound, and each one's health.",
  },

  // ── Execution ────────────────────────────────────────────────────
  "/trading": {
    title: "Trading",
    purpose: "The order path: send, gate outcome, fill state and the refusal reason.",
  },
  "/trading/history": {
    title: "Trade History",
    purpose: "Closed and open trades as journalled; unresolved exits stay unresolved.",
  },
  "/portfolio": {
    title: "Portfolio",
    purpose: "Cross-broker equity, exposure and allocation, with the reading's age.",
  },
  "/risk": {
    title: "Risk",
    purpose: "Measured tail risk against the constitutional limits that bind it.",
  },
  "/orderflow": {
    title: "Order Flow",
    purpose: "Order intent to broker acknowledgement, including rejected and unknown states.",
  },
  "/market": {
    title: "Market",
    purpose: "Quotes, candles and regime for the instruments under watch.",
  },
  "/signals": {
    title: "Signals",
    purpose: "Strategy signals as emitted — before any gate, order or size decision.",
  },
  "/screener": {
    title: "Screener",
    purpose: "Filter the instrument universe down to candidates worth a closer look.",
  },
  "/candle-monitor": {
    title: "Candle Monitor",
    purpose: "Candle formation and pattern state per instrument, with stale data marked.",
  },
  "/accounts": {
    title: "Accounts",
    purpose: "Every account QNA has seen; tradability is policy verdict AND operator flag.",
  },
  "/terminal": {
    title: "Terminal",
    purpose: "Dense quote and position blotter for the operator who wants the raw grid.",
  },
  "/control": {
    title: "Control Panel",
    purpose: "Operator controls: profile, preview mode and the sanctioned kill switch.",
  },

  // ── Research ─────────────────────────────────────────────────────
  "/pipeline": {
    title: "Pipeline",
    purpose: "Research stages from intake to admission, and which stage is blocked.",
  },
  "/agents": {
    title: "Agents",
    purpose: "Agent registry and lifecycle; agents advise, they hold no capital authority.",
  },
  "/strategies": {
    title: "Strategies",
    purpose: "The strategy registry, lifecycle stage and the evidence behind each stage.",
  },
  "/backtest": {
    title: "Backtest",
    purpose: "Historical simulation with its sample window, costs and provenance.",
  },
  "/walkforward": {
    title: "Walk-Forward",
    purpose: "Out-of-sample folds and registry promotion evidence, fold by fold.",
  },
  "/factors": {
    title: "Factors",
    purpose: "Factor zoo coverage; per-factor return evidence exists only if wired.",
  },
  "/evolution": {
    title: "Evolution",
    purpose: "Self-improvement proposals and their sandbox results — advisory only.",
  },
  "/macro": {
    title: "Macro / FedWatch",
    purpose: "Macro releases and rate expectations as context, not as a signal source.",
  },
  "/committee": {
    title: "Committee",
    purpose: "Multi-agent review of a proposal; votes are recorded, promotion is human.",
  },
  "/evaluator": {
    title: "Evaluator",
    purpose: "Strategy fitness scores and the metric set they were computed from.",
  },
  "/vector": {
    title: "Vector",
    purpose: "Semantic memory index: what the system can recall, and from where.",
  },
  "/memory": {
    title: "Memory",
    purpose: "Stored research memory and provenance; recall is not evidence.",
  },
  "/colony": {
    title: "Colony",
    purpose: "Agent colony topology and task assignment across the swarm.",
  },
  "/data-pipeline": {
    title: "Data Pipeline",
    purpose: "Ingest, quality and provenance: whether the data underneath is trustworthy.",
  },
  "/autonomous": {
    title: "Autonomous",
    purpose: "The self-loop's status, cycle history and the authority it does NOT hold.",
  },

  // ── System ───────────────────────────────────────────────────────
  "/architecture": {
    title: "Architecture",
    purpose: "Module and dependency map generated from the code, not drawn by hand.",
  },
  "/security": {
    title: "Security",
    purpose: "Auth mode, secret handling and the security controls actually enforced.",
  },
  "/channels": {
    title: "Channels",
    purpose: "Outbound notification channels and their delivery state.",
  },
  "/tools": {
    title: "Tools",
    purpose: "Tools exposed to agents, with the permission boundary each one sits behind.",
  },
  "/config": {
    title: "Config",
    purpose: "Every editable runtime setting: credentials, risk limits, providers, channels and appearance.",
  },
  "/config/files": {
    title: "Config Files",
    purpose: "Raw YAML/JSON config files with explicit redaction and schema warnings.",
  },
  "/logs": {
    title: "Logs & Activity",
    purpose: "Live WebSocket activity beside the backend log tail, filtered by severity.",
  },
  "/api-explorer": {
    title: "API Explorer",
    purpose: "Every operation in the live OpenAPI schema, invocable with explicit inputs.",
  },
  "/export": {
    title: "Export",
    purpose: "Download the evidence artefacts the backend can produce, and nothing invented.",
  },
};

export function routeMeta(pathname: string): RouteMeta {
  if (ROUTE_META[pathname]) return ROUTE_META[pathname];
  const tail = pathname.split("/").filter(Boolean).pop() ?? "Dashboard";
  const title = tail
    .split("-")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
  return {
    title,
    purpose: "No route description is registered for this path yet.",
  };
}
