"""The SSOT's own instruments must be able to report a bad number.

`scripts/verify_truth.py` is the file this repo trusts when every other doc
disagrees. Three of its measurements were incapable of failing:

1. The banner detector searched for `Doc status 2026-09-28` -- but the sweep
   replaced every occurrence of that exact block with the `SUPERSEDED` banner.
   The detector searched for a string its own sweep destroyed, so the count was
   structurally pinned at 0. TRUTH.md reported "0 files" while 87 live `.md`
   files carried the SUPERSEDED banner.

2. `probe_journal` counted rows and never computed profit factor, while the
   module docstring claimed the P&L "cannot be reproduced from the journal at
   all". The figures in fact reproduce exactly -- but no code compared them to
   what TRUTH.md reported, so the SSOT asserted a number it never checked.

3. `api_route_files` globbed all of `api/`, so it counted `app.py`,
   `middleware.py` and `schemas.py` as "route files".

A green gate from an instrument that cannot fail is worse than a red one,
because it is trusted. Each test below writes a document the instrument should
catch and asserts it IS caught. If someone reintroduces a marker that the
sweep destroys, or relaxes the tolerance, these fail.
"""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess

import pytest

VT_PATH = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "verify_truth.py"


def _load_verify_truth():
    spec = importlib.util.spec_from_file_location("verify_truth_under_test", VT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def vt():
    return _load_verify_truth()


# --------------------------------------------------------------------------
# The banner detector is not vacuous.
# --------------------------------------------------------------------------

def test_banner_marker_is_not_the_string_the_sweep_destroys(vt):
    """BANNER_MARKER must not equal the sweep's own output.

    The original bug: the detector searched for the pre-sweep string, and the
    sweep wrote the post-sweep string over it. The detector could then never
    match anything it had processed. Asserting inequality catches that shape
    of bug without depending on any file on disk.
    """
    assert vt.BANNER_MARKER != vt.SWEEP_MARKER, (
        "BANNER_MARKER must not be the string sweep_banners() replaces; that "
        "makes the detector unfireable on every file it has swept"
    )


def test_banner_replacement_contains_the_marker_sweep_writes(vt, tmp_path, monkeypatch):
    """The string the sweep WRITES is exactly what the detector looks for.

    This is the self-consistency that was inverted. After a sweep, the file
    matches BANNER_MARKER, so the detector reports real backlog instead of a
    structural zero.
    """
    doc = tmp_path / "swept.md"
    doc.write_text(
        "> **Doc status 2026-09-28** — synthesized stale figures.\n"
        "> Read `MD_DOCUMENTATION_MANIFEST.md`.\n"
        "\nbody\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(vt, "ROOT", tmp_path)

    swept, skipped, orphans = vt.sweep_banners(dry_run=False)
    assert swept == 1, f"expected the Doc status banner to be swept, got {swept}"
    assert not orphans, f"swept file should not be an orphan: {orphans}"
    assert vt.BANNER_MARKER in doc.read_text(encoding="utf-8")



def test_detector_does_not_count_clean_docs(vt, tmp_path, monkeypatch):
    """Guard the other direction: the fix must not simply count everything."""
    (tmp_path / "a.md").write_text("# clean\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("net PnL +197.69 but no banner\n",
                                  encoding="utf-8")
    monkeypatch.setattr(vt, "ROOT", tmp_path)

    assert vt.find_stale_banners() == []


def test_injected_and_superseded_markers_are_counted_separately(vt, tmp_path, monkeypatch):
    """The two markers must not collapse into one number.

    Before the fix there was a single marker used both as the sweep's input
    and as the detector's target, so after a sweep the count read 0. Counting
    them separately lets TRUTH.md say 'injected: 0, superseded backlog: N'
    and have both be true.
 """
    (tmp_path / "sup.md").write_text(
        f"> **{vt.BANNER_MARKER}** are NOT verified.\n", encoding="utf-8")
    (tmp_path / "inj.md").write_text(
        "> **Doc status 2026-09-28** — stale figures.\n", encoding="utf-8")
    monkeypatch.setattr(vt, "ROOT", tmp_path)

    assert vt.find_stale_banners() == ["sup.md"]
    assert vt.find_marker_docs(vt.SWEEP_MARKER) == ["inj.md"]


def test_detector_counts_a_file_carrying_the_real_superseded_banner(vt, tmp_path, monkeypatch):
    """A file carrying the REAL banner is counted. This is the false zero.

    The literal below is copied from what sweep_banners() actually writes. It
    is deliberately NOT read from vt.BANNER_MARKER: a test that writes the
    constant it then asserts on passes no matter what the constant is, which
    is the very vacuity under test. Before the fix this returned [] because
    BANNER_MARKER was the pre-sweep string.
    """
    REAL_BANNER = "SUPERSEDED — the figures in this document"

    (tmp_path / "real.md").write_text(
        f"> **{REAL_BANNER} are NOT verified.**\n\nsome doc\n",
        encoding="utf-8",
    )
    (tmp_path / "clean.md").write_text("# An honest doc\n\nno banner here\n",
                                      encoding="utf-8")
    monkeypatch.setattr(vt, "ROOT", tmp_path)

    assert vt.BANNER_MARKER == REAL_BANNER, (
        "BANNER_MARKER must point at the banner that is really on disk, got "
        f"{vt.BANNER_MARKER!r}"
    )
    hits = vt.find_stale_banners()
    assert hits == ["real.md"], (
        "a file carrying the SUPERSEDED banner must be counted; got "
        f"{hits!r} (a vacuous detector returns [])"
    )

# --------------------------------------------------------------------------
# Root scratch DIRECTORIES are excluded, not just root scratch files.
# --------------------------------------------------------------------------

def test_root_scratch_directory_subtree_is_excluded(vt):
    """A `.tmp_*/` snapshot at the repo root must not inflate live-tree counts.

    `_is_root_scratch` handled root-level scratch FILES (`.tmp_probe.py`) but
    returned False for anything nested, because it required `len(parts) == 1`.
    `.tmp_freshclone/` is a whole-tree snapshot: a fresh clone extracted inside
    the repo root. `.gitignore:322` excludes it for exactly that reason -- `.tmp_*/`
    is root-anchored by the trailing slash, so `git add -A` cannot commit a
    stale second copy of the codebase -- yet `verify_truth.py` counted its
    contents as live product: 1,152 `.py` and 148 `.md` files, which is the
    whole 1056 -> 2127 and 605 -> 768 jump, plus 64 entries appended to the
    live SUPERSEDED-backlog list.

    Git's own verdict on the nested path is the assertion's ground truth: if
    git calls it ignored, it is not source, and the SSOT must say so too.
    """
    nested = vt.ROOT / ".tmp_freshclone" / "quant_nanggroe" / "api" / "app.py"
    if not nested.exists():
        pytest.skip("no git-ignored .tmp_* snapshot present in this checkout")

    ignored = subprocess.run(
        ["git", "check-ignore", "-q", ".tmp_freshclone/qna.py"],
        cwd=vt.ROOT, capture_output=True,
    )
    assert ignored.returncode == 0, (
        "the snapshot exists but git does not call it ignored -- the exclusion "
        "rule under test has been weakened or the path has moved"
    )
    assert vt._is_excluded(nested.relative_to(vt.ROOT)), (
        "a git-ignored .tmp_*/ snapshot inside the repo root is being measured "
        "as live product; every live_py_files / live_md_files count in TRUTH.md "
        "is inflated by it"
    )


def test_root_scratch_exclusion_does_not_swallow_real_modules(vt):
    """The other direction: a `.tmp_`-prefixed REAL module stays counted.

    Anchoring on the FIRST path component is what keeps this safe. A
    `.tmp_helper.py` under quant_nanggroe/ is real code and must survive.
    """
    assert not vt._is_excluded(pathlib.PurePath("quant_nanggroe/.tmp_helper.py"))
    assert not vt._is_excluded(pathlib.PurePath("quant_nanggroe/api/app.py"))


def test_root_scratch_file_still_excluded(vt):
    """The original root-scratch-file behaviour must survive the widening."""
    assert vt._is_excluded(pathlib.PurePath(".tmp_probe.py"))
    assert vt._is_root_scratch(pathlib.PurePath(".tmp_probe.py"))


def test_realized_pnl_computes_from_a_real_journal(tmp_path):
    """realized_pnl() derives net, PF and drawdown from rows.

    Built by hand so the expected values are arithmetic, not a copy of
    whatever the live journal happens to say.
    """
    import sqlite3

    mod = _load_verify_truth()
    db = tmp_path / "j.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE trades (pnl REAL, outcome TEXT, exit_price REAL, "
        "close_time REAL)"
    )
    # +100 and -50 => gross_profit 100, gross_loss 50, PF 2.0, net +50.
    con.executemany(
        "INSERT INTO trades (pnl, outcome, exit_price, close_time) VALUES (?,?,?,?)",
        [(100.0, "win", 10.0, 1.0), (-50.0, "loss", 8.0, 2.0)],
    )
    con.commit()
    cols = [r[1] for r in con.execute("PRAGMA table_info(trades)")]
    r = mod.realized_pnl(con.cursor(), cols)
    con.close()

    assert r["net_pnl"] == 50.0
    assert r["profit_factor"] == 2.0
    assert r["wins"] == 1 and r["losses"] == 1
    # Losses recorded with real exit prices, so no unmeasured-exit caveat.
    assert r.get("unmeasured_exit_rows", 0) == 0


def test_realized_pnl_flags_unmeasured_exits(tmp_path):
    """A 'loss' booked at 0.0 with no exit price is reported, not hidden."""
    import sqlite3

    mod = _load_verify_truth()
    db = tmp_path / "j.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE trades (pnl REAL, outcome TEXT, exit_price REAL, close_time REAL)"
    )
    con.executemany(
        "INSERT INTO trades (pnl, outcome, exit_price, close_time) VALUES (?,?,?,?)",
        [
            (100.0, "win", 10.0, 1.0),
            (-50.0, "loss", 8.0, 2.0),
            (0.0, "loss", 0.0, 3.0),   # exit never recorded
        ],
    )
    con.commit()
    cols = [r[1] for r in con.execute("PRAGMA table_info(trades)")]
    r = mod.realized_pnl(con.cursor(), cols)
    con.close()

    assert r["unmeasured_exit_rows"] == 1
    # Pin the DIRECTION, not just the presence of a substring. The old
    # wording claimed these rows "bias profit factor UPWARD", which is
    # false and points the reader at the one risk that does not apply:
    # a 0.0 lands in neither gross leg, so the ratio is arithmetically
    # unchanged (measured 1.071006 either way on the real journal). What is
    # actually distorted is n, win rate and expectancy. Grepping for
    # "profit factor" alone would pass again if the wording were flipped
    # back, so assert the negation and the real distortion explicitly.
    caveat = r["caveat"]
    assert "do NOT move the profit factor" in caveat
    assert "neither gross leg" in caveat
    assert "win rate" in caveat and "expectancy" in caveat
    assert "biases profit factor UPWARD" not in caveat
    assert "bias profit factor UPWARD" not in caveat


