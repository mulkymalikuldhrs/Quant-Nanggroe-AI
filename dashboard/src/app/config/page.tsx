"use client";
export const dynamic = "force-dynamic";

import React, { useState, useCallback, useEffect } from "react";
import { ChartCard } from "@/components/shared/chart-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { ScrollArea } from "@/components/ui/scroll-area";
import { apiRequest, channelsApi, configApi, healthApi, llmProvidersApi, resolveApiBase } from "@/lib/api-client";
import { RISK_PROFILES } from "@/lib/risk-profiles";
import {
  FONT_SIZE_OPTIONS, DENSITY_OPTIONS,
  setFontSize as persistFontSize, setDensity as persistDensity,
  storedFontSize, storedDensity,
  type FontSizeId, type DensityId,
} from "@/lib/appearance";
import { useTheme } from "@/components/providers/theme-provider";
import type { LlmProviderSettings, LlmProviderProbe, SystemHealthResponse } from "@/lib/api-client";
import { ErrorBoundary } from "@/components/shared/error-boundary";

import {
  Settings,
  Key,
  Shield,
  Bot,
  Server,
  Eye,
  EyeOff,
  Save,
  Plus,
  Trash2,
  Link,
  Check,
  X,
  RefreshCw,
  Activity,
  AlertTriangle,
  Sun,
  Moon,
  Monitor,
  Database,
} from "lucide-react";

// Live endpoints the dashboard can read read-only. Probe is deliberately
// three-state (loading / ok / error): an absent answer renders as PROBE…,
// never as a green zero — a failed probe and a pending probe must not look
// the same, and neither may look like good news.
type Probe = { state: "loading" | "ok" | "error"; detail: string } | null;

const SOURCES: { id: string; label: string; path: string }[] = [
  { id: "system-health", label: "System Health", path: "/health" },
  { id: "risk-config", label: "Risk Config", path: "/api/risk-config" },
  { id: "credentials", label: "Credentials", path: "/api/credentials" },
  { id: "market-price", label: "Market Price", path: "/api/market/price/EURUSD" },
  { id: "positions", label: "Positions", path: "/api/trading/positions" },
];

interface ApiKeyEntry {
  id: string; name: string; key?: string; secret?: string;
  has_key?: boolean; key_last4?: string;
  status: "connected" | "disconnected" | "error"; lastUsed?: string;
}

interface BrokerEntry {
  id: string; name: string; type: string;
  login: string; password?: string; server: string;
  has_password?: boolean; password_last4?: string;
  leverage: string; status: string; accountType?: string;
}

interface ExchangeEntry {
  id: string; name: string; type: string;
  apiKey?: string; secret?: string; status: string;
  has_apiKey?: boolean; apiKey_last4?: string;
  has_secret?: boolean; secret_last4?: string;
}

interface LlmKeyEntry {
  id: string; provider: string; key?: string; status: string;
  has_key?: boolean; key_last4?: string;
}

// Advisory-only risk keys: visible in the UI but NOT live-editable — the backend
// PUT /api/risk-config rejects them 400 (_NON_EDITABLE_KEYS) because the
// execution gate never reads them (agent-level advisory constants only).
const ADVISORY_KEYS_NOTE: Record<string, string> = {
  minRiskReward: "agent-level advisory — not enforced by execution gate",
  maxCorrelatedPositions: "agent-level advisory — not enforced by execution gate",
};

// Strip advisory keys before PUT so a delete never 400-surprises when stored
// overrides contain legacy advisory keys (backend rejects them anywhere in
// the payload — top-level _NON_EDITABLE_KEYS + per-override allowlist).
const stripAdvisoryKeys = (
  m: Record<string, Record<string, number>>,
): Record<string, Record<string, number>> =>
  Object.fromEntries(
    Object.entries(m).map(([k, ov]) => [
      k,
      Object.fromEntries(Object.entries(ov).filter(([rk]) => !(rk in ADVISORY_KEYS_NOTE))),
    ]),
  );

/** GET /api/risk-config. Fields mirror what this page actually reads. */
interface JsonSchemaProperty {
  title?: string;
  type?: string;
  default?: unknown;
  description?: string;
  items?: { type?: string };
}
interface ConfigSchemaResponse {
  title?: string;
  description?: string;
  properties?: Record<string, JsonSchemaProperty>;
}
interface RiskConfigResponse {
  maxRiskPerTrade?: number;
  maxDailyLoss?: number;
  maxWeeklyLoss?: number;
  maxDrawdown?: number;
  maxPositionSize?: number;
  maxLeverage?: number;
  maxDailyTrades?: number;
  minRiskReward?: number;
  maxCorrelatedPositions?: number;
  minCommitteeConfidence?: number;
  perSymbol?: Record<string, Record<string, number>>;
  perRegime?: Record<string, Record<string, number>>;
}

