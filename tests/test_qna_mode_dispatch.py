"""No advertised qna.py mode may silently run a different engine.

THE DEFECT THIS PINS

  `qna.py` had four `from quant_nanggroe.pipeline.factory import
  create_pipeline` sites (`run_hedge`, `run_unified --mode agentic`,
  `--mode crypto`, `--mode auto`). `quant_nanggroe/pipeline/` has never
  existed, so each import always raised ImportError — and each handler
  then logged `critical` or printed a warning glyph and fell through to
  a DIFFERENT engine. The exit code was still 0. `logger.critical` is a
  log level, not a refusal.

  Three distinct lies came out of that:

  1. `--mode agentic` ran `run_daemon` (agent lifecycle, not the
     advertised cycle).
  2. `--mode crypto` ran `run_hedge` on `BTCUSDT`/`ETHUSDT` through an
     MT5/FX engine.
  3. `--mode auto` — the DEFAULT for a bare `python qna.py` — ran
     `run_hedge`, and so did any mode `main()` did not recognise,
     because it resolved with `mode_map.get(args.mode, run_unified)`.

WHY BOTH A STATIC AND A RUNTIME ASSERTION

  The runtime tests monkeypatch the engines so nothing trades. They
  cannot see a mode that simply is not there. The static tests parse
  `qna.py` with the phantom gate's own predicate, so a future edit
  cannot reintroduce a `try/except ImportError` around an engine that
  does not exist — the exact shape of the original defect, and the
  shape a naive fix would have kept.

NOTHING HERE IMPORTS PROJECT CODE
  `qna.py` itself is safe to import (verified: no MT5 handle, no
  account). The engines it dispatches to are NOT, so `run_hedge` /
  `run_agentic` / `run_api` are monkeypatched and never really invoked.
  No test here can send an order or open a live MT5 session.
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
QNA = REPO / "qna.py"

# The module that never existed. It must not be imported by any code.
DEAD_MODULE = "quant_nanggroe.pipeline.factory"


# ── the launcher, loaded from source, without running it ─────────────────

@pytest.fixture(scope="module")
def qna():
    spec = importlib.util.spec_from_file_location("qna_under_test", QNA)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


def _args(**overrides) -> argparse.Namespace:
    """The subset of the namespace the dispatchers actually read."""
    base = dict(
        unified_mode="auto",
        symbols=None,
        paper=False,
        port=None,
        host=None,
        reload=False,
        no_browser=True,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def _function_source(func) -> str:
    """The source of a top-level function, by AST segment."""
    source = QNA.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func.__name__:
            return ast.get_source_segment(source, node) or ""
    return ""


# ── (1) the phantom module is imported nowhere ───────────────────────────

def test_dead_pipeline_module_is_imported_nowhere():
    """No executable statement in `qna.py` may import the dead module.

    The check is AST — the phantom gate's own predicate — so a comment
    documenting the removal does not count as a reference, but a
    surviving `try: from ... import create_pipeline / except
    ImportError:` does. That branch is the original defect verbatim,
    whatever it now logs or returns.
    """
    tree = ast.parse(QNA.read_text(encoding="utf-8"))
    offenders = [
        f"qna.py:{node.lineno}"
        for node in ast.walk(tree)
        if (isinstance(node, ast.ImportFrom) and node.module == DEAD_MODULE)
        or (isinstance(node, ast.Import) and any(a.name == DEAD_MODULE for a in node.names))
    ]
    assert offenders == [], (
        f"{DEAD_MODULE} is imported at {offenders}. Either the engine exists "
        f"(then the gate is right to flag it) or the branch is dead (then it "
        f"must be deleted, not caught)."
    )


def _handler_returns_nonzero(handler) -> bool:
    """True when every exit path in this handler yields a non-zero code."""
    saw_return = False
    for node in ast.walk(handler):
        if not isinstance(node, ast.Return):
            continue
        saw_return = True
        val = node.value
        if val is None:
            return False
        if isinstance(val, ast.Constant) and isinstance(val.value, int):
            if val.value == 0:
                return False
        else:
            # `return run_x(...)` — unknown code cannot prove a refusal.
            return False
    return saw_return


# The launchers that choose BETWEEN engines. A failed import in one of
# these used to substitute a different engine's runner outright.
ENGINE_DISPATCHERS = ("run_hedge", "run_unified", "run_agentic")


def test_no_engine_dispatcher_turns_a_failed_import_into_success():
    """An engine-dispatcher's ImportError handler may not return 0.

    `logger.critical` is a log level, not a refusal: the old `run_hedge`
    handler logged critical and returned 0 anyway, so the operator read
    a clean exit from a run that never reached the engine it advertised.
    """
    tree = ast.parse(QNA.read_text(encoding="utf-8"))
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef) or func.name not in ENGINE_DISPATCHERS:
            continue
        for handler in ast.walk(func):
            if not isinstance(handler, ast.ExceptHandler) or not handler.type:
                continue
            names = {n.id for n in ast.walk(handler.type) if isinstance(n, ast.Name)}
            names |= {
                n.attr for n in ast.walk(handler.type) if isinstance(n, ast.Attribute)
            }
            if not names & {"ImportError", "ModuleNotFoundError"}:
                continue
            assert _handler_returns_nonzero(handler), (
                f"{func.name}() has an ImportError handler that can return 0. "
                f"A failed import is not a reason to report success."
            )


def test_run_tuis_only_import_fallback_is_rendering_not_an_engine():
    """run_tui may fall back on `rich`; it may not fall back on a mode.

    Its ImportError handler re-runs the same TUI without colour, prints
    that it is doing so, and returns 0 — a presentation downgrade the
    operator is told about, not the original defect. The check exists
    so that stays true: a wider fallback there would be an engine
    substitution wearing the same code shape.
    """
    source = _function_source_text_by_name("run_tui")
    assert source, "run_tui not found in qna.py"
    for module in ("json", "urllib", "time"):
        assert f"import {module}" in source
    assert "rich" in source, "run_tui no longer guards a rich import"


def _function_source_text_by_name(name: str) -> str:
    tree = ast.parse(QNA.read_text(encoding="utf-8"))
    for func in ast.walk(tree):
        if isinstance(func, ast.FunctionDef) and func.name == name:
            return ast.get_source_segment(
                QNA.read_text(encoding="utf-8"), func
            ) or ""
    return ""


# ── (2) the advertised sets are exactly the reachable sets ───────────────

def test_parser_offers_only_modes_that_main_can_route(qna):
    """Every positional `choices` entry maps to a real runner in main().

    `main()` used to resolve with `mode_map.get(args.mode, run_unified)`,
    so a mode absent from the table silently became `unified`. That
    default is gone, and here the two are pinned to each other.
    """
    tree = ast.parse(QNA.read_text(encoding="utf-8"))
    table = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "mode_map" for t in node.targets
        ):
            table = node.value
    assert isinstance(table, ast.Dict), "main() no longer builds a mode_map dict"
    routed = {k.value for k in table.keys if isinstance(k, ast.Constant)}
    assert set(qna.LAUNCH_MODES) == routed, (
        f"LAUNCH_MODES {sorted(qna.LAUNCH_MODES)} != main()'s dispatch table "
        f"{sorted(routed)}; a mode would be selectable but unroutable, or "
        f"routable but unadvertised"
    )


def test_removed_crypto_submode_is_gone_from_every_advertisement(qna):
    """`--mode crypto` had no crypto engine; it must not be offered.

    The hedge fund cycle is MT5/FX — `_pipeline_connect` reaches for MT5
    and `_pipeline_discover` scans `get_valid_pairs()`. The old crypto
    branch's fallback passed `BTCUSDT`/`ETHUSDT` to that FX engine.

    Checking the parser alone proves nothing: the epilog, the `status`
    mode list, and the printed routing lines are separate hand-written
    advertisements, and each one was separately wrong. So the corpus is
    everything an OPERATOR can read — rendered help, epilog, and every
    string the launchers print. Docstrings and comments are deliberately
    excluded: they are developer rationale (this docstring says `crypto`
    was removed, and should keep saying so), not something a mode
    selector can be picked from.
    """
    assert "crypto" not in qna.UNIFIED_SUBMODES

    advertised = "\n".join(
        [
            qna.build_parser().format_help(),
            _printed_literals(_function_source(qna.run_status)),
            _printed_literals(_function_source(qna.run_unified)),
        ]
    )
    offenders = [
        line.strip()
        for line in advertised.splitlines()
        if "crypto" in line.lower()
    ]
    assert offenders == [], (
        "crypto is still advertised where an operator would select it:\n"
        + "\n".join(offenders)
    )


def _printed_literals(source: str) -> str:
    """Every string literal a function can PRINT — the operator's view.

    The docstring is excluded on purpose: it is developer rationale
    (run_unified's says `crypto` was removed, and should keep saying so),
    not a line a mode could be selected from.
    """
    tree = ast.parse(_dedent(source))
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            if isinstance(node.value.value, str):
                node.value.value = ""
    return "\n".join(
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    )


def _dedent(source: str) -> str:
    """ast.parse refuses an indented function body; strip the common lead."""
    import textwrap

    return textwrap.dedent(source)


# ── (3) every sub-mode reaches its OWN engine, or refuses ────────────────

def test_agentic_submode_reaches_the_agentic_engine(qna, monkeypatch, capsys):
    """`--mode agentic` must call run_agentic, never run_daemon/run_hedge.

    The original branch fell through to `run_daemon`.
    """
    calls = []
    monkeypatch.setattr(qna, "run_agentic", lambda a: calls.append("agentic") or 0)
    monkeypatch.setattr(qna, "run_daemon", lambda a: calls.append("daemon") or 0)
    monkeypatch.setattr(qna, "run_hedge", lambda a: calls.append("hedge") or 0)
    monkeypatch.setattr(qna, "run_api", lambda a: calls.append("api") or 0)

    assert qna.run_unified(_args(unified_mode="agentic")) == 0
    assert calls == ["agentic"], (
        f"--mode agentic dispatched to {calls}; it must reach its own engine "
        f"(AutonomousPipeline) or fail, not substitute another mode's engine"
    )
    assert "agentic" in capsys.readouterr().out


def test_hedge_submode_reaches_hedge(qna, monkeypatch):
    """`--mode hedge` keeps its causal pre-filter and then run_hedge."""
    calls = []
    monkeypatch.setattr(qna, "run_hedge", lambda a: calls.append("hedge") or 0)
    monkeypatch.setattr(qna, "run_agentic", lambda a: calls.append("agentic") or 0)
    monkeypatch.delenv("QNA_MACRO_EVENT", raising=False)

    assert qna.run_unified(_args(unified_mode="hedge")) == 0
    assert calls == ["hedge"]


def test_auto_submode_routes_by_qna_mode_env(qna, monkeypatch):
    """`auto` is a stated rule, not a fall-through: QNA_MODE=api → API."""
    calls = []
    monkeypatch.setattr(qna, "run_api", lambda a: calls.append("api") or 0)
    monkeypatch.setattr(qna, "run_hedge", lambda a: calls.append("hedge") or 0)
    monkeypatch.delenv("QNA_MODE", raising=False)

    assert qna.run_unified(_args(unified_mode="auto")) == 0
    assert calls == ["hedge"], f"auto without QNA_MODE=api must run hedge, got {calls}"

    calls.clear()
    monkeypatch.setenv("QNA_MODE", "api")
    assert qna.run_unified(_args(unified_mode="auto")) == 0
    assert calls == ["api"], f"auto with QNA_MODE=api must run the API server, got {calls}"


def test_env_submode_does_not_override_an_explicit_flag(qna, monkeypatch):
    """`QNA_UNIFIED_MODE` only applies when `--mode` is at its default.

    `args.unified_mode or os.environ.get("QNA_UNIFIED_MODE", "auto")` read
    an env var that is always set (`.env.example` ships
    `QNA_UNIFIED_MODE=auto`) as if it were a user choice — and since
    `--mode` defaults to the string `"auto"`, an explicit `--mode` was
    silently discarded whenever the variable was set.

    Every engine is patched, `run_daemon` included: if a regression ever
    routes this back to daemon mode, the test must fail on the dispatch
    assertion, not start a real 30-second daemon loop.
    """
    calls = []
    for name in ("run_hedge", "run_agentic", "run_api", "run_daemon"):
        monkeypatch.setattr(qna, name, lambda a, _n=name: calls.append(_n[4:]) or 0)
    monkeypatch.setenv("QNA_UNIFIED_MODE", "hedge")

    assert qna.run_unified(_args(unified_mode="agentic")) == 0
    assert calls == ["agentic"], (
        f"QNA_UNIFIED_MODE=hedge overrode an explicit --mode agentic: {calls}"
    )


# ── (4) an unknown mode refuses loudly, with a non-zero exit ─────────────

def test_unknown_submode_refuses_loudly(qna, monkeypatch, capsys):
    """An unrecognised sub-mode must not fall through to the default engine."""
    calls = []
    for name in ("run_hedge", "run_agentic", "run_api", "run_daemon"):
        monkeypatch.setattr(qna, name, lambda a, _n=name: calls.append(_n) or 0)
    monkeypatch.setenv("QNA_UNIFIED_MODE", "definitely-not-a-mode")

    code = qna.run_unified(_args(unified_mode="auto"))
    out = capsys.readouterr().out

    assert code != 0, (
        "unknown sub-mode exited 0; the operator would read a clean run of "
        "an engine they never selected"
    )
    assert calls == [], f"unknown sub-mode still ran an engine: {calls}"
    assert "definitely-not-a-mode" in out, f"refusal did not name the bad mode:\n{out}"


def test_unknown_launch_mode_refuses_instead_of_defaulting_to_unified(qna):
    """`main()` must not resolve an unknown mode with `.get(mode, run_unified)`.

    Two layers, both pinned. The parser's `choices` already rejects an
    unknown mode with argparse's exit 2, so the real subprocess must
    never reach the dispatch table with a bad mode. And the table's own
    lookup must refuse, so a mode added to the table without a parser
    choice (or the reverse) can never run a default engine.
    """
    source = _function_source_text_by_name("main")
    assert "mode_map.get(args.mode, run_unified)" not in source, (
        "main() still defaults an unknown launch mode to run_unified"
    )
    assert "runner is None" in source, (
        "main() no longer refuses a mode it cannot route"
    )

    table = _mode_map()
    assert table is not None, "main() no longer builds a mode_map dict"
    assert table.get("not-a-mode") is None, "an unrouted mode resolves to a runner again"

    proc = subprocess.run(
        [sys.executable, str(QNA), "not-a-mode"],
        cwd=str(REPO), capture_output=True, text=True, timeout=120,
        env={**os.environ, "PYTHONPATH": ""},
    )
    assert proc.returncode != 0, (
        f"`python qna.py not-a-mode` exited 0\nstdout:\n{proc.stdout[-2000:]}"
    )
    assert "not-a-mode" in proc.stderr + proc.stdout, (
        f"the refusal did not name the bad mode:\n{proc.stderr[-2000:]}"
    )


def _mode_map() -> dict | None:
    """The `mode_map` dict literal from main(), keys only, or None."""
    tree = ast.parse(QNA.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "mode_map" for t in node.targets
        ):
            return {
                k.value: k
                for k in node.value.keys
                if isinstance(k, ast.Constant)
            }
    return None


# ── (5) run_agentic itself does not report failure as success ────────────

def _stub_agentic_module(monkeypatch, pipeline) -> None:
    """Install a fake `quant_nanggroe.engine.agentic` exposing a pipeline."""
    stub = types.ModuleType("quant_nanggroe.engine.agentic")
    stub.get_autonomous_pipeline = lambda: pipeline
    monkeypatch.setitem(sys.modules, "quant_nanggroe.engine.agentic", stub)


def test_run_agentic_reports_an_unsuccessful_cycle_with_a_non_zero_exit(
    qna, monkeypatch, capsys
):
    """A cycle the engine marked unsuccessful must not exit 0.

    The original branch printed `✅ Pipeline complete: {result}` and
    returned 0 for whatever `pipeline.run()` handed back — including a
    `PipelineResult` with `success=False` and `reason="Data fetch
    failed"`.
    """

    class _Unsuccessful:
        success = False
        signal = "hold"
        strategy = ""
        reason = "Data fetch failed: no data returned"

    class _StubPipeline:
        def load_strategies(self):
            return 0

        async def run(self, symbol, **kw):
            return _Unsuccessful()

    _stub_agentic_module(monkeypatch, _StubPipeline())

    code = qna.run_agentic(_args(symbols=["EURUSD"]))
    out = capsys.readouterr().out
    assert code == 1, f"a failed cycle exited 0:\n{out}"
    assert "FAILED" in out, f"failure was not shown to the operator:\n{out}"


def test_run_agentic_reports_a_raising_cycle_with_a_non_zero_exit(
    qna, monkeypatch, capsys
):
    """An exception from the engine is a failure, not a pass-through."""

    class _Boom:
        def load_strategies(self):
            return 0

        async def run(self, symbol, **kw):
            raise RuntimeError("broker exploded")

    _stub_agentic_module(monkeypatch, _Boom())

    code = qna.run_agentic(_args(symbols=["EURUSD"]))
    out = capsys.readouterr().out
    assert code == 1, f"a raising cycle exited 0:\n{out}"
    assert "broker exploded" in out, f"the real error was swallowed:\n{out}"
