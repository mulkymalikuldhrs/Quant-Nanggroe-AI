from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]

def append_once(rel, marker, addition):
    p=ROOT/rel
    s=p.read_text(encoding="utf-8")
    if marker in s:
        return False
    p.write_text(s.rstrip()+"\n\n"+addition.strip()+"\n",encoding="utf-8",newline="")
    return True

def replace_once(rel, old, new):
    p=ROOT/rel
    s=p.read_text(encoding="utf-8")
    if s.count(old)!=1:
        raise RuntimeError(f"{rel}: expected one match for {old!r}, got {s.count(old)}")
    p.write_text(s.replace(old,new,1),encoding="utf-8",newline="")

replace_once("rust/qna-quick-veto/src/port.rs",
"""                Some("Infinity") => Ok(f64::INFINITY),
                Some("-Infinity") => Ok(f64::NEG_INFINITY),""",
"""                // recorded-literal: JSON sentinel for Python positive infinity, not a policy value.
                Some("Infinity") => Ok(f64::INFINITY),
                // recorded-literal: JSON sentinel for Python negative infinity, not a policy value.
                Some("-Infinity") => Ok(f64::NEG_INFINITY),""")

replace_once("rust/qna-trading-profile/src/port.rs",
"""    } else if value == f64::INFINITY {
        json!({"$num": "Infinity"})
    } else if value == f64::NEG_INFINITY {
        json!({"$num": "-Infinity"})""",
"""    } else if value == f64::INFINITY {
        // recorded-literal: JSON sentinel for Python positive infinity, not a profile parameter.
        json!({"$num": "Infinity"})
    } else if value == f64::NEG_INFINITY {
        // recorded-literal: JSON sentinel for Python negative infinity, not a profile parameter.
        json!({"$num": "-Infinity"})""")

append_once("rust/qna-quick-veto/src/port.rs","fn daily_loss_limit_is_inclusive()",r'''
#[cfg(test)]
mod tests {
    use super::*;

    fn unpack(value: Value) -> (bool, String) {
        let values = value["$tuple"].as_array().expect("tuple result");
        (
            values[0].as_bool().expect("veto flag"),
            values[1].as_str().expect("reason").to_string(),
        )
    }

    fn baseline() -> (String, String, f64, f64, f64, f64, f64, f64, i64, i64) {
        (
            "EURUSD".to_string(),
            "buy".to_string(),
            1.0,
            100.0,
            100_000.0,
            0.0,
            0.0,
            0.0,
            0,
            5,
        )
    }

    #[test]
    fn daily_loss_limit_is_inclusive() {
        let mut args = baseline();
        args.5 = -0.02;
        let (blocked, reason) = unpack(quick_veto(
            args.0, args.1, args.2, args.3, args.4, args.5, args.6, args.7, args.8, args.9
        ).unwrap());
        assert!(blocked);
        assert!(reason.starts_with("Daily loss limit hit:"));
    }

    #[test]
    fn weekly_loss_limit_is_inclusive() {
        let mut args = baseline();
        args.6 = -0.03;
        let (blocked, reason) = unpack(quick_veto(
            args.0, args.1, args.2, args.3, args.4, args.5, args.6, args.7, args.8, args.9
        ).unwrap());
        assert!(blocked);
        assert!(reason.starts_with("Weekly loss limit hit:"));
    }

    #[test]
    fn drawdown_and_position_limits_are_inclusive() {
        let mut args = baseline();
        args.7 = 0.10;
        assert!(unpack(quick_veto(
            args.0.clone(), args.1.clone(), args.2, args.3, args.4, args.5, args.6, args.7, args.8, args.9
        ).unwrap()).0);

        args = baseline();
        args.8 = 5;
        assert!(unpack(quick_veto(
            args.0, args.1, args.2, args.3, args.4, args.5, args.6, args.7, args.8, args.9
        ).unwrap()).0);
    }

    #[test]
    fn risk_per_trade_threshold_is_strictly_greater_than() {
        let mut args = baseline();
        args.4 = 200.0; // 1% of notional 100 / equity 200 = exactly 0.5%.
        assert!(!unpack(quick_veto(
            args.0.clone(), args.1.clone(), args.2, args.3, args.4, args.5, args.6, args.7, args.8, args.9
        ).unwrap()).0);
        args.4 = 199.0;
        let (blocked, reason) = unpack(quick_veto(
            args.0, args.1, args.2, args.3, args.4, args.5, args.6, args.7, args.8, args.9
        ).unwrap());
        assert!(blocked);
        assert!(reason.starts_with("Risk per trade exceeded:"));
    }

    #[test]
    fn dict_adapter_rejects_non_object() {
        assert!(quick_veto_dict(json!("not an object")).is_err());
    }
}
''')