function SettingsContent() {
  const [showKeys, setShowKeys] = useState<Record<string, boolean>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [saveMsg, setSaveMsg] = useState<{ok: boolean; text: string} | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [configCheck, setConfigCheck] = useState<{ valid: boolean; errors: string[] } | null>(null);
  const [configCheckError, setConfigCheckError] = useState<string | null>(null);
  const [configSchema, setConfigSchema] = useState<ConfigSchemaResponse | null>(null);
  const [effectiveConfig, setEffectiveConfig] = useState<Record<string, unknown> | null>(null);
  const [schemaError, setSchemaError] = useState<string | null>(null);

  const [apiKeys, setApiKeys] = useState<ApiKeyEntry[]>([]);
  const [brokers, setBrokers] = useState<BrokerEntry[]>([]);
  const [exchanges, setExchanges] = useState<ExchangeEntry[]>([]);
  const [llmKeys, setLlmKeys] = useState<LlmKeyEntry[]>([]);
  // Telegram channel credentials live in credentials.json, never config.yaml.
  // A blank token on save means "keep the stored one" (the GET is masked).
  const [telegram, setTelegram] = useState<{
    bot_token: string;
    chat_id: string;
    allowed_chat_ids: string;
    has_token: boolean;
    token_last4: string;
  }>({ bot_token: "", chat_id: "", allowed_chat_ids: "", has_token: false, token_last4: "" });
  const [bridgeState, setBridgeState] = useState<{ running: boolean; verified: boolean; configured: boolean } | null>(null);
  const [riskLimits, setRiskLimits] = useState<Record<string, number>>({});
  // Editing limits is only safe when the live values were actually read.
  // A failed GET used to leave `{}`, render every input as `?? 0`, and let one
  // Save PUT those zeros into the engine while reporting success.
  const [riskConfigStatus, setRiskConfigStatus] = useState<"loading" | "ready" | "error">("loading");
  const [perSymbol, setPerSymbol] = useState<Record<string, Record<string, number>>>({});
  const [newPerSymbol, setNewPerSymbol] = useState<{ symbol: string; key: string; value: string }>({ symbol: "", key: "maxRiskPerTrade", value: "" });
  const [perRegime, setPerRegime] = useState<Record<string, Record<string, number>>>({});
  const [newPerRegime, setNewPerRegime] = useState<{ regime: string; key: string; value: string }>({ regime: "trending", key: "maxRiskPerTrade", value: "" });
  // The real controls are read-only facts, so they come from the health
  // endpoint rather than from a settings file this page writes. Null means the
  // endpoint did not answer, which is not the same as it saying "false".
  const [systemHealth, setSystemHealth] = useState<SystemHealthResponse | null>(null);
  const [resetting, setResetting] = useState(false);
  const [resetResult, setResetResult] = useState<{ ok: boolean; text: string } | null>(null);

  // Per-agent model assignment is not reported by any endpoint, so this starts
  // empty. It was previously seeded with 11 invented ids (research/market_intel/
  // portfolio/... -> gpt-4o, claude-3.5-sonnet) and rendered as the live model
  // configuration. `setAgentModels` was never called from `load()`, so the
  // literal was the only source and the panel showed fiction.
  const [agentModels, setAgentModels] = useState<Record<string, string>>({});

  // ── Appearance (theme / font size / density) ──────────────────────
  const { theme, resolved, setTheme } = useTheme();
  const [fontSize, setFontSizeState] = useState<FontSizeId>("normal");
  const [density, setDensityState] = useState<DensityId>("comfortable");

  // ── Client API credential ─────────────────────────────────────────
  // Stored only in this browser. The dashboard server never reads it.
  const [apiKeyDraft, setApiKeyDraft] = useState("");
  const [apiKeySet, setApiKeySet] = useState(false);
  const [apiKeyVisible, setApiKeyVisible] = useState(false);

  // ── Backend API base override ─────────────────────────────────────
  // Only localhost/same-origin values are honored by resolveApiBase(); the
  // LLM provider URL is a separate server-side setting above.
  const [apiBaseDraft, setApiBaseDraft] = useState("");
  const [apiBase, setApiBase] = useState("");
  const [apiTest, setApiTest] = useState<{ state: "loading" | "ok" | "error"; msg: string } | null>(null);

  // ── LLM provider (backend settings file) ──────────────────────────
  // This is the key agents/council/evolution actually use. Unlike the
  // browser-local API override above, it persists on the server.
  const [providerSettings, setProviderSettings] = useState<LlmProviderSettings | null>(null);
  const [providerDraft, setProviderDraft] = useState({ provider: "openai", model: "", base_url: "", timeout_seconds: 60 });
  const [providerKeyDraft, setProviderKeyDraft] = useState("");
  const [providerProbe, setProviderProbe] = useState<LlmProviderProbe | null>(null);
  const [providerBusy, setProviderBusy] = useState<"loading" | "saving" | "testing" | null>(null);
  const [providerError, setProviderError] = useState("");

  // ── Data-source probes ────────────────────────────────────────────
  const [probes, setProbes] = useState<Record<string, Probe>>({});
  const [probing, setProbing] = useState(false);

  // ── Danger zone ───────────────────────────────────────────────────
  const [confirmWipe, setConfirmWipe] = useState(false);

  useEffect(() => {
    setFontSizeState(storedFontSize());
    setDensityState(storedDensity());
    try {
      const stored = localStorage.getItem("qna-api-key");
      if (stored) {
        setApiKeySet(true);
        setApiKeyDraft(stored);
      }
    } catch {}
    try {
      const stored = localStorage.getItem("qna-api-base-url");
      if (stored) {
        setApiBase(stored.replace(/\/+$/, ""));
        setApiBaseDraft(stored);
      }
    } catch {}
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveApiKey = () => {
    const v = apiKeyDraft.trim();
    try {
      if (v) localStorage.setItem("qna-api-key", v);
      else localStorage.removeItem("qna-api-key");
    } catch {}
    setApiKeySet(Boolean(v));
    setApiKeyDraft("");
  };

  // The test hits `{base}/health` — the same root the FastAPI app registers —
  // with a 6s timeout. "ok" means the base is reachable; it says nothing
  // about which model backend is wired, that is LLM Keys above.
  const testApiBase = async () => {
    const base = apiBaseDraft.trim().replace(/\/+$/, "");
    if (!base) {
      setApiTest({ state: "error", msg: "empty URL — nothing to test" });
      return;
    }
    setApiTest({ state: "loading", msg: "…" });
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 6000);
    try {
      const r = await fetch(`${base}/health`, { signal: ctrl.signal });
      setApiTest({ state: r.ok ? "ok" : "error", msg: r.ok ? `HTTP ${r.status}` : `HTTP ${r.status} ${r.statusText}` });
    } catch (e) {
      setApiTest({
        state: "error",
        msg: e instanceof Error ? (e.name === "AbortError" ? "timeout (6s)" : e.message) : "unreachable",
      });
    } finally {
      clearTimeout(timer);
    }
  };

  // Applies on the next apiRequest call — resolveApiBase() reads localStorage
  // fresh, so no reload or rebuild is needed. Untrusted origins are ignored by
  // resolveApiBase() itself; stored here only so the operator sees the input.
  const saveApiBase = () => {
    const v = apiBaseDraft.trim().replace(/\/+$/, "");
    try {
      if (v) localStorage.setItem("qna-api-base-url", v);
      else localStorage.removeItem("qna-api-base-url");
    } catch {}
    setApiBase(v);
  };

  const applyProviderView = useCallback((view: LlmProviderSettings) => {
    setProviderSettings(view);
    setProviderDraft({
      provider: view.provider,
      model: view.model,
      base_url: view.base_url,
      timeout_seconds: view.timeout_seconds,
    });
    setProviderKeyDraft("");
  }, []);

  const loadProviderSettings = useCallback(async () => {
    setProviderBusy("loading");
    setProviderError("");
    try {
      applyProviderView(await llmProvidersApi.get());
    } catch (e) {
      setProviderError(e instanceof Error ? e.message : "failed to load provider settings");
    } finally {
      setProviderBusy(null);
    }
  }, [applyProviderView]);

  useEffect(() => {
    void loadProviderSettings();
  }, [loadProviderSettings]);

  const saveProviderSettings = async (clearKey = false) => {
    setProviderBusy("saving");
    setProviderError("");
    try {
      const payload: Parameters<typeof llmProvidersApi.update>[0] = {
        provider: providerDraft.provider.trim(),
        model: providerDraft.model.trim(),
        base_url: providerDraft.base_url.trim(),
        timeout_seconds: providerDraft.timeout_seconds,
        clear_api_key: clearKey,
      };
      // A masked read must never be written back as a literal key.
      if (providerKeyDraft.trim()) payload.api_key = providerKeyDraft.trim();
      applyProviderView(await llmProvidersApi.update(payload));
      setProviderProbe(null);
    } catch (e) {
      setProviderError(e instanceof Error ? e.message : "save failed");
    } finally {
      setProviderBusy(null);
    }
  };

  const testProvider = async () => {
    setProviderBusy("testing");
    setProviderError("");
    setProviderProbe(null);
    try {
      setProviderProbe(await llmProvidersApi.test());
    } catch (e) {
      setProviderError(e instanceof Error ? e.message : "probe failed");
    } finally {
      setProviderBusy(null);
    }
  };

  const probeAll = async () => {
    setProbing(true);
    const start: Record<string, Probe> = {};
    for (const s of SOURCES) start[s.id] = { state: "loading", detail: "…" };
    setProbes(start);
    await Promise.all(
      SOURCES.map(async (s) => {
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 6000);
        try {
          const r = await fetch(`${resolveApiBase()}${s.path}`, { signal: ctrl.signal });
          setProbes((p) => ({ ...p, [s.id]: { state: r.ok ? "ok" : "error", detail: `HTTP ${r.status}` } }));
        } catch (e) {
          setProbes((p) => ({
            ...p,
            [s.id]: {
              state: "error",
              detail: e instanceof Error ? (e.name === "AbortError" ? "timeout (6s)" : e.message) : "unreachable",
            },
          }));
        } finally {
          clearTimeout(timer);
        }
      }),
    );
    setProbing(false);
  };

  useEffect(() => {
    probeAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const wipeLocal = async () => {
    try {
      localStorage.clear();
      sessionStorage.clear();
      if ("caches" in window) {
        const keys = await caches.keys();
        await Promise.all(keys.map((k) => caches.delete(k)));
      }
    } catch {}
    window.location.reload();
  };

  const load = useCallback(async () => {
    try {
      const d = await apiRequest<{
        apiKeys?: ApiKeyEntry[]; brokers?: BrokerEntry[]; exchanges?: ExchangeEntry[];
        llmKeys?: LlmKeyEntry[]; riskLimits?: Record<string, number>;
        channels?: { telegram?: Record<string, unknown> };
      }>("/api/credentials");
      setApiKeys(d.apiKeys ?? []);
      setBrokers(d.brokers ?? []);
      setExchanges(d.exchanges ?? []);
      setLlmKeys(d.llmKeys ?? []);
      const tg = d.channels?.telegram ?? {};
      setTelegram({
        bot_token: "",
        chat_id: String(tg.chat_id ?? ""),
        allowed_chat_ids: Array.isArray(tg.allowed_chat_ids) ? tg.allowed_chat_ids.join(", ") : "",
        has_token: Boolean(tg.has_bot_token),
        token_last4: String(tg.bot_token_last4 ?? ""),
      });
      try {
        const b = await channelsApi.telegramBridge();
        setBridgeState({ running: b.running, verified: b.verified, configured: b.configured });
      } catch { /* bridge status optional; card shows unknown */ }
      // riskLimits from credentials (legacy) + live risk-config (entire QNA follows)
      const mergedRisk = { ...(d.riskLimits ?? {}) };
      let riskConfigRead = false;
      try {
        // `"/api/health"` never existed: app.py:470 registers `/health` at the
        // ROOT, and next.config.ts rewrites `/api/:path*` -> backend
        // `/api/:path*`, so this 404'd. The catch below swallowed it, so
        // `systemHealth` was permanently null and this panel rendered
        // "NOT REPORTED" for trading permission and execution backend on every
        // load — an unreadable backend presenting as an unreported fact.
        // `healthApi.getSystemHealth()` (api-client.ts:1442) is the one place
        // that path is written down, and it is typed as SystemHealthResponse
        // instead of the ad-hoc local shape that had drifted from app.py.
        try {
          setSystemHealth(await healthApi.getSystemHealth());
        } catch {
          setSystemHealth(null);
        }

        const rc = await apiRequest<RiskConfigResponse>("/api/risk-config");
        if (rc.maxRiskPerTrade != null) mergedRisk.maxRiskPerTrade = Math.round(rc.maxRiskPerTrade * 100 * 100) / 100;
        if (rc.maxDailyLoss != null) mergedRisk.maxDailyLoss = Math.round(rc.maxDailyLoss * 100 * 100) / 100;
        if (rc.maxWeeklyLoss != null) mergedRisk.maxWeeklyLoss = Math.round(rc.maxWeeklyLoss * 100 * 100) / 100;
        if (rc.maxDrawdown != null) mergedRisk.maxDrawdown = Math.round(rc.maxDrawdown * 100 * 100) / 100;
        if (rc.maxPositionSize != null) mergedRisk.maxPositionSize = Math.round(rc.maxPositionSize * 100);
        if (rc.maxLeverage != null) mergedRisk.maxLeverage = rc.maxLeverage;
        if (rc.maxDailyTrades != null) mergedRisk.maxDailyTrades = rc.maxDailyTrades;
        if (rc.minRiskReward != null) mergedRisk.minRiskReward = rc.minRiskReward;
        if (rc.maxCorrelatedPositions != null) mergedRisk.maxCorrelatedPositions = rc.maxCorrelatedPositions;
        if (rc.minCommitteeConfidence != null) mergedRisk.minCommitteeConfidence = rc.minCommitteeConfidence;
        if (rc.perSymbol) setPerSymbol(rc.perSymbol);
        if (rc.perRegime) setPerRegime(rc.perRegime);
        riskConfigRead = true;
      } catch { /* handled below: no edit may start from unknown limits */ }
      setRiskLimits(mergedRisk);
      setRiskConfigStatus(riskConfigRead ? "ready" : "error");
    } catch {
      setRiskConfigStatus("error");
      setError("Backend unavailable — configure credentials via environment variables");
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [schema, config] = await Promise.allSettled([
        configApi.getSchema(),
        configApi.getConfig(),
      ]);
      if (cancelled) return;
      if (schema.status === "fulfilled") setConfigSchema(schema.value as ConfigSchemaResponse);
      else setSchemaError("GET /api/config/schema failed — editable fields are UNKNOWN.");
      if (config.status === "fulfilled") setEffectiveConfig(config.value);
      else setSchemaError("GET /api/config failed — effective values are UNKNOWN.");
    })();
    return () => { cancelled = true; };
  }, []);

  const save = async (section: string, data: Record<string, unknown>) => {
    if (section === "riskLimits" && riskConfigStatus !== "ready") {
      setSaveMsg({ ok: false, text: "riskLimits: live limits are UNKNOWN — refusing to write" });
      setTimeout(() => setSaveMsg(null), 3000);
      return;
    }
    setSaving(section);
    setSaveMsg(null);
    try {
      await apiRequest("/api/credentials", { method: "PUT", body: data });
      // riskLimits → also push to live risk-config (entire QNA follows without restart)
      if (section === "riskLimits" && data.riskLimits) {
        const rl = data.riskLimits as Record<string, number>;
        const payload: Record<string, number> = {};
        if (rl.maxRiskPerTrade != null) payload.maxRiskPerTrade = rl.maxRiskPerTrade / 100;
        if (rl.maxDailyLoss != null) payload.maxDailyLoss = rl.maxDailyLoss / 100;
        if (rl.maxWeeklyLoss != null) payload.maxWeeklyLoss = rl.maxWeeklyLoss / 100;
        if (rl.maxDrawdown != null) payload.maxDrawdown = rl.maxDrawdown / 100;
        if (rl.maxPositionSize != null) payload.maxPositionSize = rl.maxPositionSize / 100;
        if (rl.maxLeverage != null) payload.maxLeverage = rl.maxLeverage;
        if (rl.maxDailyTrades != null) payload.maxDailyTrades = rl.maxDailyTrades;
        // NOTE: minRiskReward / maxCorrelatedPositions are advisory-only — the
        // backend PUT rejects them 400, so they are never forwarded here.
        if (rl.minCommitteeConfidence != null) {
          const v = Number(rl.minCommitteeConfidence);
          payload.minCommitteeConfidence = Number.isFinite(v) ? Math.min(0.65, Math.max(0.05, v)) : 0.10;
        }
        if (Object.keys(payload).length) {
          await apiRequest("/api/risk-config", { method: "PUT", body: payload });
        }
      }
      setSaveMsg({ ok: true, text: `${section} saved — live risk updated` });
    } catch (e: unknown) {
      setSaveMsg({ ok: false, text: `${section}: ${e instanceof Error ? e.message : 'error'}` });
    }
    setSaving(null);
    setTimeout(() => setSaveMsg(null), 3000);
  };

  // Per-symbol/per-regime PUTs used to update local state before the request
  // and never revert. A refused write therefore looked applied until reload.
  const saveRiskOverrides = async (
    body: Record<string, unknown>,
    rollback: () => void,
    label: string,
  ) => {
    try {
      await apiRequest("/api/risk-config", { method: "PUT", body });
      setSaveMsg({ ok: true, text: `${label} saved — live risk updated` });
    } catch (e: unknown) {
      rollback();
      setSaveMsg({
        ok: false,
        text: `${label}: write refused — ${e instanceof Error ? e.message : "error"}`,
      });
    }
    setTimeout(() => setSaveMsg(null), 4000);
  };

  const [credBusy, setCredBusy] = useState<string | null>(null);
  const [credMsg, setCredMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [applyArmed, setApplyArmed] = useState(false);

  const testCredential = async (kind: string, credId: string) => {
    setCredBusy(`test:${kind}:${credId}`);
    setCredMsg(null);
    try {
      const r = await apiRequest<{ status: string; message: string }>(
        `/api/credentials/test/${encodeURIComponent(kind)}/${encodeURIComponent(credId)}`,
        { method: "POST" },
      );
      setCredMsg({ ok: r.status === "ok", text: `${kind}/${credId}: ${r.message}` });
    } catch (e) {
      setCredMsg({ ok: false, text: `${kind}/${credId}: ${e instanceof Error ? e.message : "test failed"}` });
    } finally {
      setCredBusy(null);
    }
  };

  const applyCredentials = async () => {
    if (!applyArmed) { setApplyArmed(true); return; }
    setApplyArmed(false);
    setCredBusy("apply");
    setCredMsg(null);
    try {
      const r = await apiRequest<{ status: string; env_vars_set: number }>("/api/credentials/apply", { method: "POST" });
      setCredMsg({ ok: true, text: `${r.status} — ${r.env_vars_set} environment variable(s) set` });
    } catch (e) {
      setCredMsg({ ok: false, text: `apply failed: ${e instanceof Error ? e.message : "error"}` });
    } finally {
      setCredBusy(null);
    }
  };

  const saveTelegram = async () => {
    const chatIds = telegram.allowed_chat_ids
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean);
    const payload: Record<string, unknown> = {
      chat_id: telegram.chat_id.trim(),
      allowed_chat_ids: chatIds,
    };
    if (telegram.bot_token.trim()) payload.bot_token = telegram.bot_token.trim();
    setSaving("telegram");
    setSaveMsg(null);
    try {
      await apiRequest("/api/credentials", {
        method: "PUT",
        body: { channels: { telegram: payload } },
      });
      const b = await channelsApi.restartTelegramBridge();
      setBridgeState({ running: b.running, verified: b.verified, configured: b.configured });
      const typed = telegram.bot_token.trim();
      setTelegram((prev) => ({
        ...prev,
        bot_token: "",
        has_token: prev.has_token || Boolean(typed),
        token_last4: typed ? typed.slice(-4) : prev.token_last4,
      }));
      setSaveMsg({ ok: true, text: "Telegram credentials saved — bridge restarted" });
    } catch (e) {
      setSaveMsg({ ok: false, text: `telegram: ${e instanceof Error ? e.message : "error"}` });
    }
    setSaving(null);
    setTimeout(() => setSaveMsg(null), 4000);
  };

  const handleResetRisk = async () => {
    if (!window.confirm("Reset ALL risk limits to factory defaults? This overwrites any tightened daily/weekly loss limits and is not undoable from this page.")) {
      return;
    }
    setResetting(true);
    setResetResult(null);
    try {
      const result = await apiRequest<{ status: string; config: Record<string, unknown> }>(
        "/api/risk-config/reset",
        { method: "POST" },
      );
      setResetResult({ ok: true, text: `Reset applied — ${result.status}` });
      // Refresh risk limits from the backend so the UI reflects defaults
      try {
        const rc = await apiRequest<RiskConfigResponse>("/api/risk-config");
        const merged: Record<string, number> = {};
        if (rc.maxRiskPerTrade != null) merged.maxRiskPerTrade = Math.round(rc.maxRiskPerTrade * 100 * 100) / 100;
        if (rc.maxDailyLoss != null) merged.maxDailyLoss = Math.round(rc.maxDailyLoss * 100 * 100) / 100;
        if (rc.maxWeeklyLoss != null) merged.maxWeeklyLoss = Math.round(rc.maxWeeklyLoss * 100 * 100) / 100;
        if (rc.maxDrawdown != null) merged.maxDrawdown = Math.round(rc.maxDrawdown * 100 * 100) / 100;
        if (rc.maxPositionSize != null) merged.maxPositionSize = Math.round(rc.maxPositionSize * 100);
        if (rc.maxLeverage != null) merged.maxLeverage = rc.maxLeverage;
        if (rc.maxDailyTrades != null) merged.maxDailyTrades = rc.maxDailyTrades;
        if (rc.minCommitteeConfidence != null) merged.minCommitteeConfidence = rc.minCommitteeConfidence;
        setRiskLimits(merged);
      } catch {}
    } catch (e) {
      setResetResult({ ok: false, text: e instanceof Error ? e.message : "Reset failed" });
    } finally {
      setResetting(false);
    }
  };

  const toggleShowKey = (id: string) => setShowKeys(v => ({ ...v, [id]: !v[id] }));

  const modelOptions = [
    { value: "gpt-4o", label: "GPT-4o" },
    { value: "gpt-4o-mini", label: "GPT-4o Mini" },
    { value: "claude-3.5-sonnet", label: "Claude 3.5 Sonnet" },
    { value: "claude-3-haiku", label: "Claude 3 Haiku" },
    { value: "gemini-1.5-pro", label: "Gemini 1.5 Pro" },
    { value: "local-llama3", label: "Local Llama 3" },
  ];
  const agentNames: Record<string, string> = {
    research: "Research", market_intel: "Market Intel", portfolio: "Portfolio",
    risk: "Risk", strategy: "Strategy", execution: "Execution",
    crypto: "Crypto", forex: "Forex", macro: "Macro",
    prediction: "Prediction", trader: "Trader",
  };

  const [newBroker, setNewBroker] = useState<Partial<BrokerEntry>>({ type: "mt5" });
  const addBroker = () => {
    if (!newBroker.name || !newBroker.login) return;
    const id = newBroker.id || newBroker.name.toLowerCase().replace(/\s+/g, "_");
    if (brokers.find(b => b.id === id)) return;
    setBrokers([...brokers, { id, name: newBroker.name, type: newBroker.type || "mt5", login: newBroker.login || "", password: newBroker.password || "", server: newBroker.server || "", leverage: newBroker.leverage || "1:500", status: "disconnected" }]);
    setNewBroker({ type: "mt5" });
  };
  const removeBroker = (id: string) => setBrokers(brokers.filter(b => b.id !== id));

  const brokerTypes = [
    { value: "mt5", label: "MetaTrader 5" },
    { value: "mt4", label: "MetaTrader 4" },
    { value: "ctrader", label: "cTrader" },
  ];

  return (
    <div className="space-y-4 animate-slide-up">
      {/* `error` was assigned when a load failed and never rendered anywhere,
          so a dead backend left the page silently empty with no explanation. */}
      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
          <p className="text-sm text-red-400 flex-1">{error}</p>
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={load}>
            <RefreshCw className="w-3 h-3 mr-1" /> Retry
          </Button>
        </div>
      )}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Settings className="w-5 h-5 text-white/60" />
            Configuration
          </h2>
          <p className="text-sm text-white/40 mt-0.5">
            Every operator-editable setting: credentials, channels, risk limits, providers, display
          </p>
        </div>
        <div className="flex items-center gap-2">
          <a
            href="/config/files"
            className="text-[11px] font-mono text-cyan-400/80 hover:text-cyan-300 border border-cyan-500/20 rounded px-2 py-1"
          >
            config.yaml / raw files →
          </a>
          <Button variant="ghost" size="sm" className="h-7 text-[10px]" onClick={() => void applyCredentials()} disabled={credBusy !== null}>
            {credBusy === "apply" ? "Applying…" : applyArmed ? "Confirm apply" : "Apply credentials"}
          </Button>
          {credMsg && (
            <span className={`text-[10px] font-mono ${credMsg.ok ? "text-emerald-400" : "text-amber-400"}`}>{credMsg.text}</span>
          )}
          {saveMsg && (
          <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium ${
            saveMsg.ok ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400"
          }`}>
            {saveMsg.ok ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
            {saveMsg.text}
          </div>
        )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* API Keys */}
        <ChartCard title="API Keys" subtitle="Third-party API credentials" action={
          <Button variant="glow" size="sm" className="h-6 text-[10px]" onClick={() => save("apiKeys", { apiKeys })} disabled={saving === "apiKeys"}>
            {saving === "apiKeys" ? <RefreshCw className="w-3 h-3 mr-1 animate-spin" /> : <Save className="w-3 h-3 mr-1" />}
            Save Keys
          </Button>
        }>
          <ScrollArea className="max-h-64">
            <div className="space-y-2">
              {apiKeys.map((apiKey) => (
                <div key={apiKey.id} className="flex items-center justify-between p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <div className="flex items-center gap-3 flex-1 min-w-0">
                    <Key className="w-3.5 h-3.5 text-white/30 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-white/70">{apiKey.name}</p>
                      <div className="flex items-center gap-2">
                        <input
                          className="text-[10px] font-mono text-white/30 bg-transparent border-0 outline-none w-28"
                          value={apiKey.key ? (showKeys[apiKey.id] ? apiKey.key : apiKey.key.replace(/.(?=.{4})/g, "*")) : ""}
                          placeholder={apiKey.key_last4 ? `••••${apiKey.key_last4}` : "not set"}
                          onChange={e => { const k = [...apiKeys]; const i = k.findIndex(a => a.id === apiKey.id); if (i>=0) { k[i] = {...k[i], key: e.target.value}; setApiKeys(k); } }}
                        />
                        <button onClick={() => toggleShowKey(apiKey.id)}>
                          {showKeys[apiKey.id] ? <EyeOff className="w-3 h-3 text-white/20" /> : <Eye className="w-3 h-3 text-white/20" />}
                        </button>
                      </div>
                    </div>
                  </div>
                  <button
                    onClick={() => void testCredential("apiKeys", apiKey.id)}
                    disabled={credBusy !== null}
                    className="text-[10px] px-2 py-0.5 rounded border border-white/10 text-white/40 hover:text-white/70 disabled:opacity-40"
                  >
                    {credBusy === `test:apiKeys:${apiKey.id}` ? "Testing…" : "Test"}
                  </button>
                  <Badge variant={apiKey.status === "connected" ? "success" : apiKey.status === "error" ? "danger" : "warning"} className="text-[10px] shrink-0">
                    {apiKey.status}
                  </Badge>
                </div>
              ))}
            </div>
          </ScrollArea>
        </ChartCard>

        {/* Exchange Credentials */}
        <ChartCard title="Exchange Credentials" subtitle="Connected exchanges" action={
          <Button variant="glow" size="sm" className="h-6 text-[10px]" onClick={() => save("exchanges", { exchanges })} disabled={saving === "exchanges"}>
            {saving === "exchanges" ? <RefreshCw className="w-3 h-3 mr-1 animate-spin" /> : <Save className="w-3 h-3 mr-1" />}
            Save Exchanges
          </Button>
        }>
          <ScrollArea className="max-h-64">
            <div className="space-y-2">
              {(exchanges || []).map((exchange) => (
                <div key={exchange.id} className="flex items-center justify-between p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <div className="flex items-center gap-3">
                    <Server className="w-3.5 h-3.5 text-white/30" />
                    <div>
                      <p className="text-xs font-medium text-white/70">{exchange.name}</p>
                      <p className="text-[10px] text-white/30">{exchange.type}</p>
                    </div>
                  </div>
                  <button
                    onClick={() => void testCredential("exchanges", exchange.id)}
                    disabled={credBusy !== null}
                    className="text-[10px] px-2 py-0.5 rounded border border-white/10 text-white/40 hover:text-white/70 disabled:opacity-40"
                  >
                    {credBusy === `test:exchanges:${exchange.id}` ? "Testing…" : "Test"}
                  </button>
                  <Badge variant={exchange.status === "connected" ? "success" : "danger"} className="text-[10px]">
                    {exchange.status}
                  </Badge>
                </div>
              ))}
            </div>
          </ScrollArea>
        </ChartCard>
      </div>

      {/* Broker Credentials (Multi-Broker) */}
      <ChartCard title="Broker Credentials" subtitle="MT4/MT5/cTrader account management — Exness, IC Markets, etc." action={
        <Badge variant="info"><Link className="w-3 h-3 mr-1" />{brokers.length} Broker{brokers.length !== 1 ? "s" : ""}</Badge>
      }>
        <div className="space-y-3 mb-4">
          {brokers.map((broker) => (
            <div key={broker.id} className="flex flex-wrap items-end gap-2 p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <div className="flex-1 min-w-[120px]">
                <Input label="Name" value={broker.name}
                  onChange={e => setBrokers(brokers.map(b => b.id === broker.id ? {...b, name: e.target.value} : b))} />
              </div>
              <div className="w-24">
                <Select label="Type" value={broker.type}
                  onChange={e => setBrokers(brokers.map(b => b.id === broker.id ? {...b, type: e.target.value} : b))}
                  options={brokerTypes.map(t => ({ value: t.value, label: t.label }))} />
              </div>
              <div className="flex-1 min-w-[100px]">
                <Input label="Login" value={broker.login}
                  onChange={e => setBrokers(brokers.map(b => b.id === broker.id ? {...b, login: e.target.value} : b))} />
              </div>
              <div className="flex-1 min-w-[100px]">
                <Input label="Password" type="password" value={broker.password ?? ""}
                  placeholder={broker.password_last4 ? `••••${broker.password_last4}` : "not set"}
                  onChange={e => setBrokers(brokers.map(b => b.id === broker.id ? {...b, password: e.target.value} : b))} />
              </div>
              <div className="flex-1 min-w-[120px]">
                <Input label="Server" value={broker.server}
                  onChange={e => setBrokers(brokers.map(b => b.id === broker.id ? {...b, server: e.target.value} : b))} />
              </div>
              <div className="w-24">
                <Input label="Leverage" value={broker.leverage}
                  onChange={e => setBrokers(brokers.map(b => b.id === broker.id ? {...b, leverage: e.target.value} : b))} />
              </div>
              <Button variant="ghost" size="sm" className="h-8 w-8 p-0 text-red-400/50 hover:text-red-400"
                aria-label={`Remove broker ${broker.name || broker.id}`}
                onClick={() => removeBroker(broker.id)}>
                <Trash2 className="w-3.5 h-3.5" />
              </Button>
            </div>
          ))}
          {/* Add broker form */}
          <div className="flex flex-wrap items-end gap-2 p-3 rounded-lg bg-white/[0.04] border border-dashed border-white/[0.08]">
            <div className="flex-1 min-w-[120px]">
              <Input label="Broker Name" placeholder="Exness" value={newBroker.name || ""}
                onChange={e => setNewBroker({...newBroker, name: e.target.value, id: e.target.value.toLowerCase().replace(/\s+/g,"_")})} />
            </div>
            <div className="w-24">
              <Select label="Type" value={newBroker.type || "mt5"}
                onChange={e => setNewBroker({...newBroker, type: e.target.value})}
                options={brokerTypes.map(t => ({ value: t.value, label: t.label }))} />
            </div>
            <div className="flex-1 min-w-[100px]">
              <Input label="Login" placeholder="414016058" value={newBroker.login || ""}
                onChange={e => setNewBroker({...newBroker, login: e.target.value})} />
            </div>
            <div className="flex-1 min-w-[100px]">
              <Input label="Password" type="password" placeholder="password" value={newBroker.password || ""}
                onChange={e => setNewBroker({...newBroker, password: e.target.value})} />
            </div>
            <div className="flex-1 min-w-[120px]">
              <Input label="Server" placeholder="Exness-MT5Trial6" value={newBroker.server || ""}
                onChange={e => setNewBroker({...newBroker, server: e.target.value})} />
            </div>
            <div className="w-24">
              <Input label="Leverage" placeholder="1:2000" value={newBroker.leverage || ""}
                onChange={e => setNewBroker({...newBroker, leverage: e.target.value})} />
            </div>
            <Button variant="ghost" size="sm" className="h-8 text-emerald-400/70 hover:text-emerald-400"
              onClick={addBroker}>
              <Plus className="w-3.5 h-3.5 mr-1" />Add
            </Button>
          </div>
        </div>
        <Button variant="glow" size="sm" onClick={() => save("brokers", { brokers })} disabled={saving === "brokers"}>
          {saving === "brokers" ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Save className="w-3.5 h-3.5 mr-1.5" />}
          Save All Brokers
        </Button>
      </ChartCard>

      {/* LLM API Keys */}
      <ChartCard title="LLM API Keys" subtitle="AI provider credentials" action={
        <Badge variant="info"><Bot className="w-3 h-3 mr-1" />{llmKeys.length} Key{llmKeys.length !== 1 ? "s" : ""}</Badge>
      }>
        <div className="space-y-2">
          {(["openai", "anthropic", "groq", "deepseek"] as const).map(provider => {
            const entry = llmKeys.find(k => k.provider === provider);
            return (
              <div key={provider} className="flex items-center gap-3 p-2.5 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                <span className="text-xs font-medium text-white/50 w-20 capitalize">{provider}</span>
                <input
                  className="flex-1 text-xs bg-white/5 border border-white/10 rounded px-2 py-1.5 text-white/60 font-mono"
                  placeholder={entry?.key_last4 ? `••••${entry.key_last4}` : "sk-..."} value={entry?.key || ""}
                  onChange={e => {
                    const arr = llmKeys.filter(k => k.provider !== provider);
                    if (e.target.value) arr.push({ id: provider, provider, key: e.target.value, status: "disconnected" });
                    setLlmKeys(arr);
                  }}
                />
              </div>
            );
          })}
        </div>
        <Button variant="glow" size="sm" className="mt-3" onClick={() => save("llmKeys", { llmKeys })} disabled={saving === "llmKeys"}>
          {saving === "llmKeys" ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Save className="w-3.5 h-3.5 mr-1.5" />}
          Save LLM Keys
        </Button>
      </ChartCard>

      {/* Telegram channel — inbound command bridge credentials */}
      <ChartCard
        title="Telegram Command Bridge"
        subtitle="Inbound commands from the operator chat (read-only)"
        action={
          bridgeState ? (
            <Badge variant={bridgeState.running && bridgeState.verified ? "success" : "warning"}>
              {bridgeState.running && bridgeState.verified
                ? "polling • verified"
                : bridgeState.configured
                  ? "configured • not polling"
                  : "not configured"}
            </Badge>
          ) : <Badge variant="info">status unknown</Badge>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] text-white/30 mb-1 block">Bot token</label>
            <input
              type="password"
              autoComplete="off"
              className="w-full text-xs bg-white/5 border border-white/10 rounded px-2 py-1.5 text-white/70 font-mono"
              placeholder={telegram.has_token ? `••••${telegram.token_last4} (stored — leave blank to keep)` : "123456:ABC..."}
              value={telegram.bot_token}
              onChange={(e) => setTelegram((p) => ({ ...p, bot_token: e.target.value }))}
            />
          </div>
          <div>
            <label className="text-[10px] text-white/30 mb-1 block">Authorized chat id</label>
            <input
              className="w-full text-xs bg-white/5 border border-white/10 rounded px-2 py-1.5 text-white/70 font-mono"
              placeholder="e.g. 123456789"
              value={telegram.chat_id}
              onChange={(e) => setTelegram((p) => ({ ...p, chat_id: e.target.value }))}
            />
          </div>
          <div className="md:col-span-2">
            <label className="text-[10px] text-white/30 mb-1 block">Additional allowed chat ids (comma separated)</label>
            <input
              className="w-full text-xs bg-white/5 border border-white/10 rounded px-2 py-1.5 text-white/70 font-mono"
              placeholder="optional"
              value={telegram.allowed_chat_ids}
              onChange={(e) => setTelegram((p) => ({ ...p, allowed_chat_ids: e.target.value }))}
            />
          </div>
        </div>
        <p className="text-[10px] text-white/25 mt-3">
          Stored in <span className="font-mono">credentials.json</span>, never in config.yaml. An empty
          allowlist answers nobody; the bridge refuses trade verbs by design. Available in{" "}
          <a href="/channels" className="text-cyan-400 hover:underline">Channels</a> once verified.
        </p>
        <Button variant="glow" size="sm" className="mt-3" onClick={saveTelegram} disabled={saving === "telegram"}>
          {saving === "telegram" ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Save className="w-3.5 h-3.5 mr-1.5" />}
          Save & restart bridge
        </Button>
      </ChartCard>

      {/* Risk Limits — LIVE, entire QNA follows */}
      <ChartCard title="Risk Limits" subtitle="Live — entire QNA follows (per-trade, daily, weekly, drawdown) — no restart needed" action={
        <Badge variant="warning"><Shield className="w-3 h-3 mr-1" />Constitutional • Live</Badge>
      }>
        {/* The trading-permission gate's thresholds (MIN_OOS_PROFIT_FACTOR,
            MIN_OOS_TRADES, trading_permission.py:23-28) are deliberately NOT
            editable here and have no field on this page. That is the design:
            a safety threshold must not be movable by the same interface that
            moves the limits it guards. This card moves position/loss LIMITS
            only — it can never admit a strategy to live trading. */}
        <p className="text-[10px] text-white/25 mb-3">
          These are position and loss limits. They are not the trading-permission
          thresholds — those are module constants by design and are not editable
          from this page, so no change here can admit a strategy to live trading.
        </p>
        <div className="flex flex-wrap items-center gap-2 mb-3">
          <span className="text-[10px] text-white/40">Apply profile:</span>
          {Object.values(RISK_PROFILES).map((p) => (
            <Button
              key={p.id}
              variant="outline"
              size="sm"
              className="h-6 text-[10px]"
              disabled={saving === "riskLimits" || riskConfigStatus !== "ready"}
              title={riskConfigStatus !== "ready" ? "Live limits are UNKNOWN — reload before writing" : undefined}
              onClick={() => {
                if (!window.confirm(`Apply ${p.name} profile? Updates LIVE risk limits for the entire QNA engine:\nrisk/trade ${p.riskPerTrade * 100}% · daily loss ${p.dailyLoss * 100}% · weekly loss ${p.weeklyLoss * 100}%`))
                  return;
                const next = { ...riskLimits, maxRiskPerTrade: p.riskPerTrade * 100, maxDailyLoss: p.dailyLoss * 100, maxWeeklyLoss: p.weeklyLoss * 100 };
                setRiskLimits(next);
                save("riskLimits", { riskLimits: next });
              }}
            >
              {p.name}
            </Button>
          ))}
          {/* minRr / maxPositions from the profile are advisory-only backend
              keys — the PUT rejects them 400, so they never reach the engine. */}
        </div>
        {riskConfigStatus !== "ready" && (
          <div role="alert" className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            Live risk limits are UNKNOWN ({riskConfigStatus === "loading" ? "loading" : "the read failed"}).
            Writes are disabled: zero-filled values must never overwrite the engine's real limits.
            Reload the page to retry.
          </div>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { label: "Max Risk / Trade", key: "maxRiskPerTrade", unit: "%", max: 2, step: 0.1 },
            { label: "Max Daily Loss", key: "maxDailyLoss", unit: "%", max: 5, step: 0.1 },
            { label: "Max Weekly Loss", key: "maxWeeklyLoss", unit: "%", max: 10, step: 0.1 },
            { label: "Max Drawdown", key: "maxDrawdown", unit: "%", max: 30, step: 1 },
            { label: "Max Position Size", key: "maxPositionSize", unit: "%", max: 50, step: 1 },
            { label: "Max Leverage", key: "maxLeverage", unit: "x", max: 10, step: 0.5 },
            { label: "Max Daily Trades", key: "maxDailyTrades", unit: "", max: 20, step: 1 },
            { label: "Min Risk Reward", key: "minRiskReward", unit: ":1", max: 5, step: 0.5 },
            { label: "Max Correlated", key: "maxCorrelatedPositions", unit: "", max: 10, step: 1 },
            { label: "Committee Floor", key: "minCommitteeConfidence", unit: "0.05-0.65", max: 0.65, step: 0.05 },
          ].map((item) => (
            <div key={item.key} className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <p className="text-xs text-white/40 mb-2">{item.label}</p>
              <div className="flex items-center gap-2">
                <Input
                  type="number" value={riskLimits[item.key] ?? ""}
                  disabled={riskConfigStatus !== "ready"}
                  onChange={(e) => setRiskLimits(p => ({ ...p, [item.key]: parseFloat(e.target.value) || 0 }))}
                  className="w-20 text-center"
                />
                <span className="text-xs text-white/30">{item.unit}</span>
                </div>
                {ADVISORY_KEYS_NOTE[item.key] && (
                  <p className="text-[10px] text-amber-400/70 mt-1.5">({ADVISORY_KEYS_NOTE[item.key]})</p>
                )}
            </div>
          ))}
        </div>
        <Button variant="glow" className="mt-4" onClick={() => save("riskLimits", { riskLimits })} disabled={saving === "riskLimits" || riskConfigStatus !== "ready"}>
          {saving === "riskLimits" ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Save className="w-3.5 h-3.5 mr-1.5" />}
          Save Risk Limits
        </Button>
        {/* Reset daily/weekly loss surface — restores all risk limits to defaults */}
        <div className="mt-4 pt-4 border-t border-white/[0.06]">
          <p className="text-[10px] text-white/40 mb-2">
            Restores every risk limit (maxRiskPerTrade, maxDailyLoss, maxWeeklyLoss,
            maxDrawdown, per-symbol/per-regime overrides) to factory defaults. ADMIN only —
            a 403 renders as failed, never as done.
          </p>
          <Button
            variant="danger"
            size="sm"
            className="mt-2 text-[10px]"
            disabled={saving === "riskLimits" || resetting}
            onClick={handleResetRisk}
          >
            {resetting ? <RefreshCw className="w-3 h-3 mr-1 animate-spin" /> : <AlertTriangle className="w-3 h-3 mr-1" />}
            Reset Risk Config to Defaults
          </Button>
          {resetResult && (
            <div className="mt-2 flex items-center gap-2">
              <Badge variant={resetResult.ok ? "success" : "danger"} size="sm" className="text-[10px]">
                {resetResult.ok ? "Reset applied" : resetResult.text}
              </Badge>
            </div>
          )}
        </div>
      </ChartCard>

      {/* Per-Symbol Risk Overrides — more configurable */}
      <ChartCard title="Per-Symbol Risk" subtitle="More configurable — overrides global (e.g., EURUSD 0.3%, XAU 0.7%, all 28) — entire QNA follows" action={
        <Badge variant="info"><Shield className="w-3 h-3 mr-1" />Per-Symbol</Badge>
      }>
        <div className="space-y-2">
          {Object.entries(perSymbol).map(([sym, ov]) => (
            <div key={sym} className="flex items-center gap-2 p-2 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <span className="text-xs font-mono text-white/70 w-20">{sym}</span>
              <span className="text-xs text-white/30 flex-1 truncate">{Object.entries(ov).map(([k, v]) => `${k}=${v}`).join(", ")}</span>
              <Button variant="ghost" size="sm" className="h-7 text-xs text-red-400/70" aria-label={`Remove per-symbol override for ${sym}`} onClick={async () => {
                const prev = perSymbol;
                const next = { ...perSymbol }; delete next[sym];
                setPerSymbol(next);
                await saveRiskOverrides(
                  { perSymbol: stripAdvisoryKeys(next) },
                  () => setPerSymbol(prev),
                  `per-symbol ${sym}`,
                );
              }}><Trash2 className="w-3 h-3" /></Button>
            </div>
          ))}
          <div className="flex flex-wrap items-end gap-2 p-3 rounded-lg bg-white/[0.04] border border-dashed border-white/[0.08]">
            <div className="flex-1 min-w-[100px]">
              <Input label="Symbol (e.g., EURUSD, all 28)" placeholder="EURUSD" value={newPerSymbol.symbol} onChange={(e) => setNewPerSymbol({ ...newPerSymbol, symbol: e.target.value.toUpperCase() })} />
            </div>
            <div className="w-40">
              <Select label="Key" value={newPerSymbol.key} onChange={(e) => setNewPerSymbol({ ...newPerSymbol, key: e.target.value })} options={[
                { value: "maxRiskPerTrade", label: "Risk/Trade %" },
                { value: "maxPositionSize", label: "Pos Size %" },
                { value: "maxDailyLoss", label: "Daily Loss %" },
                { value: "maxWeeklyLoss", label: "Weekly Loss %" },
              ]} />
            </div>
            <div className="w-28">
              <Input label="Value" type="number" placeholder="0.003" value={newPerSymbol.value} onChange={(e) => setNewPerSymbol({ ...newPerSymbol, value: e.target.value })} />
            </div>
            <Button variant="glow" size="sm" onClick={async () => {
              if (!newPerSymbol.symbol || !newPerSymbol.value) return;
              const v = parseFloat(newPerSymbol.value);
              const k = newPerSymbol.key;
              // UI value is human: % or fraction? For Risk/Trade, UI is % 0.3 → backend 0.003
              const backendVal = k.includes("Risk") || k.includes("Loss") || k.includes("Drawdown") || k.includes("PositionSize") ? v / 100 : v;
              const prev = perSymbol;
              const next = { ...perSymbol, [newPerSymbol.symbol]: { ...(perSymbol[newPerSymbol.symbol] || {}), [k]: backendVal } };
              setPerSymbol(next);
              await saveRiskOverrides(
                { perSymbol: stripAdvisoryKeys(next) },
                () => setPerSymbol(prev),
                `per-symbol ${newPerSymbol.symbol}`,
              );
              setNewPerSymbol({ symbol: "", key: "maxRiskPerTrade", value: "" });
            }}><Plus className="w-3.5 h-3.5 mr-1" />Add Override</Button>
          </div>
        </div>
      </ChartCard>

      {/* Per-Regime Risk Overrides — v8.0.23 (A1) */}
      <ChartCard title="Per-Regime Risk" subtitle="More configurable — overrides global by HMM regime (trending, ranging, crisis, bullish, bearish, neutral) — entire QNA follows" action={
        <Badge variant="info"><Activity className="w-3 h-3 mr-1" />Per-Regime</Badge>
      }>
        <div className="space-y-2">
          {Object.entries(perRegime).map(([regime, ov]) => (
            <div key={regime} className="flex items-center gap-2 p-2 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <span className="text-xs font-mono text-white/70 w-24">{regime}</span>
              <span className="text-xs text-white/30 flex-1 truncate">{Object.entries(ov).map(([k, v]) => `${k}=${v}`).join(", ")}</span>
              <Button variant="ghost" size="sm" className="h-7 text-xs text-red-400/70" aria-label={`Remove per-regime override for ${regime}`} onClick={async () => {
                const prev = perRegime;
                const next = { ...perRegime }; delete next[regime];
                setPerRegime(next);
                await saveRiskOverrides(
                  { perRegime: stripAdvisoryKeys(next) },
                  () => setPerRegime(prev),
                  `per-regime ${regime}`,
                );
              }}><Trash2 className="w-3 h-3" /></Button>
            </div>
          ))}
          <div className="flex flex-wrap items-end gap-2 p-3 rounded-lg bg-white/[0.04] border border-dashed border-white/[0.08]">
            <div className="w-40">
              <Select label="Regime" value={newPerRegime.regime} onChange={(e) => setNewPerRegime({ ...newPerRegime, regime: e.target.value })} options={[
                { value: "trending", label: "trending" },
                { value: "ranging", label: "ranging" },
                { value: "crisis", label: "crisis" },
                { value: "bullish", label: "bullish" },
                { value: "bearish", label: "bearish" },
                { value: "neutral", label: "neutral" },
              ]} />
            </div>
            <div className="w-40">
              <Select label="Key" value={newPerRegime.key} onChange={(e) => setNewPerRegime({ ...newPerRegime, key: e.target.value })} options={[
                { value: "maxRiskPerTrade", label: "Risk/Trade %" },
                { value: "maxPositionSize", label: "Pos Size %" },
                { value: "maxDailyLoss", label: "Daily Loss %" },
                { value: "maxWeeklyLoss", label: "Weekly Loss %" },
                { value: "minCommitteeConfidence", label: "Committee Floor" },
              ]} />
            </div>
            <div className="w-28">
              <Input label="Value" type="number" placeholder="0.003" value={newPerRegime.value} onChange={(e) => setNewPerRegime({ ...newPerRegime, value: e.target.value })} />
            </div>
            <Button variant="glow" size="sm" onClick={async () => {
              if (!newPerRegime.regime || !newPerRegime.value) return;
              const v = parseFloat(newPerRegime.value);
              const k = newPerRegime.key;
              const backendVal = k.includes("Risk") || k.includes("Loss") || k.includes("Drawdown") || k.includes("PositionSize") ? v / 100 : v;
              const prev = perRegime;
              const next = { ...perRegime, [newPerRegime.regime]: { ...(perRegime[newPerRegime.regime] || {}), [k]: backendVal } };
              setPerRegime(next);
              await saveRiskOverrides(
                { perRegime: stripAdvisoryKeys(next) },
                () => setPerRegime(prev),
                `per-regime ${newPerRegime.regime}`,
              );
              setNewPerRegime({ regime: "trending", key: "maxRiskPerTrade", value: "" });
            }}><Plus className="w-3.5 h-3.5 mr-1" />Add Override</Button>
          </div>
        </div>
      </ChartCard>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Agent Model Selection */}
        <ChartCard title="Agent Model Selection" subtitle="LLM model per agent" action={
          Object.keys(agentModels).length > 0
            ? <Badge variant="info"><Bot className="w-3 h-3 mr-1" />{Object.keys(agentModels).length} Agents</Badge>
            : <Badge variant="warning"><AlertTriangle className="w-3 h-3 mr-1" />unreported</Badge>
        }>
          <ScrollArea className="max-h-80">
            <div className="space-y-2">
              {Object.entries(agentModels).map(([agentId, model]) => (
                <div key={agentId} className="flex items-center justify-between p-2.5 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                  <span className="text-xs font-medium text-white/60">{agentNames[agentId] || agentId}</span>
                  <Select
                    value={model}
                    onChange={(e) => setAgentModels(p => ({ ...p, [agentId]: e.target.value }))}
                    options={modelOptions}
                    className="w-40"
                  />
                </div>
              ))}
              {Object.keys(agentModels).length === 0 && (
                <p className="text-xs text-white/40 leading-relaxed border border-dashed border-white/10 rounded-lg px-3 py-3">
                  Not reported. No endpoint exposes per-agent model assignment,
                  so nothing is shown. The LLM providers actually configured are
                  listed under LLM Keys above.
                </p>
              )}
            </div>
          </ScrollArea>
        </ChartCard>

        {/* System Toggles */}
        {/* Read-only by measurement, not by policy. The card previously
            offered six switches -- including "Live Trading: Enable real money
            trading" and "Kill Switch on Loss" -- that wrote JSON keys no code
            on the backend ever read. It also had a Save button, so pressing it
            persisted the appearance of a setting. What is here now is the
            state the engine actually reports. */}
        <ChartCard title="Execution & Safety State" subtitle="Reported by the engine, read-only">
          {/* These six were switches that wrote JSON and were read by nothing.
              Each key appeared in exactly one place on the backend --
              credentials.py _defaults() -- and had zero readers, so flipping
              "Live Trading -- Enable real money trading" changed no behaviour
              of any kind. A control that looks armed and does nothing is worse
              than no control: an operator flipping it would believe real
              money was enabled, or that a drawdown kill switch was armed.
              They are gone, and what the system actually does is reported
              below, read from the live health endpoint. */}
          <div className="space-y-3">
            <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <p className="text-sm text-white/70">Trading permission</p>
              <p className="text-xs text-white/30">
                Decided by the validated-edge gate in the engine. Not settable
                from the dashboard, by design: widening it is not a UI action.
              </p>
              <div className="mt-2">
                <Badge
                  variant={
                    systemHealth === null
                      ? "warning"
                      : systemHealth.trading_permitted
                        ? "success"
                        : "danger"
                  }
                  size="sm"
                  className="text-[9px]"
                >
                  {systemHealth === null
                    ? "NOT REPORTED"
                    : systemHealth.trading_permitted
                      ? "PERMITTED"
                      : "REFUSED"}
                </Badge>
              </div>
            </div>

            <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <p className="text-sm text-white/70">Execution backend</p>
              <p className="text-xs text-white/30">
                Which broker the engine will actually route an order to. If
                this is not a live venue, nothing here executes real money.
              </p>
              <div className="mt-2">
                <Badge
                  variant={
                    !systemHealth?.execution_backend
                      ? "warning"
                      : systemHealth.execution_backend === "unavailable"
                        ? "danger"
                        : "info"
                  }
                  size="sm"
                  className="text-[9px]"
                >
                  {systemHealth?.execution_backend
                    ? systemHealth.execution_backend.toUpperCase()
                    : "NOT REPORTED"}
                </Badge>
              </div>
            </div>

            <div className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04]">
              <p className="text-sm text-white/70">Kill switch</p>
              <p className="text-xs text-white/30">
                Read from the cross-process state file. A level 3 halt requires
                a two-person confirmation and cannot be cleared from this page.
              </p>
              <div className="mt-2 flex items-center gap-2">
                <Badge
                  variant={
                    systemHealth === null
                      ? "warning"
                      : systemHealth.kill_switch_active
                        ? "danger"
                        : "success"
                  }
                  size="sm"
                  className="text-[9px]"
                >
                  {systemHealth === null
                    ? "NOT REPORTED"
                    : systemHealth.kill_switch_active
                      ? "ACTIVE"
                      : "CLEAR"}
                </Badge>
                {systemHealth?.kill_switch_reason && (
                  <span className="text-[10px] text-white/40 font-mono">
                    {systemHealth.kill_switch_reason}
                  </span>
                )}
              </div>
            </div>
          </div>
        </ChartCard>
      </div>

      {/* ── Appearance (Wave 1) ─────────────────────────────────────── */}
      <ChartCard title="Appearance" subtitle="Theme, font size, density — stored on this device">
        <div className="space-y-4">
          <div>
            <p className="text-[10px] text-white/30 mb-2">Theme {theme === "system" && <span className="text-white/25">— resolving to {resolved}</span>}</p>
            <div className="flex gap-2">
              {(
                [
                  { id: "dark", label: "Dark", Icon: Moon },
                  { id: "light", label: "Light", Icon: Sun },
                  { id: "system", label: "System", Icon: Monitor },
                ] as const
              ).map(({ id, label, Icon }) => (
                <Button
                  key={id}
                  size="sm"
                  className={`h-7 text-xs ${theme === id ? "border-amber-400/50 text-amber-400" : ""}`}
                  onClick={() => setTheme(id)}
                >
                  <Icon className="w-3 h-3 mr-1.5" />
                  {label}
                </Button>
              ))}
            </div>
          </div>
          <div>
            <p className="text-[10px] text-white/30 mb-2">Font size</p>
            <div className="flex gap-2">
              {FONT_SIZE_OPTIONS.map((o) => (
                <Button
                  key={o.id}
                  size="sm"
                  className={`h-7 text-xs ${fontSize === o.id ? "border-amber-400/50 text-amber-400" : ""}`}
                  onClick={() => {
                    setFontSizeState(o.id);
                    persistFontSize(o.id);
                  }}
                >
                  {o.label}
                </Button>
              ))}
            </div>
            <p className="text-[10px] text-white/25 mt-1">Scales every rem-based text and spacing</p>
          </div>
          <div>
            <p className="text-[10px] text-white/30 mb-2">Density</p>
            <div className="flex gap-2">
              {DENSITY_OPTIONS.map((o) => (
                <Button
                  key={o.id}
                  size="sm"
                  className={`h-7 text-xs ${density === o.id ? "border-amber-400/50 text-amber-400" : ""}`}
                  onClick={() => {
                    setDensityState(o.id);
                    persistDensity(o.id);
                  }}
                >
                  {o.label}
                </Button>
              ))}
            </div>
            <p className="text-[10px] text-white/25 mt-1">Compact tightens paddings and gaps</p>
          </div>
        </div>
      </ChartCard>

      {/* ── Browser API credential ─────────────────────────────────── */}
      <ChartCard
        title="API Credential"
        subtitle="Stored only in this browser. The dashboard server never reads or injects a key; the backend decides whether this credential is valid."
      >
        <div className="flex flex-wrap items-start gap-2">
          <Input
            type={apiKeyVisible ? "text" : "password"}
            autoComplete="off"
            placeholder={apiKeySet ? "configured — enter a new key to replace" : "paste QNA API key"}
            value={apiKeyDraft}
            onChange={(e) => setApiKeyDraft(e.target.value)}
            className="font-mono text-xs"
          />
          <Button
            size="sm"
            variant="ghost"
            className="h-7 text-xs"
            onClick={() => setApiKeyVisible((v) => !v)}
            aria-label={apiKeyVisible ? "Hide API key" : "Show API key"}
          >
            {apiKeyVisible ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
          </Button>
          <Button
            size="sm"
            className="h-7 text-xs"
            onClick={saveApiKey}
            disabled={!apiKeyDraft.trim()}
          >
            <Save className="w-3.5 h-3.5 mr-1.5" />
            Save
          </Button>
          {apiKeySet && (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 text-xs text-red-400/70"
              onClick={() => { setApiKeyDraft(""); saveApiKey(); }}
            >
              Clear
            </Button>
          )}
        </div>
        <div className="mt-2 flex items-center gap-2">
          <Badge variant={apiKeySet ? "success" : "warning"} size="sm" className="text-[10px]">
            {apiKeySet ? "CREDENTIAL PRESENT" : "NO CREDENTIAL"}
          </Badge>
          <span className="text-[10px] text-white/40 font-mono">
            {apiKeySet ? "sent as Authorization: ApiKey …" : "authenticated endpoints return 401/403 until set"}
          </span>
        </div>
      </ChartCard>

      {/* ── LLM Provider (server-side settings) ─────────────────────── */}
      <ChartCard
        title="LLM Provider"
        subtitle="Server-side provider used by agents, council, evolution and self-eval. Key is stored masked."
        action={
          <div className="flex items-center gap-2">
            {providerSettings?.error && <Badge variant="danger" size="sm" className="text-[10px]">FILE ERROR</Badge>}
            <Badge variant={providerSettings?.api_key_set ? "success" : "warning"} size="sm" className="text-[10px]">
              {providerSettings?.api_key_set ? `KEY ${providerSettings.api_key_hint}` : "NO KEY"}
            </Badge>
          </div>
        }
      >
        <div className="grid gap-2 md:grid-cols-2">
          <label className="text-[10px] text-white/50 font-mono">
            PROVIDER
            <Input
              value={providerDraft.provider}
              onChange={(e) => setProviderDraft({ ...providerDraft, provider: e.target.value })}
              placeholder="openai | nvidia | anthropic | google | local"
              className="mt-1 font-mono text-xs"
            />
          </label>
          <label className="text-[10px] text-white/50 font-mono">
            MODEL
            <Input
              value={providerDraft.model}
              onChange={(e) => setProviderDraft({ ...providerDraft, model: e.target.value })}
              placeholder="gpt-4o"
              className="mt-1 font-mono text-xs"
            />
          </label>
          <label className="text-[10px] text-white/50 font-mono md:col-span-2">
            BASE URL (custom OpenAI-compatible endpoint; empty = provider default)
            <Input
              value={providerDraft.base_url}
              onChange={(e) => setProviderDraft({ ...providerDraft, base_url: e.target.value })}
              placeholder="https://api.example.com/v1"
              className="mt-1 font-mono text-xs"
            />
          </label>
          <label className="text-[10px] text-white/50 font-mono">
            API KEY {providerSettings?.api_key_set ? `(set ${providerSettings.api_key_hint}; blank keeps it)` : "(unset)"}
            <Input
              type="password"
              value={providerKeyDraft}
              onChange={(e) => setProviderKeyDraft(e.target.value)}
              placeholder={providerSettings?.api_key_set ? "leave blank to keep stored key" : "sk-…"}
              className="mt-1 font-mono text-xs"
              autoComplete="new-password"
            />
          </label>
          <label className="text-[10px] text-white/50 font-mono">
            TIMEOUT (s)
            <Input
              type="number"
              min={1}
              value={providerDraft.timeout_seconds}
              onChange={(e) => setProviderDraft({ ...providerDraft, timeout_seconds: Number(e.target.value) || 60 })}
              className="mt-1 font-mono text-xs"
            />
          </label>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button variant="glow" size="sm" className="h-7 text-xs" onClick={() => void saveProviderSettings()} disabled={providerBusy !== null}>
            {providerBusy === "saving" ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Save className="w-3.5 h-3.5 mr-1.5" />}
            Save
          </Button>
          <Button size="sm" className="h-7 text-xs" onClick={() => void testProvider()} disabled={providerBusy !== null}>
            {providerBusy === "testing" ? <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> : <Activity className="w-3.5 h-3.5 mr-1.5" />}
            Test
          </Button>
          {providerSettings?.api_key_set && (
            <Button variant="ghost" size="sm" className="h-7 text-xs text-red-400/70" onClick={() => void saveProviderSettings(true)} disabled={providerBusy !== null}>
              Clear key
            </Button>
          )}
          <span className="text-[10px] text-white/30 font-mono">{providerSettings?.config_path}</span>
        </div>
        {providerError && <p className="text-[11px] text-red-400 mt-2">{providerError}</p>}
        {providerProbe && (
          <div className="mt-2 flex items-center gap-2">
            <Badge variant={providerProbe.reachable ? "success" : "danger"} size="sm" className="text-[10px]">
              {providerProbe.reachable ? "REACHABLE" : "FAILED"}
            </Badge>
            <span className="text-[10px] text-white/40 font-mono">
              HTTP {providerProbe.status_code ?? "—"}
              {providerProbe.models_count !== undefined ? ` · ${providerProbe.models_count} models` : ""}
              {providerProbe.error ? ` · ${providerProbe.error}` : ""}
            </span>
          </div>
        )}
        <p className="text-[10px] text-white/25 mt-2">
          Test calls <span className="font-mono">GET /models</span> on the endpoint. Environment variables (QNA_LLM_*) override the stored file.
        </p>
      </ChartCard>

      {/* ── Backend API base override (localhost/same-origin only) ───── */}
      <ChartCard
        title="Backend API Base"
        subtitle="Optional override for the QNA backend origin. Only same-origin, localhost, or 127.0.0.1 is honored; any other host is ignored. Empty = default. The LLM provider endpoint is configured in the card above."
      >
        <div className="flex flex-wrap items-start gap-2">
          <Input
            placeholder={apiBase || "not set"}
            value={apiBaseDraft}
            onChange={(e) => setApiBaseDraft(e.target.value)}
            className="font-mono text-xs"
          />
          <Button
            variant="glow"
            size="sm"
            className="h-7 text-xs"
            onClick={testApiBase}
            disabled={apiTest?.state === "loading"}
          >
            {apiTest?.state === "loading" ? (
              <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
            ) : (
              <Activity className="w-3.5 h-3.5 mr-1.5" />
            )}
            Test
          </Button>
          <Button size="sm" className="h-7 text-xs" onClick={saveApiBase}>
            <Save className="w-3.5 h-3.5 mr-1.5" />
            Apply
          </Button>
          {apiBase && (
            <Button variant="ghost" size="sm" className="h-7 text-xs text-red-400/70" onClick={() => { setApiBaseDraft(""); saveApiBase(); }}>
              Clear
            </Button>
          )}
        </div>
        {apiTest && (
          <div className="mt-2 flex items-center gap-2">
            <Badge
              variant={apiTest.state === "ok" ? "success" : apiTest.state === "error" ? "danger" : "info"}
              size="sm"
              className="text-[10px] flex-shrink-0"
            >
              {apiTest.state === "ok" ? "REACHABLE" : apiTest.state === "error" ? "FAILED" : "TESTING"}
            </Badge>
            <span className="text-[10px] text-white/40 font-mono">{apiTest.msg}</span>
          </div>
        )}
        <p className="text-[10px] text-white/25 mt-2">
          Test hits `{"{base}"}/health` with a 6s timeout. Apply takes effect immediately — no reload needed.
        </p>
      </ChartCard>

      {/* ── Data Sources (Wave 1) ───────────────────────────────────── */}
      <ChartCard
        title="Data Sources"
        subtitle="Live probe — what the backend actually answers, not what it claims"
        action={
          <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={probeAll} disabled={probing}>
            <Database className="w-3.5 h-3.5 mr-1.5" />
            Re-probe
          </Button>
        }
      >
        <div className="space-y-2">
          {SOURCES.map((s) => {
            const p = probes[s.id];
            return (
              <div key={s.id} className="flex items-center justify-between gap-3 p-2.5 rounded-lg bg-white/[0.02] border border-white/[0.04]">
                <div className="min-w-0">
                  <p className="text-xs font-medium text-white/70">{s.label}</p>
                  <p className="text-[10px] text-white/30 font-mono">{s.path}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {p && p.state !== "ok" && (
                    <span className="text-[10px] text-white/40 font-mono">{p.detail}</span>
                  )}
                  <Badge
                    variant={!p ? "warning" : p.state === "ok" ? "success" : p.state === "error" ? "danger" : "info"}
                    size="sm"
                    className="text-[9px] flex-shrink-0"
                  >
                    {!p ? "PENDING" : p.state === "ok" ? "OK" : p.state === "error" ? "FAILED" : "PROBE…"}
                  </Badge>
                </div>
              </div>
            );
          })}
        </div>
      </ChartCard>

      {/* ── System config schema + effective values ───────────────── */}
      <ChartCard
        title="System Config Fields"
        subtitle="/api/config/schema · /api/config — declared fields beside effective values"
      >
        {schemaError && <p className="text-[11px] text-red-300 mb-2">{schemaError}</p>}
        {!configSchema && !schemaError ? (
          <p className="text-[11px] text-white/25">Loading schema…</p>
        ) : configSchema?.properties ? (
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead className="text-white/30 text-left">
                <tr className="border-b border-white/[0.06]">
                  <th className="py-1.5 pr-3 font-medium">Field</th>
                  <th className="py-1.5 pr-3 font-medium">Type</th>
                  <th className="py-1.5 pr-3 font-medium">Default</th>
                  <th className="py-1.5 font-medium">Effective</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(configSchema.properties).map(([key, prop]) => {
                  const current = effectiveConfig ? effectiveConfig[key] : undefined;
                  const format = (value: unknown) => {
                    if (value === undefined) return "—";
                    if (Array.isArray(value)) return value.length ? value.join(", ") : "[] (empty)";
                    if (value && typeof value === "object") return JSON.stringify(value);
                    return String(value);
                  };
                  return (
                    <tr key={key} className="border-b border-white/[0.03] align-top">
                      <td className="py-1.5 pr-3 font-mono text-white/70">{key}</td>
                      <td className="py-1.5 pr-3 text-white/40">
                        {prop.type ?? "—"}{prop.items?.type ? `[${prop.items.type}]` : ""}
                      </td>
                      <td className="py-1.5 pr-3 font-mono text-white/35">{format(prop.default)}</td>
                      <td className={`py-1.5 font-mono ${current === undefined ? "text-amber-400/80" : "text-white/70"}`}>
                        {effectiveConfig === null ? "UNKNOWN" : format(current)}
                        {effectiveConfig !== null && current === undefined ? " (not set)" : ""}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-[11px] text-white/25">Schema returned no declared properties.</p>
        )}
        <p className="text-[10px] text-white/25 mt-2">
          Read-only here. The backend validates every write; an unset effective value is shown as
          “not set”, never substituted with the default as if the engine were using it.
        </p>
      </ChartCard>

      {/* ── System config validation ──────────────────────────────── */}
      <ChartCard
        title="System Config"
        subtitle="/api/config · /api/config/validate · /api/config/schema"
      >
        <p className="text-[10px] text-white/25 mb-3">
          Constitutional config (risk limits, cycle interval, active strategies) is read by the
          engine, not the dashboard. Validate it here before relying on any other screen; a
          failing validation is shown, never turned into a green default.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            className="h-7 text-xs"
            onClick={async () => {
              setConfigCheckError(null);
              try {
                const result = await configApi.validate();
                setConfigCheck({ valid: result.valid, errors: result.errors });
              } catch (e) {
                setConfigCheck(null);
                setConfigCheckError(e instanceof Error ? e.message : String(e));
              }
            }}
          >
            <Shield className="w-3.5 h-3.5 mr-1.5" />
            Validate config
          </Button>
          {configCheck && (
            <Badge variant={configCheck.valid ? "success" : "danger"}>
              {configCheck.valid ? "VALID" : `${configCheck.errors.length} error(s)`}
            </Badge>
          )}
          {configCheckError && <span className="text-xs text-red-300">{configCheckError}</span>}
        </div>
        {configCheck && !configCheck.valid && (
          <ul className="mt-2 space-y-1 text-[11px] text-red-300">
            {configCheck.errors.map((message) => (
              <li key={message}>• {message}</li>
            ))}
          </ul>
        )}
      </ChartCard>

      {/* ── Danger Zone (Wave 1) ────────────────────────────────────── */}
      <ChartCard title="Danger Zone" subtitle="Irreversible on this device">
        <p className="text-[10px] text-white/25 mb-3">
          Clears localStorage, sessionStorage and Cache Storage: credential drafts, appearance
          preferences, the LLM base override, and any cached session on the dashboard only.
          Backend state — live risk config, the trade journal, broker connections — is untouched.
          The page reloads after clearing.
        </p>
        {!confirmWipe ? (
          <Button
            variant="ghost"
            size="sm"
            className="h-7 text-xs text-red-400/70 hover:text-red-400"
            onClick={() => setConfirmWipe(true)}
          >
            <Trash2 className="w-3.5 h-3.5 mr-1.5" />
            Clear local data
          </Button>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-red-400">Sure? This cannot be undone.</span>
            <Button
              variant="glow"
              size="sm"
              className="h-7 text-xs text-red-400 border-red-400/40"
              onClick={wipeLocal}
            >
              Confirm clear
            </Button>
            <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={() => setConfirmWipe(false)}>
              Cancel
            </Button>
          </div>
        )}
      </ChartCard>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <ErrorBoundary>
      <SettingsContent />
    </ErrorBoundary>
  );
}
