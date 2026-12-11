#!/usr/bin/env python3
"""Classify live QNA strategies for forex evidence suitability.

A strategy is included only when its code and declared indicators are
price-only and single-symbol. Exclusions are explicit and reasoned; nothing is
silently skipped.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

from quant_nanggroe.engine.strategies import StrategyRegistry, list_strategies

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "data" / "forex_evidence" / "strategy_universe.json"
OUT.parent.mkdir(parents=True, exist_ok=True)

VOLUME_PATTERNS = [
    r'["\']volume["\']',
    r"\.volume\b",
    r"\bvolume_(?:delta|profile|ratio|ma|sma|spike|breakout|weighted)\b",
    r"\bobv\b",
    r"\bvwap\b",
    r"\bdollar_volume\b",
    r"\bamihud\b",
    r"\bliquidity\b",
    r"\bmicrostructure\b",
    r"\border_flow\b",
    r"\bdark_pool\b",
    r"\bmarket_profile\b",
    r"\bwyckoff\b",
]
CRYPTO_PATTERNS = [
    r"\bfunding(?:_rate|_fee)?\b",
    r"\bopen_interest\b",
    r"\bon[-_]?chain\b",
    r"\bdefi\b",
    r"\bstablecoin\b",
    r"\bhashrate\b",
    r"\bcrypto\b",
    r"\bperpetual\b",
    r"\bbasis_trade\b",
]
ALT_DATA_PATTERNS = [
    r"\bnews\b",
    r"\bsentiment\b",
    r"\bearnings\b",
    r"\bfundamental\b",
    r"\bpositioning\b",
    r"\bdark_pool\b",
    r"\boptions?\b",
    r"\bimplied_vol\b",
    r"\beconomic\b",
    r"\bmacro\b",
    r"\balternative_data\b",
    r"\battention\b",
    r"\bsocial\b",
    r"\bcot\b",
]
MULTI_SYMBOL_PATTERNS = [
    r"\bpairs?_trading\b",
    r"\bpair_trade\b",
    r"\bstat_arb\b",
    r"\bbasket\b",
    r"\brelative_value\b",
    r"\bcross_section",
    r"\blead_lag\b",
    r"\bcointegration\b",
    r"\bmulti_symbol\b",
    r"\bmulti[-_]asset\b",
    r"\bcorrelation\b",
    r"\buniverse\b",
]
ADAPTER_STRATEGIES = {
    "qlib_adapter": "adapter has no model/features wired in this repo",
    "quantdinger_adapter": "adapter always holds without a wrapped QuantDinger strategy",
    "quantmuse_adapter": "adapter needs a stock-selection model and wrapped strategy",
}
DOMAIN_MISMATCH = {
    "gold_inflation": "gold/inflation inputs absent; code is generic momentum mislabeled as gold",
    "commodity_trend": "commodity inputs absent; code is a duplicate MA crossover",
    "quality_factor": "fundamental quality inputs absent; code is a low-volatility duplicate",
    "vol_risk_premium": "implied-vol/options inputs absent; spot FX cannot sell volatility premium",
    "market_anomalies": "equity calendar anomalies; no FX-specific evidence",
    "calendar_month_effect": "monthly seasonality needs multi-year data; 1h window is only 2 years",
}
CARRY_PATTERNS = [
    r"\bcarry\b",
    r"\brollover\b",
    r"\bswap\b",
    r"\binterest_rate\b",
    r"\byield_curve\b",
    r"\bbond\b",
]
EXTERNAL_PATTERNS = [
    r"\bkronos\b",
    r"\bxgboost\b",
    r"\blightgbm\b",
    r"\bcatboost\b",
    r"\btorch\b",
    r"\btensorflow\b",
]


def match_any(patterns, text):
    return sorted({p for p in patterns if re.search(p, text, re.IGNORECASE)})


def tunable_params(source: str):
    names = set()
    for match in re.finditer(r"_parameters\.get\(\s*[\"']([^\"']+)[\"']", source):
        names.add(match.group(1))
    return sorted(names)


def main():
    rows = []
    for name in sorted(list_strategies()):
        cls = StrategyRegistry.get(name)
        if cls is None:
            rows.append({"strategy": name, "include": False, "reason": "registry_missing"})
            continue
        try:
            path = inspect.getsourcefile(cls) or ""
            source = Path(path).read_text(encoding="utf-8", errors="replace") if path else ""
        except OSError:
            path, source = "", ""
        indicators = [str(x) for x in (getattr(cls, "required_indicators", []) or [])]
        declared = " ".join(indicators).lower()
        text = source + "\n" + declared
        params = tunable_params(source)

        flags = {}
        for label, patterns in (
            ("volume", VOLUME_PATTERNS),
            ("crypto", CRYPTO_PATTERNS),
            ("alt_data", ALT_DATA_PATTERNS),
            ("multi_symbol", MULTI_SYMBOL_PATTERNS),
            ("carry", CARRY_PATTERNS),
            ("external_model", EXTERNAL_PATTERNS),
        ):
            hits = match_any(patterns, text)
            if hits:
                flags[label] = hits
        if name in ADAPTER_STRATEGIES:
            flags["adapter"] = [ADAPTER_STRATEGIES[name]]
        if name in DOMAIN_MISMATCH:
            flags["domain_mismatch"] = [DOMAIN_MISMATCH[name]]

        include = not flags
        reasons = sorted(flags)
        rows.append(
            {
                "strategy": name,
                "class": cls.__name__,
                "path": str(Path(path).relative_to(REPO)) if path else None,
                "required_indicators": indicators,
                "tunable_params": params,
                "tunable_param_count": len(params),
                "include": include,
                "exclusion_reasons": reasons,
                "matched_patterns": flags,
                "admissible_candidate": bool(include and len(params) >= 1),
            }
        )

    payload = {
        "generated_by": "scripts/classify_fx_strategies.py",
        "rule": "price-only single-symbol FX; volume/crypto/alt-data/multi-symbol/carry/external excluded",
        "counts": {
            "total": len(rows),
            "included": sum(1 for r in rows if r["include"]),
            "excluded": sum(1 for r in rows if not r["include"]),
            "admissible_candidates": sum(1 for r in rows if r["admissible_candidate"]),
        },
        "strategies": rows,
    }
    OUT.write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload["counts"], indent=2))
    print("\nINCLUDED:")
    for row in rows:
        if row["include"]:
            print(f"  {row['strategy']:32s} params={row['tunable_param_count']} {row['tunable_params']}")
    print("\nEXCLUDED BY REASON:")
    for reason in (
        "volume",
        "crypto",
        "alt_data",
        "multi_symbol",
        "carry",
        "external_model",
        "adapter",
        "domain_mismatch",
        "registry_missing",
    ):
        names = [r["strategy"] for r in rows if reason in r.get("exclusion_reasons", [])]
        if names:
            print(f"  {reason}: {len(names)} -> {', '.join(names)}")
    print(f"\nWROTE {OUT}")


if __name__ == "__main__":
    main()