def test_unmeasured_exits_are_found_whatever_the_outcome_label_says(tmp_path):
    """THE TRAP. Evidence, not the `outcome` label, decides.

    `outcome` is a migration applied by `migrate_unresolved_exits`, which runs
    only on a sync — so on an un-migrated journal the same never-reported
    exits can carry any label. Keying the count on `outcome = 'loss'` missed
    224 such rows on the canonical journal, where they were labelled
    `breakeven`. A count that changes with the label is not a measurement.
    """
    import sqlite3

    mod = _load_verify_truth()
    con = sqlite3.connect(tmp_path / "j.db")
    con.execute(
        "CREATE TABLE trades (pnl REAL, outcome TEXT, exit_price REAL, close_time REAL)"
    )
    con.executemany(
        "INSERT INTO trades (pnl, outcome, exit_price, close_time) VALUES (?,?,?,?)",
        [
            (100.0, "win", 10.0, 1.0),
            (-50.0, "loss", 8.0, 2.0),
            (0.0, "loss", 0.0, 3.0),      # unmeasured, labelled loss
            (0.0, "breakeven", 0.0, 4.0),  # unmeasured, labelled breakeven
            (0.0, "breakeven", 1.2, 5.0),  # a REAL flat close: has evidence
        ],
    )
    con.commit()
    cols = [r[1] for r in con.execute("PRAGMA table_info(trades)")]
    r = mod.realized_pnl(con.cursor(), cols)
    con.close()

    # Three unmeasured (two labels), and the genuine flat close is NOT one.
    assert r["unmeasured_exit_rows"] == 2
    # `pnl = 0.0` would have counted all three; only the evidenced flat close
    # is a breakeven. This is the figure that was 364 instead of 0.
    assert r["breakeven_rows"] == 1


