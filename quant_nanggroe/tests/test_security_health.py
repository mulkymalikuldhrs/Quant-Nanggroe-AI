"""The security health check must be able to report HEALTHY.

`_check_security()` in engine/api/health.py used to run:

    from quant_nanggroe.security import KeyVault

`KeyVault` is a real class (security/keyvault.py) but the package's
`__init__.py` is a PEP 562 lazy `__getattr__`:

    def __getattr__(name):
        return importlib.import_module(f".{name}", __package__)

That resolves SUBMODULE names only — "keyvault", "auth", "audit". It never
resolves a class living inside one. So the import raised ImportError on every
call and the check returned DEGRADED unconditionally.

This is the same failure mode as the LERS and dashboard defects: a check that
reads as present, reports a real-sounding status, and can never reach the good
outcome. `except ImportError` was present and correct, which is exactly why it
was invisible — the handler swallowed the failure and reported a plausible
value.

Static analysis, no service wiring, no API route execution. Constructing
KeyVault() here is a local object with no broker or network attachment; the
one thing this test deliberately does NOT do is call the route function.
"""
import ast
import pathlib

HEALTH_PY = (
    pathlib.Path(__file__).resolve().parents[1] / "engine" / "api" / "health.py"
)
SECURITY_INIT = (
    pathlib.Path(__file__).resolve().parents[1] / "security" / "__init__.py"
)


def test_keyvault_imports_from_where_it_actually_lives():
    """The import in the health check must resolve."""
    from quant_nanggroe.security.keyvault import KeyVault

    assert KeyVault is not None
    # Construction is local: no broker, no network, no MT5.
    assert KeyVault() is not None


def test_health_check_imports_the_class_not_the_package():
    """`from quant_nanggroe.security import KeyVault` can never succeed."""
    tree = ast.parse(HEALTH_PY.read_text(encoding="utf-8"))
    imports = [
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    ]
    assert (
        "quant_nanggroe.security.keyvault",
        "KeyVault",
    ) in imports, "the import must name the module the class lives in"
    # Checked structurally, not textually: the docstring quotes the broken
    # form, so a substring search matches its own explanation.
    assert (
        "quant_nanggroe.security",
        "KeyVault",
    ) not in imports, (
        "the lazy __getattr__ in security/__init__.py resolves submodules only, "
        "so this import raises ImportError and the check reports DEGRADED forever"
    )

def test_lazy_getattr_still_cannot_expose_classes():
    """Pin the cause, so the shortcut is not reintroduced as an 'optimisation'.

    This is the trap: `from quant_nanggroe.security import KeyVault` looks
    cleaner than importing the module path, and it works for every submodule.
    It fails for every class.
    """
    tree = ast.parse(SECURITY_INIT.read_text(encoding="utf-8"))
    has_lazy_getattr = any(
        isinstance(n, ast.FunctionDef) and n.name == "__getattr__" for n in tree.body
    )
    assert has_lazy_getattr, (
        "security/__init__.py no longer uses a lazy __getattr__; if it was "
        "replaced with real re-exports, this test can be retired -- but then "
        "re-verify every `from quant_nanggroe.security import X` in the repo"
    )


def test_check_still_distinguishes_missing_module_from_broken_one():
    """A missing module is DEGRADED; a broken one is UNHEALTHY. Keep both."""
    src = HEALTH_PY.read_text(encoding="utf-8")
    body = src.split("def _check_security", 1)[1].split("\ndef ", 1)[0]
    assert "except ImportError" in body, "DEGRADED branch was dropped"
    assert "except Exception" in body, "UNHEALTHY branch was dropped"
    assert "HealthStatus.DEGRADED" in body
    assert "HealthStatus.UNHEALTHY" in body
