from pathlib import Path
import json

ROOT = Path(r"C:\qna_main")

def edit(rel, pairs):
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise RuntimeError(f"{rel}: expected one match, got {count}: {old[:90]!r}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8", newline="")

edit("rust/qna-risk-core/src/lib.rs", [
("""/// v2: null handles now fail closed (infinite drawdown, breached=1) instead
/// of reporting a safe-looking zero. The Python bridge never passes null, but
/// the C boundary must not turn an absent monitor into "no drawdown".
pub const QNA_RISK_ABI_VERSION: c_int = 2;""",
"""/// v3: snapshots preserve invalid-equity and invalid-state latches. Null
/// handles continue to fail closed rather than reporting a safe-looking zero.
pub const QNA_RISK_ABI_VERSION: c_int = 3;"""),
("""    pub needs_rebaseline: c_int,
}""",
"""    pub needs_rebaseline: c_int,
    pub invalid_equity: c_int,
    pub invalid_state: c_int,
}"""),
("""    needs_rebaseline: bool,
    invalid_equity: bool,
}""",
"""    needs_rebaseline: bool,
    invalid_equity: bool,
    // A malformed/non-positive peak cannot be reconstructed from a fresh
    // quote. Keep the monitor blocked until an explicit state reset.
    invalid_state: bool,
}"""),
("""        Self {
            // Mirror Python's min(max_drawdown, constitutional_max).
            max_drawdown: if constitutional_max < max_drawdown {
                constitutional_max
            } else {
                max_drawdown
            },
            peak: initial_equity,
            current_equity: initial_equity,
            bars_since_peak: 0,
            max_drawdown_observed: 0.0,
            needs_rebaseline: initial_equity >= REBASELINE_SENTINEL_EQUITY,
            invalid_equity: !initial_equity.is_finite(),
        }""",
"""        let valid_limits = max_drawdown.is_finite()
            && max_drawdown > 0.0
            && constitutional_max.is_finite()
            && constitutional_max > 0.0;
        let effective_limit = if valid_limits {
            max_drawdown.min(constitutional_max)
        } else {
            // Keep the numeric output finite while permanently blocking this
            // monitor. Invalid constructor policy must never become permission.
            0.10
        };
        let invalid_initial_equity = !initial_equity.is_finite() || initial_equity <= 0.0;
        Self {
            max_drawdown: effective_limit,
            peak: initial_equity,
            current_equity: initial_equity,
            bars_since_peak: 0,
            max_drawdown_observed: 0.0,
            needs_rebaseline: initial_equity >= REBASELINE_SENTINEL_EQUITY
                || invalid_initial_equity,
            invalid_equity: invalid_initial_equity,
            invalid_state: !valid_limits,
        }"""),
("""        if self.invalid_equity || !self.current_equity.is_finite() {""",
"""        if self.invalid_state || self.invalid_equity || !self.current_equity.is_finite() {"""),
("""        self.invalid_equity
            || !self.current_equity.is_finite()""",
"""        self.invalid_state
            || self.invalid_equity
            || !self.current_equity.is_finite()"""),
("""        if !equity.is_finite() {""",
"""        if !equity.is_finite() || equity <= 0.0 {"""),
("""            needs_rebaseline: self.needs_rebaseline as c_int,
        }""",
"""            needs_rebaseline: self.needs_rebaseline as c_int,
            invalid_equity: self.invalid_equity as c_int,
            invalid_state: self.invalid_state as c_int,
        }"""),
("""        if !peak.is_finite() || peak <= 0.0 {
            return false;
        }
        self.peak = peak;
        self.current_equity = if snap.current_equity.is_finite() {
            snap.current_equity
        } else {
            peak
        };

        let worst = snap.max_drawdown_observed;
        if worst.is_finite() {
            self.max_drawdown_observed = self
                .max_drawdown_observed
                .max(worst)
                .max(self.current_drawdown());
        }

        self.bars_since_peak = snap.bars_since_peak.max(0);
        self.needs_rebaseline = false;
        true""",
"""        if !peak.is_finite() || peak <= 0.0 {
            // The historical peak is unrecoverable. Do not let a later quote
            // silently establish a new baseline and erase an unknown loss.
            self.invalid_state = true;
            return false;
        }
        self.peak = peak;
        let current_valid = snap.current_equity.is_finite() && snap.current_equity > 0.0;
        self.current_equity = if current_valid { snap.current_equity } else { peak };
        self.invalid_equity = snap.invalid_equity != 0 || !current_valid;
        self.invalid_state = self.invalid_state || snap.invalid_state != 0;

        let worst = snap.max_drawdown_observed;
        if worst.is_finite() {
            self.max_drawdown_observed = self
                .max_drawdown_observed
                .max(worst)
                .max(self.current_drawdown());
        } else {
            self.max_drawdown_observed = self.max_drawdown_observed.max(self.current_drawdown());
        }

        self.bars_since_peak = snap.bars_since_peak.max(0);
        self.needs_rebaseline = false;
        true"""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_free(handle: *mut QnaDrawdown) {""",
"""/// # Safety
/// handle must be null or a live pointer returned by qna_dd_new that has
/// not already been freed. No other thread may access the allocation while it
/// is being freed.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_free(handle: *mut QnaDrawdown) {"""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_update(""",
"""/// # Safety
/// handle must point to a live QnaDrawdown returned by qna_dd_new, and out
/// must point to writable storage for one QnaDrawdownResult. The handle must
/// not be accessed concurrently for mutation.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_update("""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_current_drawdown(handle: *const QnaDrawdown) -> c_double {""",
"""/// # Safety
/// handle must be null or point to a live QnaDrawdown returned by qna_dd_new;
/// it must not be concurrently mutated while read.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_current_drawdown(handle: *const QnaDrawdown) -> c_double {"""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_max_drawdown_observed(handle: *const QnaDrawdown) -> c_double {""",
"""/// # Safety
/// handle must be null or point to a live QnaDrawdown returned by qna_dd_new;
/// it must not be concurrently mutated while read.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_max_drawdown_observed(handle: *const QnaDrawdown) -> c_double {"""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_is_breached(handle: *const QnaDrawdown) -> c_int {""",
"""/// # Safety
/// handle must be null or point to a live QnaDrawdown returned by qna_dd_new;
/// it must not be concurrently mutated while read.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_is_breached(handle: *const QnaDrawdown) -> c_int {"""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_snapshot(""",
"""/// # Safety
/// handle must be null or point to a live QnaDrawdown returned by qna_dd_new,
/// and out must point to writable storage for one snapshot. The handle must
/// not be concurrently mutated while read.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_snapshot("""),
("""#[no_mangle]
pub unsafe extern "C" fn qna_dd_restore(""",
"""/// # Safety
/// handle must be null or point to a live QnaDrawdown returned by qna_dd_new,
/// and snap must point to readable storage for one snapshot. The handle must
/// not be concurrently accessed while being restored.
#[no_mangle]
pub unsafe extern "C" fn qna_dd_restore("""),
("""            assert_eq!(m.is_breached(), true);""",
"""            assert!(m.is_breached());"""),
("""    #[test]
    fn null_handles_fail_closed() {""",
"""    #[test]
    fn invalid_equity_latch_survives_snapshot_restore() {
        let mut source = QnaDrawdown::new(0.10, 1_000.0, 0.10);
        source.update(f64::NAN);
        let snap = source.snapshot();
        assert_eq!(snap.invalid_equity, 1);

        let mut restored = QnaDrawdown::new(0.10, 1_000.0, 0.10);
        assert!(restored.restore(&snap));
        assert!(restored.is_breached());
        assert_eq!(restored.current_drawdown(), 0.10);

        let result = restored.update(1_000.0);
        assert_eq!(result.is_breached, 0);
    }

    #[test]
    fn invalid_peak_restore_latches_until_reconstruction() {
        let mut monitor = QnaDrawdown::new(0.10, 1_000.0, 0.10);
        let malformed = QnaDrawdownSnapshot {
            peak_equity: f64::NAN,
            current_equity: 1_000.0,
            ..Default::default()
        };
        assert!(!monitor.restore(&malformed));
        assert!(monitor.is_breached());
        assert_eq!(monitor.update(1_100.0).is_breached, 1);
    }

    #[test]
    fn zero_or_negative_equity_fails_closed() {
        for initial in [0.0, -1.0] {
            let mut monitor = QnaDrawdown::new(0.10, initial, 0.10);
            assert!(monitor.is_breached());
            assert_eq!(monitor.update(initial).is_breached, 1);
            assert_eq!(monitor.update(1_000.0).is_breached, 0);
        }
    }

    #[test]
    fn invalid_threshold_fails_closed() {
        let mut monitor = QnaDrawdown::new(f64::NAN, 1_000.0, 0.10);
        assert!(monitor.is_breached());
        assert_eq!(monitor.update(1_000.0).is_breached, 1);
    }

    #[test]
    fn null_handles_fail_closed() {""")
])

edit("quant_nanggroe/engine/risk/drawdown.py", [
("""        self._max_dd = min(max_drawdown, MAX_DRAWDOWN)  # Can't exceed constitutional limit""",
"""        if not math.isfinite(max_drawdown) or max_drawdown <= 0:
            raise ValueError("max_drawdown must be finite and greater than zero")
        self._max_dd = min(max_drawdown, MAX_DRAWDOWN)  # Can't exceed constitutional limit"""),
("""        self._needs_rebaseline = initial_equity >= 100_000
        # Non-finite equity means the book cannot be measured.""",
"""        self._needs_rebaseline = (
            initial_equity >= 100_000
            or not math.isfinite(initial_equity)
            or initial_equity <= 0
        )
        self._invalid_state = False
        # Non-finite or non-positive equity means the book cannot be measured."""),
("""        self._invalid_equity = not math.isfinite(initial_equity)""",
"""        self._invalid_equity = not math.isfinite(initial_equity) or initial_equity <= 0"""),
("""        if self._invalid_equity or not math.isfinite(self._current_equity):
            return self._max_dd""",
"""        if self._invalid_state or self._invalid_equity or not math.isfinite(self._current_equity):
            return self._max_dd"""),
("""        if self._invalid_equity or not math.isfinite(self._current_equity):
            return True""",
"""        if self._invalid_state or self._invalid_equity or not math.isfinite(self._current_equity):
            return True"""),
("""            "needs_rebaseline": self._needs_rebaseline,
        }""",
"""            "needs_rebaseline": self._needs_rebaseline,
            "invalid_equity": self._invalid_equity,
            "invalid_state": self._invalid_state,
        }"""),
('''    def restore(self, snap: dict | None) -> bool:
        """Restore a previously captured snapshot.

        Returns True when a snapshot was applied, False when there was
        nothing usable to restore. A missing or malformed snapshot leaves
        the monitor on its existing values rather than guessing: the
        re-baseline path then behaves exactly as it does today.
        """
        if not isinstance(snap, dict):
            return False

        def _num(key: str) -> float | None:
            try:
                v = float(snap[key])
            except (KeyError, TypeError, ValueError):
                return None
            return v if math.isfinite(v) else None

        peak = _num("peak_equity")
        if peak is None or peak <= 0:
            # A non-positive or non-finite peak would make current_drawdown
            # meaningless. Refuse rather than adopt it.
            return False

        self._peak = peak
        current = _num("current_equity")
        self._current_equity = current if current is not None else peak

        worst = _num("max_drawdown_observed")
        if worst is not None:
            # The breach watermark only ever ratchets: a restart must not
            # forget a drawdown that was already observed.
            self._max_dd_observed = max(self._max_dd_observed, worst, self.current_drawdown)

        try:
            self._bars_since_peak = max(0, int(snap.get("bars_since_peak", 0)))
        except (TypeError, ValueError):
            self._bars_since_peak = 0

        # A restored peak is a real measurement, so disable the first-update
        # re-baseline that would otherwise discard it on the next update().
        self._needs_rebaseline = False
        logger.info(
            "DrawdownMonitor restored peak=%.2f equity=%.2f dd=%.2f%%",
            self._peak, self._current_equity, self.current_drawdown * 100,
        )
        return True''',
'''    def restore(self, snap: dict | None) -> bool:
        """Restore a previously captured snapshot without inventing missing risk state.

        A missing snapshot is normal for a new account. A present but malformed
        snapshot latches the monitor blocked because its historical peak cannot
        be reconstructed safely.
        """
        if snap is None:
            return False
        if not isinstance(snap, dict):
            self._invalid_state = True
            return False

        def _num(key: str) -> float | None:
            try:
                v = float(snap[key])
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            return v if math.isfinite(v) else None

        peak = _num("peak_equity")
        if peak is None or peak <= 0:
            self._invalid_state = True
            logger.critical("DrawdownMonitor snapshot has no valid positive peak; risk remains blocked")
            return False

        self._peak = peak
        current = _num("current_equity")
        self._current_equity = current if current is not None and current > 0 else peak
        self._invalid_equity = (
            bool(snap.get("invalid_equity", False))
            or current is None
            or current <= 0
        )
        self._invalid_state = self._invalid_state or bool(snap.get("invalid_state", False))

        worst = _num("max_drawdown_observed")
        self._max_dd_observed = max(
            self._max_dd_observed,
            worst if worst is not None and worst >= 0 else 0.0,
            self.current_drawdown,
        )

        try:
            self._bars_since_peak = max(0, int(snap.get("bars_since_peak", 0)))
        except (TypeError, ValueError, OverflowError):
            self._bars_since_peak = 0

        self._needs_rebaseline = False
        logger.info(
            "DrawdownMonitor restored peak=%.2f equity=%.2f dd=%.2f%% invalid_equity=%s invalid_state=%s",
            self._peak, self._current_equity, self.current_drawdown * 100,
            self._invalid_equity, self._invalid_state,
        )
        return True'''),
("""        if not math.isfinite(equity):""",
"""        if not math.isfinite(equity) or equity <= 0:"""),
("""            "drawdown_breached": self.is_breached,
            "bars_since_peak": self._bars_since_peak,
            "recovery_factor": f"{self._current_equity / self._peak:.4f}" if self._peak > 0 else "0.0000",
""",
"""            "drawdown_breached": self.is_breached,
            "bars_since_peak": self._bars_since_peak,
            "recovery_factor": (
                f"{self._current_equity / self._peak:.4f}"
                if self._peak > 0 and not (self._invalid_state or self._invalid_equity)
                else "0.0000"
            ),
""")
])

edit("quant_nanggroe/engine/risk/rust_drawdown.py", [
("""REQUIRED_ABI_VERSION = 2""", """REQUIRED_ABI_VERSION = 3"""),
("""        ("needs_rebaseline", ctypes.c_int),
    ]""",
"""        ("needs_rebaseline", ctypes.c_int),
        ("invalid_equity", ctypes.c_int),
        ("invalid_state", ctypes.c_int),
    ]"""),
("""        self._lib = load_library()
        self._max_dd = min(max_drawdown, MAX_DRAWDOWN)""",
"""        if not math.isfinite(max_drawdown) or max_drawdown <= 0:
            raise ValueError("max_drawdown must be finite and greater than zero")
        self._lib = load_library()
        self._max_dd = min(max_drawdown, MAX_DRAWDOWN)"""),
("""            "needs_rebaseline": bool(out.needs_rebaseline),
        }""",
"""            "needs_rebaseline": bool(out.needs_rebaseline),
            "invalid_equity": bool(out.invalid_equity),
            "invalid_state": bool(out.invalid_state),
        }"""),
("""    def restore(self, snap: dict | None) -> bool:
        if not isinstance(snap, dict):
            return False

        peak = _finite_or(snap.get("peak_equity"), None)
        if math.isnan(peak):
            return False
        current = _finite_or(snap.get("current_equity"), peak)
        worst = _finite_or(snap.get("max_drawdown_observed"), None)
        try:
            bars = max(0, int(snap.get("bars_since_peak", 0)))
        except (TypeError, ValueError, OverflowError):
            bars = 0

        out = _DrawdownSnapshot(
            peak_equity=peak,
            current_equity=current,
            max_drawdown_observed=worst,
            bars_since_peak=bars,
            needs_rebaseline=1 if snap.get("needs_rebaseline") else 0,
        )
        return bool(self._lib.qna_dd_restore(self._require_handle(), ctypes.byref(out)))""",
"""    def restore(self, snap: dict | None) -> bool:
        if snap is None:
            return False
        if not isinstance(snap, dict):
            snap = {}

        peak = _finite_or(snap.get("peak_equity"), None)
        current = _finite_or(snap.get("current_equity"), None)
        worst = _finite_or(snap.get("max_drawdown_observed"), 0.0)
        try:
            bars = max(0, int(snap.get("bars_since_peak", 0)))
        except (TypeError, ValueError, OverflowError):
            bars = 0

        out = _DrawdownSnapshot(
            peak_equity=peak,
            current_equity=current,
            max_drawdown_observed=worst,
            bars_since_peak=bars,
            needs_rebaseline=1 if snap.get("needs_rebaseline") else 0,
            invalid_equity=1 if (
                snap.get("invalid_equity")
                or math.isnan(current)
                or current <= 0
            ) else 0,
            invalid_state=1 if snap.get("invalid_state") else 0,
        )
        return bool(self._lib.qna_dd_restore(self._require_handle(), ctypes.byref(out)))"""),
("""            "recovery_factor": f"{current / peak:.4f}" if peak > 0 else "0.0000",
""",
"""            "recovery_factor": (
                f"{current / peak:.4f}"
                if peak > 0 and not (snap["invalid_equity"] or snap["invalid_state"])
                else "0.0000"
            ),
""")
])

test_path = ROOT / "tests/test_drawdown_rust_parity.py"
test_text = test_path.read_text(encoding="utf-8")
test_pairs = [
("""        snap["needs_rebaseline"],
    )""",
"""        snap["needs_rebaseline"],
        snap["invalid_equity"],
        snap["invalid_state"],
    )"""),
("""        assert monitor.restore(snap) is False
        assert monitor.snapshot() == pytest.approx(before, rel=0, abs=1e-15)""",
"""        assert monitor.restore(snap) is False
        assert monitor.is_breached is True
        assert monitor.snapshot()["invalid_state"] is True"""),
("""                "needs_rebaseline": False,
            },""",
"""                "needs_rebaseline": False,
                "invalid_equity": True,
                "invalid_state": False,
            },"""),
("""def test_zero_peak_never_divides_by_zero():
    for monitor in (DrawdownMonitor(initial_equity=0.0), RustDrawdownMonitor(initial_equity=0.0)):
        info = monitor.update(0.0)
        assert info.current_drawdown == 0.0
        assert info.recovery_factor == 0.0
        assert monitor.get_status()["recovery_factor"] == "0.0000"
""",
"""def test_zero_or_negative_equity_fails_closed_until_valid_rebaseline():
    for initial in (0.0, -1.0):
        for monitor in (DrawdownMonitor(initial_equity=initial), RustDrawdownMonitor(initial_equity=initial)):
            assert monitor.is_breached is True
            info = monitor.update(initial)
            assert info.is_breached is True
            recovered = monitor.update(1_000.0)
            assert recovered.is_breached is False
            assert recovered.current_drawdown == 0.0
            assert monitor.get_status()["recovery_factor"] == "1.0000"
"""),
("""def test_non_finite_initial_equity_is_a_breach_in_both_backends():""",
"""def test_invalid_equity_latch_survives_snapshot_restore_in_both_backends():
    for backend in (DrawdownMonitor, RustDrawdownMonitor):
        source = backend(initial_equity=1_000.0)
        source.update(math.nan)
        snap = source.snapshot()
        assert snap["invalid_equity"] is True

        restored = backend(initial_equity=1_000.0)
        assert restored.restore(snap) is True
        assert restored.is_breached is True
        assert restored.current_drawdown == pytest.approx(0.10)
        assert restored.update(1_000.0).is_breached is False


def test_invalid_peak_restore_latches_until_explicit_reconstruction():
    for monitor in (DrawdownMonitor(), RustDrawdownMonitor()):
        assert monitor.restore({"peak_equity": math.nan, "current_equity": 1_000.0}) is False
        assert monitor.is_breached is True
        assert monitor.update(1_100.0).is_breached is True


def test_non_finite_initial_equity_is_a_breach_in_both_backends():""")
]
for old, new in test_pairs:
    count = test_text.count(old)
    if count != 1:
        raise RuntimeError(f"test parity: expected one match, got {count}: {old[:90]!r}")
    test_text = test_text.replace(old, new, 1)
test_path.write_text(test_text, encoding="utf-8", newline="")

fixture_path = ROOT / "plan/reports/r0_baseline.json"
fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
dd = fixture["engine_risk"]["drawdown"]
for case in dd["cases"].values():
    case["final_snapshot"].setdefault("invalid_equity", False)
    case["final_snapshot"].setdefault("invalid_state", False)
dd["restore"]["snapshot"].setdefault("invalid_equity", False)
dd["restore"]["snapshot"].setdefault("invalid_state", False)
fixture_path.write_text(json.dumps(fixture, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="")

print("PATCH_OK: Rust ABI v3, Python/Rust snapshot latches, fail-closed malformed restore, constructor/equity validation, Clippy safety docs, parity tests and fixture updated.")