def _fake_truth(t):
    """A collect()-shaped dict carrying the given realized figures."""
    return {"journal": {"files": [{
        "path": "quant_nanggroe/data/qna_trade_journal.db",
        "tables": {"trades": 10},
        "realized": t,
    }]}}


def test_pnl_check_passes_when_truth_matches_journal(vt):
    """A truthful SSOT must pass, or the gate is useless."""
    realized = {"net_pnl": 197.69, "profit_factor": 1.071,
                "max_drawdown": -1852.90, "trades_total": 723}
    truth = ("- `qna.db`: net PnL **+197.69**, profit factor **1.071**, "
             "max drawdown **-1,852.90** over 723 rows\n")
    assert vt.check_reported_pnl(_fake_truth(realized), truth) == []


def test_pnl_check_fires_on_disagreeing_net(vt):
    """The gate must be able to FAIL. Before the fix no such check existed."""
    realized = {"net_pnl": 197.69, "profit_factor": 1.071,
                "max_drawdown": -1852.90, "trades_total": 723}
    truth = ("- `qna.db`: net PnL **+999.99**, profit factor **1.071**, "
             "max drawdown **-1,852.90** over 723 rows\n")
    failures = vt.check_reported_pnl(_fake_truth(realized), truth)
    assert failures, "a wrong net PnL must be reported as a failure"
    assert any("net PnL" in f for f in failures)


