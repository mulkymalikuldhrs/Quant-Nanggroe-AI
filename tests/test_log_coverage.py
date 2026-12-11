from pathlib import Path

from scripts.log_coverage import main, scan_file

FIXTURES = Path(__file__).parent / "fixtures"


def test_complete_fixture_passes() -> None:
    assert scan_file(FIXTURES / "log_coverage_complete.py") == []


def test_missing_ok_fails() -> None:
    problems = scan_file(FIXTURES / "log_coverage_missing_ok.py")
    assert any("no ok()" in problem for problem in problems)


def test_gate_exit_code_reflects_violation() -> None:
    assert main([str(FIXTURES / "log_coverage_complete.py")]) == 0
    assert main([str(FIXTURES / "log_coverage_missing_ok.py")]) == 1
