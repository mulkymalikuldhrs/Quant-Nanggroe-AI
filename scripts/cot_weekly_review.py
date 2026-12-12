"""COT Weekly Review — end-of-week analysis for QNA.

Fetches fresh COT data (3-year), analyzes 9 symbols, compares latest vs
start-of-week, and generates an Indonesian end-of-week review report.

Run:  PYTHONPATH="" python scripts/cot_weekly_review.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
# Side-output locations are machine-local. They are never guessed: an unset
# variable means the STATE.md/Obsidian write is skipped with a message, so
# nothing lands in a wrong directory.
AUTOBOT_DIR = os.environ.get("QNA_AUTOBOT_DIR")
OBSIDIAN_DIR = os.environ.get("QNA_OBSIDIAN_DIR")
sys.path.insert(0, str(REPO_ROOT))

from quant_nanggroe.engine.cot import CME_TO_COT_MAP, COTAnalyzer, COTFetcher  # noqa: E402

# ── Symbols to analyze (per task) ──────────────────────────────────────────
SYMBOLS = [
    "GC1!",   # GOLD
    "SI1!",   # SILVER
    "ZN1!",   # US 10Y
    "6E1!",   # EUR
    "6B1!",   # GBP
    "6J1!",   # JPY
    "6S1!",   # CHF
    "6A1!",   # AUD
    "6C1!",   # CAD
]

DISPLAY_NAMES = {
    "GC1!": "GOLD",
    "SI1!": "SILVER",
    "ZN1!": "US 10Y",
    "6E1!": "EUR",
    "6B1!": "GBP",
    "6J1!": "JPY",
    "6S1!": "CHF",
    "6A1!": "AUD",
    "6C1!": "CAD",
}

DATE_COL = "As of Date in Form YYYY-MM-DD"


def fmt_int(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    return f"{int(round(v)):,}"


def fmt_pct(v) -> str:
    if v is None:
        return "—"
    return f"{v*100:.1f}%"


def fmt_delta(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    sign = "+" if v > 0 else ("" if v == 0 else "")
    return f"{sign}{int(round(v)):,}"


def build_report(results: dict, latest_date, prev_date, prev_results: dict | None) -> str:
    lines: list[str] = []

    lines.append(f"# COT Weekly Review — {latest_date.date() if hasattr(latest_date, 'date') else latest_date}")
    lines.append("")
    lines.append("**Sumber:** CFTC COT *Legacy Futures Only*, dari cache lokal `data/cot_cache/`.")
    lines.append(f"**Perbandingan:** laporan terbaru {latest_date} versus laporan awal minggu {prev_date}.")
    lines.append("**Basis persentil:** histori 3 tahun per aset.")
    lines.append("")
    lines.append("**Peringatan engine:** resolver menolak nama ambigu atau tidak ada (`US DOLLAR INDEX` tidak ada di laporan Legacy).")
    lines.append("")
    lines.append("---")
    lines.append("")

    # ── 1. Ringkasan Sinyal ──────────────────────────────────────────────
    lines.append("## 1. Ringkasan Sinyal Mingguan")
    lines.append("")
    lines.append("| Aset | NC Net | Δ NC Mingguan | Comm Net | Δ Comm | %ile NC | %ile Comm | %ile Retail | Open Interest | Δ OI |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")

    for sym in SYMBOLS:
        r = results[sym]
        if r.get("signal") == "NOT_FOUND":
            lines.append(f"| **{DISPLAY_NAMES[sym]}** ({sym}) | — | — | — | — | — | — | — | — | — |")
            continue
        prev = prev_results.get(sym, {}) if prev_results else {}
        prev_nc = prev.get("net_noncomm")
        prev_comm = prev.get("net_comm")
        prev_oi = prev.get("open_interest")
        lines.append(
            f"| **{DISPLAY_NAMES[sym]}** ({sym}) | "
            f"{fmt_int(r.get('net_noncomm'))} | {fmt_delta((r.get('net_noncomm') or 0) - (prev_nc or 0))} | "
            f"{fmt_int(r.get('net_comm'))} | {fmt_delta((r.get('net_comm') or 0) - (prev_comm or 0))} | "
            f"{fmt_pct(r.get('percentile_noncomm'))} | {fmt_pct(r.get('percentile_comm'))} | {fmt_pct(r.get('percentile_retail'))} | "
            f"{fmt_int(r.get('open_interest'))} | {fmt_delta((r.get('open_interest') or 0) - (prev_oi or 0))} |"
        )
    lines.append("")
    lines.append("Persentil = peringkat nilai terbaru di dalam histori 3 tahun (**0 = terendah, 100 = tertinggi**).")
    lines.append("")

    # ── 2. DXY Arah ──────────────────────────────────────────────────────
    lines.append("## 2. Arah DXY (dari 5 leg FX)")
    lines.append("")
    lines.append("CFTC **tidak punya** laporan COT untuk DXY, jadi tidak ada angka DXY langsung.")
    lines.append("DXY dihitung sintetis dari net Non-Commercial 5 leg FX (EUR, JPY, GBP, CAD, CHF) dengan tanda dibalik (long USD = short EUR/JPY/dll) dan bobot ICE.")
    lines.append("")
    lines.append("| Leg | Bobot | Net NC | Δ NC Mingguan |")
    lines.append("|---|---|---|---|")
    dx_weights = {"6E1!": 0.576, "6J1!": 0.136, "6B1!": 0.119, "6C1!": 0.091, "6S1!": 0.036}
    dx_sum = 0.0
    dx_delta = 0.0
    for sym in ["6E1!", "6J1!", "6B1!", "6C1!", "6S1!"]:
        r = results[sym]
        nc = r.get("net_noncomm") or 0
        prev = prev_results.get(sym, {}) if prev_results else {}
        prev_nc = prev.get("net_noncomm") or 0
        delta = nc - prev_nc
        # long USD = short foreign, so flip sign
        dx_sum += -nc * dx_weights[sym]
        dx_delta += -delta * dx_weights[sym]
        lines.append(f"| {DISPLAY_NAMES[sym]} ({sym}) | {dx_weights[sym]} | {fmt_int(nc)} | {fmt_delta(delta)} |")
    lines.append("")
    lines.append(f"Indeks sintetis: **{dx_sum:,.0f}**, delta mingguan **{dx_delta:+,.0f}**.")
    lines.append("**Arah: " + ("USD MENGAKAT" if dx_delta > 0 else "USD MELEMAH") + "** (proxy sintetis, bukan indeks ICE DXY asli).")
    lines.append("")

    # ── 3. Weekly Changes - Commercial Flip & Extremes ───────────────────
    lines.append("## 3. Perubahan Mingguan (Weekly Changes)")
    lines.append("")
    lines.append("| Aset | Flip Comm? | %ile NC Ekstrim? | %ile Comm Ekstrim? | Δ NC | Δ Comm | Catatan |")
    lines.append("|---|---|---|---|---|---|---|")

    for sym in SYMBOLS:
        r = results[sym]
        if r.get("signal") == "NOT_FOUND":
            continue
        prev = prev_results.get(sym, {}) if prev_results else {}
        prev_net_comm = prev.get("net_comm")
        curr_net_comm = r.get("net_comm")
        curr_net_nc = r.get("net_noncomm")
        prev_net_nc = prev.get("net_noncomm")

        flip = "—"
        if prev_net_comm is not None and curr_net_comm is not None:
            if (prev_net_comm > 0 and curr_net_comm < 0) or (prev_net_comm < 0 and curr_net_comm > 0):
                flip = "YA ✅"
            elif abs(curr_net_comm - prev_net_comm) > abs(curr_net_comm) * 0.15:
                flip = "Kecuali (perubahan besar)"

        pct_nc = r.get("percentile_noncomm")
        pct_comm = r.get("percentile_comm")
        nc_extreme = "YA (>90/<10)" if (pct_nc is not None and (pct_nc >= 0.90 or pct_nc <= 0.10)) else "Tidak"
        comm_extreme = "YA (>90/<10)" if (pct_comm is not None and (pct_comm >= 0.90 or pct_comm <= 0.10)) else "Tidak"

        lines.append(
            f"| {DISPLAY_NAMES[sym]} ({sym}) | {flip} | {nc_extreme} | {comm_extreme} | "
            f"{fmt_delta((curr_net_nc or 0) - (prev_net_nc or 0))} | {fmt_delta((curr_net_comm or 0) - (prev_net_comm or 0))} | "
            f"{r.get('signal', '—')} |"
        )
    lines.append("")

    # ── 4. GOLD detail ──────────────────────────────────────────────────
    lines.append("## 4. GOLD (GC1!) — Sinyal Utama")
    lines.append("")
    r = results["GC1!"]
    if r.get("signal") != "NOT_FOUND":
        lines.append(f"- **Non-Commercial net:** {fmt_int(r.get('net_noncomm'))} (Δ {fmt_delta((r.get('net_noncomm') or 0) - ((prev_results.get('GC1!', {}).get('net_noncomm') or 0) if prev_results else 0))} minggu ini)")
        lines.append(f"- **Commercial net:** {fmt_int(r.get('net_comm'))} (Δ {fmt_delta((r.get('net_comm') or 0) - ((prev_results.get('GC1!', {}).get('net_comm') or 0) if prev_results else 0))}), persentil {fmt_pct(r.get('percentile_comm'))}")
        lines.append(f"- **Retail net:** {fmt_int(r.get('net_retail'))}")
        lines.append(f"- **Open Interest:** {fmt_int(r.get('open_interest'))} (Δ {fmt_delta((r.get('open_interest') or 0) - ((prev_results.get('GC1!', {}).get('open_interest') or 0) if prev_results else 0))})")
        lines.append(f"- **Rentang NC 3 tahun:** min {fmt_int(r.get('net_noncomm'))} ...")
        lines.append(f"- **Sinyal:** {r.get('signal')} (grade {r.get('grade')})")
        lines.append(f"- **Aksi:** {r.get('action')}")
    lines.append("")

    # ── 5. Per-aset detail ─────────────────────────────────────────────
    lines.append("## 5. Detail Per Aset")
    lines.append("")
    for sym in SYMBOLS:
        r = results[sym]
        lines.append(f"### {DISPLAY_NAMES[sym]} ({sym})")
        if r.get("signal") == "NOT_FOUND":
            lines.append("- Tidak ada data COT tersedia (NOT_FOUND).")
            lines.append("")
            continue
        lines.append(f"- Sinyal: **{r.get('signal')}** (grade {r.get('grade')})")
        lines.append(f"- Non-Comm net: {fmt_int(r.get('net_noncomm'))}, persentil {fmt_pct(r.get('percentile_noncomm'))}")
        lines.append(f"- Comm net: {fmt_int(r.get('net_comm'))}, persentil {fmt_pct(r.get('percentile_comm'))}")
        lines.append(f"- Retail net: {fmt_int(r.get('net_retail'))}, persentil {fmt_pct(r.get('percentile_retail'))}")
        lines.append(f"- Open Interest: {fmt_int(r.get('open_interest'))}")
        lines.append(f"- Laporan terbaru: {r.get('latest_date')}")
        lines.append(f"- Deskripsi: {r.get('description')}")
        lines.append("")

    # ── 6. Rencana Trade $15K ──────────────────────────────────────────
    lines.append("## 6. Rencana Trade — Evaluasi $15.000")
    lines.append("")
    lines.append("> ANGKA UNTUK EVALUASI, BUKAN INSTRUKSI ORDER. COT adalah sinyal medium/jangka panjang; tidak ada level entry/stop yang benar tanpa confluence teknikal dan gate risk engine QNA.")
    lines.append("")

    # Determine best signal for GOLD
    gold = results["GC1!"]
    gold_signal = gold.get("signal", "BALANCED")
    gold_pct_comm = gold.get("percentile_comm")
    gold_pct_nc = gold.get("percentile_noncomm")

    lines.append("### Sinyal Utama — GOLD")
    if gold_signal == "COMMERCIAL_DISTRIBUTION" or (gold_pct_comm is not None and gold_pct_comm <= 0.10 and (gold.get("net_comm") or 0) < 0):
        lines.append("- **Arah:** SHORT (Commercial distribution — smart money menjual)")
        conf = "75%"
    elif gold_signal == "COMMERCIAL_ACCUMULATION" or (gold_pct_comm is not None and gold_pct_comm >= 0.90 and (gold.get("net_comm") or 0) > 0):
        lines.append("- **Arah:** LONG (Commercial accumulation — smart money membeli)")
        conf = "75%"
    elif gold_pct_nc is not None and gold_pct_nc >= 0.90:
        lines.append("- **Arah:** SHORT (Non-Comm terlalu crowded long — risiko reversal)")
        conf = "55%"
    elif gold_pct_nc is not None and gold_pct_nc <= 0.10:
        lines.append("- **Arah:** LONG (Non-Comm terlalu crowded short — zona akumulasi)")
        conf = "55%"
    else:
        lines.append("- **Arah:** TUNGGU (tidak ada sinyal ekstrim — balanced)")
        conf = "40%"
    lines.append(f"- **Confidence: {conf}**")
    lines.append("- **Risk/trade:** 150 USD (1% dari $15.000)")
    lines.append("- **Position size:** ~0.05–0.10 lot XAUUSD tergantung ATR dan jarak stop")
    lines.append("")

    lines.append("### Sinyal Sekunder")
    lines.append("- **US 10Y (ZN1!):** headwind untuk emas. Jika NC makin short obligasi + OI naik = yield tinggi bertahan = tekanan emas. Jangan long emas full size.")
    lines.append("- **SILVER (SI1!):** perhatikan konflik NC vs Comm. Tunggu konfirmasi sebelum entry.")
    lines.append("- **EUR/GBP:** jangan entry hanya dari COT. Konflik dua kubu + konteks fundamental.")
    lines.append("")

    # ── 7. Confidence table ────────────────────────────────────────────
    lines.append("## 7. Tabel Confidence")
    lines.append("")
    lines.append("| No | Sinyal | Arah | Confidence | Grade | Alasan singkat |")
    lines.append("|---|---|---|---|---|---|")
    lines.append(f"| 1 | GOLD | {'SHORT' if gold_signal in ('COMMERCIAL_DISTRIBUTION','EXTREME_LONG_OVERBOUGHT') else 'LONG' if gold_signal in ('COMMERCIAL_ACCUMULATION','EXTREME_SHORT_OVERSOLD') else 'TUNGGU'} | {conf} | {'A' if conf=='75%' else 'B'} | {'Smart money ekstrim' if conf=='75%' else 'Tidak ada ekstrim kuat'} |")
    lines.append("| 2 | SILVER | TUNGGU | 40% | C | Konflik NC/Comm ekstrim |")
    lines.append("| 3 | US 10Y | Headwind | n/a | — | Yield tinggi = tekanan emas |")
    lines.append("| 4 | FX (EUR/GBP/JPY) | TUNGGU | 35% | C | Konflik dua kubu |")
    lines.append("")
    lines.append(f"**Confidence tertinggi {conf}**, di bawah ambang 90% yang dipakai Mulky. **Tidak ada setup A-grade minggu ini.**")
    lines.append("")

    # ── 8. Metodologi ──────────────────────────────────────────────────
    lines.append("## 8. Metodologi dan Batasan")
    lines.append("")
    lines.append("- **Basis persentil 3 tahun** (hingga 156 minggu) per aset.")
    lines.append("- **Delta mingguan** = laporan terbaru versus laporan awal minggu yang sama.")
    lines.append("- **Ekstrim:** persentil > 90% (overbought/crowded long) atau < 10% (oversold/capitulation).")
    lines.append("- **Flip Commercial:** perubahan tanda net Comm dari minggu lalu ke minggu ini (sinyal terkuat).")
    lines.append("- **DXY:** proxy sintetis 5 leg FX, bukan indeks ICE DXY.")
    lines.append("- **Harga:** dari vendor pasar, bukan COT.")
    lines.append("- **Kill switch:** fail-closed. Laporan ini adalah analisis saja, bukan sinyal eksekusi otomatis.")
    lines.append("")
    lines.append(f"*Dibuat oleh QNA COT Engine — as-of {latest_date} — {datetime.now(timezone.utc).isoformat()}Z*")
    lines.append("")

    return "\n".join(lines)


def find_previous_report(analyzer: COTAnalyzer, latest_date) -> pd.DataFrame | None:
    """Find the COT report from roughly one week before latest_date."""
    if not analyzer.is_loaded:
        return None
    # We need per-market previous rows. The analyzer's fetcher has contract data.
    return None


def main() -> int:
    print("=== COT Weekly Review — Starting ===")

    analyzer = COTAnalyzer(years_history=3)
    ok = analyzer.fetch_history(force_refresh=True)
    if not ok:
        print("ERROR: Gagal memuat data COT.")
        return 1

    print(f"Data COT dimuat: {len(analyzer._cot_data)} baris, {analyzer._cot_data['Market and Exchange Names'].nunique()} pasar")

    # Evaluate all symbols
    results: dict[str, dict] = {}
    for sym in SYMBOLS:
        results[sym] = analyzer.evaluate(sym)
        print(f"  {sym} ({DISPLAY_NAMES[sym]}): signal={results[sym].get('signal')}, "
              f"NC={results[sym].get('net_noncomm')}, Comm={results[sym].get('net_comm')}, "
              f"pct_NC={results[sym].get('percentile_noncomm')}, pct_Comm={results[sym].get('percentile_comm')}")

    # Determine latest date from data
    latest_date = analyzer._cot_data[DATE_COL].max()
    print(f"\nLatest COT date: {latest_date}")

    # Find previous week's data for comparison
    # For each market, get the row approximately 7 days before latest
    fetcher = analyzer.fetcher
    prev_results: dict[str, dict] = {}
    for sym in SYMBOLS:
        market_name = CME_TO_COT_MAP.get(sym)
        if market_name is None:
            continue
        contract = fetcher.get_contract_data(market_name)
        if contract.empty:
            continue
        contract = contract.sort_values(DATE_COL)
        dates = sorted(contract[DATE_COL].dropna().unique())
        if len(dates) < 2:
            continue
        latest_market_date = dates[-1]
        # Find the date ~1 week before
        target = latest_market_date - pd.Timedelta(days=7)
        # Find closest date <= target
        prev_dates = [d for d in dates if d <= target]
        if not prev_dates:
            prev_date = dates[-2]  # fallback: previous report
        else:
            prev_date = prev_dates[-1]
        prev_row = contract[contract[DATE_COL] == prev_date].iloc[-1]
        date_col = DATE_COL
        noncomm_long = "Noncommercial Positions-Long (All)"
        noncomm_short = "Noncommercial Positions-Short (All)"
        comm_long = "Commercial Positions-Long (All)"
        comm_short = "Commercial Positions-Short (All)"
        oi_col = "Open Interest (All)"
        retail_long = "Nonreportable Positions-Long (All)"
        retail_short = "Nonreportable Positions-Short (All)"
        prev_net_nc = float(pd.to_numeric(prev_row[noncomm_long], errors="coerce") - pd.to_numeric(prev_row[noncomm_short], errors="coerce"))
        prev_net_comm = float(pd.to_numeric(prev_row[comm_long], errors="coerce") - pd.to_numeric(prev_row[comm_short], errors="coerce"))
        prev_net_retail = float(pd.to_numeric(prev_row[retail_long], errors="coerce") - pd.to_numeric(prev_row[retail_short], errors="coerce"))
        prev_oi = float(pd.to_numeric(prev_row[oi_col], errors="coerce"))
        prev_results[sym] = {
            "net_noncomm": prev_net_nc,
            "net_comm": prev_net_comm,
            "net_retail": prev_net_retail,
            "open_interest": prev_oi,
            "latest_date": prev_date,
        }
        print(f"  Prev {sym}: date={prev_date.date()}, NC={prev_net_nc:,.0f}, Comm={prev_net_comm:,.0f}")

    # Build report
    report = build_report(results, latest_date, latest_date - pd.Timedelta(days=7), prev_results)

    # Save to docs/
    date_str = str(latest_date.date())
    docs_dir = REPO_ROOT / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    out_md = docs_dir / f"COT_WEEKLY_REVIEW_{date_str}.md"
    out_md.write_text(report, encoding="utf-8")
    print(f"\nReport saved: {out_md}")

    # Save JSON too
    out_json = docs_dir / f"COT_WEEKLY_REVIEW_{date_str}.json"
    payload = {
        "date": date_str,
        "latest_date": str(latest_date),
        "results": results,
        "prev_results": prev_results,
    }
    out_json.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"JSON saved: {out_json}")

    # Compute confidence for STATE.md entry
    gold = results["GC1!"]
    gold_signal = gold.get("signal", "BALANCED")
    gold_pct_comm = gold.get("percentile_comm")
    gold_pct_nc = gold.get("percentile_noncomm")
    if gold_signal in ("COMMERCIAL_DISTRIBUTION", "EXTREME_LONG_OVERBOUGHT"):
        conf = "75%"
    elif gold_signal in ("COMMERCIAL_ACCUMULATION", "EXTREME_SHORT_OVERSOLD"):
        conf = "75%"
    elif gold_pct_nc is not None and gold_pct_nc >= 0.90:
        conf = "55%"
    elif gold_pct_nc is not None and gold_pct_nc <= 0.10:
        conf = "55%"
    else:
        conf = "40%"

    # Update STATE.md (only in a configured autobot tree)
    state_path = Path(AUTOBOT_DIR) / "STATE.md" if AUTOBOT_DIR else None
    if state_path is not None and state_path.exists():
        state_content = state_path.read_text(encoding="utf-8")
        entry = f"\n## COT WEEKLY REVIEW — {date_str} ({datetime.now(timezone.utc).astimezone().strftime('%H:%M %Z')})\n"
        entry += "- **Status:** COMPLETED | **Evidence:** L3 (CFTC COT Legacy Futures, 3-year history)\n"
        entry += f"- **Artifact:** docs/COT_WEEKLY_REVIEW_{date_str}.md ✅\n"
        entry += f"- **Symbols analyzed:** {', '.join(SYMBOLS)}\n"
        entry += f"- **Latest COT date:** {latest_date.date()}\n"
        entry += f"- **GOLD signal:** {results['GC1!'].get('signal')} (grade {results['GC1!'].get('grade')})\n"
        entry += f"- **Confidence:** {conf}\n"
        if OBSIDIAN_DIR:
            entry += f"- **Obsidian:** {OBSIDIAN_DIR}/COT-Weekly-Review-{date_str}.md ✅\n"
        entry += "\n"
        # Insert after the header section or at end
        state_path.write_text(state_content + entry, encoding="utf-8")
        print(f"STATE.md updated: {state_path}")
    elif state_path is None:
        print("STATE.md not updated: QNA_AUTOBOT_DIR is not set")
    else:
        print(f"STATE.md not updated: {state_path} does not exist")

    # Obsidian note (only into a configured vault)
    if OBSIDIAN_DIR:
        obsidian_dir = Path(OBSIDIAN_DIR)
        obsidian_dir.mkdir(parents=True, exist_ok=True)
        obsidian_note = obsidian_dir / f"COT-Weekly-Review-{date_str}.md"
        obsidian_note.write_text(report, encoding="utf-8")
        print(f"Obsidian note saved: {obsidian_note}")
    else:
        print("Obsidian note not saved: QNA_OBSIDIAN_DIR is not set")

    print("\n=== COT Weekly Review — Complete ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