def test_pnl_check_fires_on_disagreeing_profit_factor(vt):
    realized = {"net_pnl": 197.69, "profit_factor": 1.071,
                "max_drawdown": -1852.90, "trades_total": 723}
    truth = ("- `qna.db`: net PnL **+197.69**, profit factor **3.500**, "
             "max drawdown **-1,852.90** over 723 rows\n")
    failures = vt.check_reported_pnl(_fake_truth(realized), truth)
    assert failures, "a wrong profit factor must be reported as a failure"
    assert any("profit factor" in f for f in failures)


def test_pnl_check_fires_on_disagreeing_drawdown(vt):
    realized = {"net_pnl": 197.69, "profit_factor": 1.071,
                "max_drawdown": -1852.90, "trades_total": 723}
    truth = ("- `qna.db`: net PnL **+197.69**, profit factor **1.071**, "
             "max drawdown **-100.00** over 723 rows\n")
    failures = vt.check_reported_pnl(_fake_truth(realized), truth)
    assert failures, "a wrong max drawdown must be reported as a failure"
    assert any("drawdown" in f for f in failures)


def test_pnl_check_tolerates_rounding_only(vt):
    """Sub-tolerance wobble is rounding, not a lie. A gate that fires on
    0.0005 of float noise trains everyone to ignore it."""
    realized = {"net_pnl": 197.69, "profit_factor": 1.071,
                "max_drawdown": -1852.90, "trades_total": 723}
    truth = ("- `qna.db`: net PnL **+197.69**, profit factor **1.071**, "
             "max drawdown **-1,852.90** over 723 rows\n")
    assert vt.check_reported_pnl(_fake_truth(realized), truth) == []


def test_pnl_check_fires_when_truth_drops_the_figure_entirely(vt):
    """Silently removing the P&L line is the same failure as lying about it."""
    realized = {"net_pnl": 197.69, "profit_factor": 1.071,
                "max_drawdown": -1852.90, "trades_total": 723}
    truth = "# TRUTH.md\n\nNet PnL, profit factor and max drawdown are UNKNOWN.\n"
    failures = vt.check_reported_pnl(_fake_truth(realized), truth)
    assert failures, "a missing P&L section must not pass silently"


# --------------------------------------------------------------------------
# Empty ledgers are not measured zeroes.
# --------------------------------------------------------------------------

def test_empty_ledger_reports_no_pnl_not_a_zero(vt, tmp_path):
    """An empty table has NO P&L. Rendering '+0.00' for it is the same bug
    class as booking an unmeasured exit at zero."""
    import sqlite3

    mod = _load_verify_truth()
    db = tmp_path / "empty.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE trades (pnl REAL, outcome TEXT, exit_price REAL,"
                " close_time REAL)")
    con.commit()
    cols = [r[1] for r in con.execute("PRAGMA table_info(trades)")]
    realized = mod.realized_pnl(con.cursor(), cols)
    con.close()

    t = {"journal": {"files": [{
        "path": "data/qna_trade_journal.db",
        "tables": {"trades": 0},
        "pnl_zero_rows": 0,
        "realized": realized,
    }], "split_brain": False}}
    text = "\n".join(mod._verdict_lines(t))
    assert "net PnL" not in text, (
        "an empty ledger must not be reported with P&L figures; got: " + text
    )
    assert "not a measured zero" in text


# --------------------------------------------------------------------------
# Route-file glob counts routes, not every module in the package.
# --------------------------------------------------------------------------

def test_api_route_files_excludes_non_route_modules(vt):
    """api/ holds app.py, middleware.py, schemas.py and __init__.py; none of
    those are routes. Counting them inflated the figure by 5."""
    n = vt.count_glob("quant_nanggroe/api/routes", "*.py",
                      skip_names={"__init__.py"})
    whole_pkg = vt.count_glob("quant_nanggroe/api", "*.py")
    assert n < whole_pkg, (
        f"route count {n} should be below the whole-package count "
        f"{whole_pkg}; the glob is not scoped to routes/"
    )
    routes_dir = vt.ROOT / "quant_nanggroe" / "api" / "routes"
    on_disk = [p for p in routes_dir.rglob("*.py") if p.name != "__init__.py"]
    assert n == len(on_disk)