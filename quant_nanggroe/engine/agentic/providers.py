"""Provider registration + strategy discovery — extracted from autonomous.py.

Standalone functions that don't depend on AutonomousPipeline.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Critical import verification
# ---------------------------------------------------------------------------

_CRITICAL_MODULES: list[tuple[str, str]] = [
    ("quant_nanggroe.engine.strategy_lifecycle", "StrategyLifecycleManager"),
    ("quant_nanggroe.engine.llm_router", "get_llm_router"),
    ("quant_nanggroe.engine.execution.builder", "build_execution_manager"),
]
_SEMI_CRITICAL_MODULES: list[tuple[str, str, str]] = [
    ("quant_nanggroe.engine.agentic.final_decider", "FinalDecider", "FinalDecider"),
    ("quant_nanggroe.engine.analytics.pnl_evaluator", "PnLEvaluator", "PnLEvaluator"),
    ("quant_nanggroe.engine.agentic.trade_lifecycle", "TradeLifecycleManager", "TradeLifecycleManager"),
]


def verify_critical_imports() -> list[str]:
    """Verify critical QNA modules are importable. Logs ERROR for failures."""
    failures: list[str] = []
    for mod_path, attrs in _CRITICAL_MODULES:
        try:
            importlib.import_module(mod_path)
        except ImportError as exc:
            logger.error("CRITICAL import failed: %s.%s — %s", mod_path, attrs, exc)
            failures.append(f"{mod_path}.{attrs}")
    for mod_path, class_name, label in _SEMI_CRITICAL_MODULES:
        try:
            importlib.import_module(mod_path)
        except ImportError as exc:
            logger.warning("Semi-critical import failed: %s.%s — %s", mod_path, class_name, exc)
            failures.append(f"{mod_path}.{class_name}")
    if failures:
        logger.warning("verify_critical_imports: %d module(s) unavailable — pipeline will run with degraded functionality", len(failures))
    else:
        logger.info("verify_critical_imports: all critical modules OK")
    return failures


# ---------------------------------------------------------------------------
# Free LLM provider configs
# ---------------------------------------------------------------------------

FREE_PROVIDERS: dict[str, dict[str, Any]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "models": {"deep_thinking": "llama-3.3-70b-versatile", "standard": "llama3-70b-8192", "quick": "llama3-8b-8192"},
        "api_key_env": "GROQ_API_KEY",
        "priority": 10,
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "models": {"deep_thinking": "deepseek-chat", "standard": "deepseek-chat", "quick": "deepseek-chat"},
        "api_key_env": "DEEPSEEK_API_KEY",
        "priority": 20,
    },
    "huggingface": {
        "base_url": "https://api-inference.huggingface.co/v1",
        "models": {"deep_thinking": "meta-llama/Meta-Llama-3-70B-Instruct", "standard": "Qwen/Qwen2.5-72B-Instruct", "quick": "microsoft/Phi-3-mini-4k-instruct"},
        "api_key_env": "HUGGINGFACE_API_KEY",
        "priority": 30,
    },
    "nous": {
        "base_url": "https://api.nousresearch.com/v1",
        "models": {"deep_thinking": "hermes-3-llama-3.1-70b", "standard": "hermes-3-llama-3.1-70b", "quick": "hermes-3-llama-3.1-8b"},
        "api_key_env": "NOUS_API_KEY",
        "priority": 40,
    },
    "9router": {
        "base_url": "http://localhost:20128/v1",
        "models": {"deep_thinking": "combo", "standard": "combo", "quick": "combo"},
        "api_key_env": "N9ROUTER_API_KEY",
        "priority": 1,
    },
}


def register_free_providers(router) -> None:
    """Register free LLM providers into an existing LLMRouter instance."""
    from quant_nanggroe.engine.llm_router import LLMProvider, ModelTier, ProviderConfig
    for name, cfg in FREE_PROVIDERS.items():
        api_key = os.environ.get(cfg["api_key_env"], "")
        is_localhost = "localhost" in cfg["base_url"] or "127.0.0.1" in cfg["base_url"]
        if not api_key and not is_localhost:
            logger.info("Skipping free provider %s: no %s env var", name, cfg["api_key_env"])
            continue
        try:
            provider_enum = LLMProvider(name.upper())
        except ValueError:
            provider_enum = None
        models_map = {}
        for tier_str, model_name in cfg["models"].items():
            tier = ModelTier(tier_str)
            models_map[tier] = model_name
        config_kwargs = {
            "provider": provider_enum or name,
            "base_url": cfg["base_url"],
            "models": models_map,
            "priority": cfg["priority"],
            "enabled": True,
        }
        if api_key:
            config_kwargs["api_key"] = api_key
        config = ProviderConfig(**config_kwargs)
        router.add_provider(config)
        logger.info("Registered free provider: %s (key ends with ...%s)", name, api_key[-4:])


# ---------------------------------------------------------------------------
# Strategy auto-discovery
# ---------------------------------------------------------------------------

def discover_strategies(
    directory: str | None = None,
    base_class: type | None = None,
) -> dict[str, type]:
    """Auto-discover strategy classes from a directory."""
    if directory is None:
        dir_path = Path(__file__).resolve().parent.parent / "strategies"
    else:
        dir_path = Path(directory)
    if not dir_path.is_dir():
        logger.warning("Strategy directory not found: %s — trying legacy path", dir_path)
        legacy_path = Path(__file__).resolve().parent.parent / "strategy" / "strategies"
        if legacy_path.is_dir():
            dir_path = legacy_path
            logger.info("Falling back to canonical strategy dir: %s", legacy_path)
        else:
            logger.warning("No strategy directory found at either location")
            return {}
    discovered: dict[str, type] = {}
    for fpath in sorted(dir_path.iterdir()):
        if fpath.suffix != ".py" or fpath.name == "__init__.py":
            continue
        mod_name = fpath.stem
        try:
            mod = importlib.import_module(f"quant_nanggroe.engine.strategies.{mod_name}")
        except Exception as exc:
            logger.debug("Skipping %s: %s", mod_name, exc)
            continue
        for name, obj in inspect.getmembers(mod, inspect.isclass):
            if obj.__module__ != mod.__name__:
                continue
            if base_class is not None and not issubclass(obj, base_class):
                continue
            if base_class is None and not name.endswith("Strategy"):
                continue
            discovered[discovery_key(name)] = obj
    logger.info("Auto-discovered %d strategies from %s", len(discovered), dir_path)
    return discovered


def discovery_key(class_name: str) -> str:
    """The discovery vocabulary: CamelCase class name -> snake_case key.

    Extracted (2026-10-26) because it is the bridge between TWO name
    vocabularies that must agree: ``discover_strategies`` keys instances by
    this form, while the decorator registry keys by the class's ``name``
    attribute. autonomous.py's RegimeFilter intersection once compared the
    two raw — registry names vanished from regime-filtered cycles (defect D1,
    strategy-readiness audit 2026-10-26). Use this to translate a registry
    name's CLASS into its discovery key before set membership tests.
    """
    return "".join(f"_{c.lower()}" if c.isupper() else c for c in class_name).lstrip("_")
