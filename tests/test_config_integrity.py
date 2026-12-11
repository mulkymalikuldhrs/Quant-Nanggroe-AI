"""Config-integrity regressions: discovery paths and Alembic wiring.

Both failures were silent in production use:

* ``engine.registry.SCAN_DIRS`` named ``engine.memory`` and ``engine.pipeline``
  (directories that do not exist) and ``engine.self_aware`` (a module, not a
  package). ``_scan_package`` swallowed the resulting ``ImportError`` /
  returned 0 on the missing ``__path__``, so discovery looked healthy while
  those entries did nothing. Nothing ever failed loudly.
* The root ``alembic.ini`` said ``script_location = alembic``, but no ``alembic/``
  directory exists at the repository root. ``scripts/entrypoint.sh`` runs
  ``alembic upgrade head`` before starting the container, so a clean deploy
  failed while the real migration was unreachable under
  ``quant_nanggroe/database/alembic``.
"""

from __future__ import annotations

import configparser
import importlib
from pathlib import Path

from quant_nanggroe.engine.registry import SCAN_DIRS

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_every_scan_dir_is_an_importable_package():
    for dotted in SCAN_DIRS:
        module = importlib.import_module(dotted)
        assert getattr(module, "__path__", None), f"{dotted} is not a package"


def test_scan_dirs_do_not_name_phantom_directories():
    phantom = {
        "quant_nanggroe.engine.memory",
        "quant_nanggroe.engine.pipeline",
        "quant_nanggroe.engine.self_aware",  # module, not package
    }
    assert phantom.isdisjoint(SCAN_DIRS)


def test_root_alembic_ini_points_at_migrations_that_exist():
    ini = configparser.ConfigParser()
    ini.read(REPO_ROOT / "alembic.ini", encoding="utf-8")
    script_location = ini["alembic"]["script_location"]
    migrations = REPO_ROOT / script_location
    assert migrations.is_dir(), f"alembic script_location {script_location!r} does not exist"
    assert any(migrations.glob("versions/*.py")), "no migration scripts under script_location"