append_once("rust/qna-trading-profile/src/port.rs","fn timeframe_profiles_and_hold_budgets()",r'''
#[cfg(test)]
mod tests {
    use super::*;

    fn profile_name(value: Value) -> String {
        value["attrs"]["name"].as_str().expect("profile name").to_string()
    }

    #[test]
    fn timeframe_profiles_and_hold_budgets() {
        assert_eq!(profile_name(detect_profile(Some("M15".into())).unwrap()), "scalp");
        assert_eq!(profile_name(detect_profile(Some("15m".into())).unwrap()), "scalp");
        assert_eq!(profile_name(detect_profile(Some("H1".into())).unwrap()), "day");
        assert_eq!(profile_name(detect_profile(Some("H5".into())).unwrap()), "swing");
        assert_eq!(profile_name(detect_profile(Some("D1".into())).unwrap()), "swing");
        assert_eq!(profile_name(detect_profile(Some("unknown".into())).unwrap()), "day");
        assert_eq!(max_hold_hours_for(Some("M15".into())).unwrap(), 4.0);
        assert_eq!(max_hold_hours_for(Some("H1".into())).unwrap(), 24.0);
        assert_eq!(max_hold_hours_for(Some("D1".into())).unwrap(), 120.0);
    }

    #[test]
    fn buy_and_sell_sl_tp_follow_profile_contract() {
        let buy = compute_sl_tp("buy".into(), 100.0, 2.0, Some("H1".into()), None).unwrap();
        assert_eq!(buy["profile"], "day");
        assert_eq!(buy["sl"].as_f64(), Some(96.0));
        assert_eq!(buy["tp"].as_f64(), Some(110.0));
        let sell = compute_sl_tp("sell".into(), 100.0, 2.0, Some("H1".into()), None).unwrap();
        assert_eq!(sell["sl"].as_f64(), Some(104.0));
        assert_eq!(sell["tp"].as_f64(), Some(90.0));
    }

    #[test]
    fn fallback_and_override_are_deterministic() {
        let fallback = compute_sl_tp("buy".into(), 100.0, 0.0, Some("H1".into()), Some(3.0)).unwrap();
        assert_eq!(fallback["sl"].as_f64(), Some(99.5));
        assert_eq!(fallback["tp"].as_f64(), Some(101.5));
        assert_eq!(symbol_hint(20_000.0).unwrap(), "BTC-like");
        assert_eq!(symbol_hint(2_000.0).unwrap(), "gold/ETH-like");
        assert_eq!(symbol_hint(1.0).unwrap(), "forex-like");
        assert_eq!(symbol_hint(20.0).unwrap(), "mid-price");
    }

    #[test]
    fn missing_timeframe_matches_python_attribute_error() {
        assert!(detect_profile(None).unwrap_err().contains("AttributeError"));
        assert!(compute_sl_tp("buy".into(), 100.0, 1.0, None, None)
            .unwrap_err()
            .contains("AttributeError"));
    }
}
''')

append_once("rust/qna-vix-gate/src/port.rs","fn regime_boundaries_match_vix_contract()",r'''
#[cfg(test)]
mod tests {
    use super::*;

    fn unpack(value: Value) -> (Value, String) {
        let values = value["$tuple"].as_array().expect("tuple result");
        (
            values[0].clone(),
            values[1].as_str().expect("reason").to_string(),
        )
    }

    #[test]
    fn regime_boundaries_match_vix_contract() {
        assert_eq!(get_vix_regime(40.0).unwrap(), "panic");
        assert_eq!(get_vix_regime(30.0).unwrap(), "fear");
        assert_eq!(get_vix_regime(20.0).unwrap(), "normal");
        assert_eq!(get_vix_regime(12.0).unwrap(), "complacent");
        assert_eq!(get_vix_regime(11.99).unwrap(), "extreme_complacency");
    }

    #[test]
    fn vix_sizes_and_blocking_match_each_regime() {
        assert_eq!(unpack(vix_gate(Some(json!(40.0)), "buy".into(), json!(2.0)).unwrap()).0, json!(0.0));
        assert_eq!(unpack(vix_gate(Some(json!(35.0)), "buy".into(), json!(2.0)).unwrap()).0, json!(1.0));
        assert_eq!(unpack(vix_gate(Some(json!(25.0)), "buy".into(), json!(2.0)).unwrap()).0, json!(2.0));
        assert_eq!(unpack(vix_gate(Some(json!(15.0)), "buy".into(), json!(2.0)).unwrap()).0, json!(1.5));
        assert_eq!(unpack(vix_gate(Some(json!(10.0)), "buy".into(), json!(2.0)).unwrap()).0, json!(1.0));
    }

    #[test]
    fn unavailable_vix_preserves_volume_and_provider_is_explicitly_stubbed() {
        let (volume, reason) = unpack(vix_gate(None, "sell".into(), json!(3.0)).unwrap());
        assert_eq!(volume, json!(3.0));
        assert_eq!(reason, "VIX unavailable — no adjustment");
        assert_eq!(fetch_vix_from_provider().unwrap(), None);
    }

    #[test]
    fn dict_adapter_rejects_non_object() {
        assert!(vix_gate_dict(json!("not an object")).is_err());
    }
}
''')

print("RUST_PORT_TESTS_ADDED")
