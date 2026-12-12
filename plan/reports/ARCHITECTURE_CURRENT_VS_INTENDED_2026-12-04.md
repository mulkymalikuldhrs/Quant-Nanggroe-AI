# Arsitektur QNA: Kondisi Terukur vs. Arsitektur yang Dimaksud

**Tanggal:** 2026-12-04  
**Status:** audit arsitektur read-only; tidak ada perubahan kode, permission, atau status kapital  
**Ruang lingkup:** jalur data/sinyal, admission, eksekusi, gateway, adapter broker, dan jalur alternatif yang dapat melewati gate  
**Dasar hukum:** `AGENTS.md:16-32`, `AGENTS.md:82-84`, `CANONICAL.md` (kapital **NO-GO**)  
**Kesimpulan singkat:** arsitektur yang dimaksud sudah tergambar jelas, tetapi implementasi memiliki **dua jalur order** dan satu jalur failover yang dapat mengubah penolakan kebijakan menjadi *simulated fill* di `PaperExchangeBroker`. Ini bukan klaim profit atau izin live; ini temuan integritas eksekusi.

---

## 1. Ringkasan eksekutif

1. **Jalur order resmi (ExecutionManager) relatif benar**: `KillSwitch` → `RiskManager` → `send_order_request` → broker. Order yang tidak `FILLED` dikembalikan `None`, bukan fill palsu (`quant_nanggroe/engine/execution/manager.py:1077-1101`).
2. **Ada jalur order kedua melalui `ExchangeManager`** (`POST /api/brokers/{name}/order`). Jalur ini memakai `send_order_request` untuk MT5, tetapi **tidak menangani `OrderGatewayRefused` sebagai penolakan kebijakan**. Refusal tersebut dibungkus menjadi `OrderError` lalu ditangkap oleh `except Exception` di `ExchangeManager`, yang mencatatnya sebagai kegagalan broker (`quant_nanggroe/exchange/mt5_broker.py:752-759`; `quant_nanggroe/exchange/manager.py:429-462`).
3. **Konsekuensi failover**: setelah ambang `max_errors=5` (`quant_nanggroe/exchange/manager.py:97-109`), broker utama ditandai tidak sehat dan `ExchangeManager` dapat memilih `PaperExchangeBroker` yang didaftarkan sebagai `failover` (`quant_nanggroe/services.py:241-243`). `PaperExchangeBroker.place_order` **tidak memiliki admission, permission, kill-switch, atau size gate** (`quant_nanggroe/exchange/paper_broker.py:273-335`). Jadi penolakan admission dapat berubah menjadi *simulated fill*.
4. **Sifat kondisional, bukan klaim exploit instan**: jalur ini memerlukan (a) lima error/refusal berurutan pada broker utama, (b) paper broker terdaftar dan `connected`, dan (c) `QNA_ALLOW_PAPER=1` agar `PaperExchangeBroker.connect()` berhasil (`quant_nanggroe/exchange/paper_broker.py:137-149`). Tetap merupakan pelanggaran invariant `AGENTS.md:31`: setiap jalur order harus melewati gateway resmi.
5. **Lifecycle admission belum pernah dilalui**: 115 strategi terdaftar, 96 memiliki entri ledger, 19 terdaftar tanpa entri ledger, dan **0** berada di `PAPER`/`LIVE`; seluruh 96 entri berstatus `candidate`. Ini konsisten dengan kapital **NO-GO**, tetapi berarti arsitektur end-to-end belum diuji oleh satu pun strategi yang admitted.
6. **Kontrak sinyal belum seragam**: enam modul strategi masih mengembalikan `dict`, bukan `StrategySignal`. `momentum_breakout_strategy` terukur menghasilkan `ALL_FLAT`/0 trade pada walk-forward karena mismatch format (`plan/reports/T12_3_GUARD_TUNING.md:207,238`).

---

## 2. Arsitektur yang dimaksud

Sumber: `AGENTS.md:16-24`. Invariant: sinyal hanya `StrategySignal`; otoritas risiko dan permission berada di luar strategi/agen; setiap order melewati gateway resmi; evidence yang hilang/stale/ambigu berarti **DENY** (`AGENTS.md:29-32`).

```mermaid
flowchart TD
    A["market/data adapters"] --> B["data quality + provenance"]
    B --> C["research / hypothesis registry"]
    C --> D["strategy signal<br/>StrategySignal only, no orders"]
    D --> E["backtest / walk-forward / OOS<br/>independent validation"]
    E --> F["human admission + lifecycle ledger<br/>GateEvidence"]
    F --> G["portfolio / risk allocation"]
    G --> H["execution gateway + pre-send gates<br/>account policy"]
    H --> I["broker adapter (MT5X)"]
    I --> J["reconciliation"]
    J --> K["journal"]
    K --> L["monitoring"]
    F -->|"evidence missing / stale"| X["DENY; capital NO-GO"]
```

Arti tiap tahap yang harus dapat dibuktikan:

| Tahap | Bukti yang diharapkan | Kondisi terukur |
|---|---|---|
| Data + provenance | sumber, instrumen, timezone, coverage, integritas | ada modul data/quality; belum diaudit penuh di laporan ini |
| Research / hipotesis | hipotesis falsifiable, grid pra-registrasi | ada registry riset; belum semua strategi punya hipotesis |
| Sinyal | `StrategySignal` saja | 6 modul masih `dict` (lihat M4) |
| Validasi | IS/WF/OOS terpisah, instrumen yang dimaksud | walk-forward admission memakai satu seri BTC-USD untuk semua strategi (`plan/reports/BACKTEST_ALL_2026-12-02.md:330-332`) |
| Admission | `GateEvidence`, transisi `CANDIDATE → PAPER → LIVE` | 96/96 `candidate`; 0 `PAPER`/`LIVE` |
| Portofolio/risiko | otoritas di luar strategi | ada `RiskManager`; tetapi tidak semua adapter memanggilnya |
| Eksekusi | satu gateway, pre-send gates | ada dua jalur; satu jalur dapat failover ke paper tanpa gate |
| Broker | adapter MT5X | default kode masih `MT5Broker`; template env memilih `mt5x` |
| Rekonsiliasi/journal | deal broker otoritatif | ada jalur; belum diverifikasi end-to-end di laporan ini |

---

## 3. Arsitektur terukur

### 3.1 Jalur resmi: `POST /api/trading/order`

```mermaid
flowchart TD
    A["POST /api/trading/order"] --> B["quant_nanggroe/api/routes/trading.py<br/>place_order()"]
    B --> C["require_role()"]
    C --> D["Order(metadata={strategy_name})"]
    D --> E["ExecutionManager.execute_order()"]
    E --> F["KillSwitch<br/>reduce_only exempt"]
    E --> G["RiskManager.check_trade()<br/>mandated stop"]
    F --> H["broker.submit_order()"]
    G --> H
    H --> I["MT5 adapter"]
    I --> J["quant_nanggroe/connectors/mt5_broker.py<br/>place_order()"]
    J --> K["send_order_request()<br/>order_gateway.py"]
    K --> L{"admission / permission / size"}
    L -->|"lolos"| M["broker MT5"]
    L -->|"refuse"| N["OrderGatewayRefused"]
    M --> O{"FILLED?"}
    O -->|"ya"| P["Order result"]
    O -->|"tidak"| Q["None; bukan phantom fill"]
```

Bukti kunci:

- `quant_nanggroe/api/routes/trading.py:234-345` — route, `require_role()` di `:250`, `Order` dengan `metadata={"strategy_name": ...}` di `:273-288`, `execute_order` di `:293`.
- `quant_nanggroe/engine/execution/manager.py:507` — `execute_order()`; kill switch `:851-918`; risk `:920-1075`; submit `:1077-1079`; non-`FILLED` → `None` `:1082-1101`.
- `quant_nanggroe/connectors/mt5_broker.py:488` — `place_order()`; connector kill switch `:492-520`; account policy `:529`; identity re-read `:683-692`; `send_order_request` `:698-725`.
- `quant_nanggroe/engine/execution/order_gateway.py:388` — `send_order_request`; gate kill switch `:67`; admission `:100-173`; permission `:176-205`; size `:208`.

### 3.2 Jalur kedua: `POST /api/brokers/{name}/order`

```mermaid
flowchart TD
    A["POST /api/brokers/{name}/order"] --> B["quant_nanggroe/api/routes/brokers.py<br/>place_order()"]
    B --> C["require_role()"]
    C --> D["Order tanpa metadata strategy"]
    D --> E["ExecutionManager.execute_order()"]
    E --> F["ExchangeBrokerAdapter.submit_order()"]
    F --> G["ExchangeManager.place_order()"]
    G --> H["MT5 exchange adapter"]
    H --> I["send_order_request()"]
    I -->|"OrderGatewayRefused"| J["mt5_broker: bungkus jadi OrderError"]
    J --> K["ExchangeManager: except Exception<br/>record_error + failover"]
    K -->|"setelah max_errors=5"| L["PaperExchangeBroker<br/>tanpa admission/permission/size"]
    L --> M["simulated fill"]
    K -->|"belum ambang"| N["ExchangeError ke caller"]
```

Bukti kunci:

- `quant_nanggroe/api/routes/brokers.py:176-233` — route; `require_role()` `:179`; `Order` tanpa metadata `:202-208`; `ExecutionManager` `:223`; `execute_order` `:224`.
- `quant_nanggroe/api/routes/trading.py:36-113` — `ExchangeBrokerAdapter.submit_order()`; `exchange.place_order` `:99-109`; `strategy_name` hanya dibaca dari `metadata["strategy_name"]` `:106`.
- `quant_nanggroe/exchange/manager.py:372-462` — `place_order()`; `TradingPermissionDenied` di-re-raise `:413-428`; `except Exception` `:429`; `_record_error` `:430`; failover `:436-453`; failover juga hanya mengecualikan `TradingPermissionDenied` `:454-456`.
- `quant_nanggroe/exchange/manager.py:97-109` — `max_errors: int = 5` default.
- `quant_nanggroe/exchange/manager.py:327-341` — `error_count` naik; `healthy=False` saat ambang; `_promote_failover()`.
- `quant_nanggroe/services.py:241-243` — paper didaftarkan sebagai `failover`.
- `quant_nanggroe/exchange/paper_broker.py:273-335` — `place_order()` tanpa gate admission/permission/kill-switch/size.
- `quant_nanggroe/exchange/paper_broker.py:137-149` — `connect()` menolak kecuali `QNA_ALLOW_PAPER=1`.

### 3.3 Mengapa `OrderGatewayRefused` lolos dari klasifikasi kebijakan

`OrderGatewayRefused` adalah `RuntimeError`, bukan `TradingPermissionDenied`:

- `quant_nanggroe/engine/execution/order_gateway.py:48` — `class OrderGatewayRefused(RuntimeError)`.
- `quant_nanggroe/engine/execution/order_gateway.py:134-148` — admission: `if risk_reducing or not strategy: return`; `stage is None` → `ADMISSION_NOT_RECORDED`; hanya `PAPER`/`LIVE` lolos; demo relaxation `:154-166`.
- `quant_nanggroe/exchange/mt5_broker.py:752-759` — hanya `OrderError`/`ExchangeError` yang di-re-raise; `RuntimeError` masuk `except Exception` dan dibungkus `OrderError`.
- `quant_nanggroe/exchange/manager.py:413-428` — hanya `TradingPermissionDenied` yang dianggap policy denial; `OrderGatewayRefused` tidak termasuk.
- `quant_nanggroe/exchange/manager.py:429-462` — karena bukan `TradingPermissionDenied`, refusal dicatat sebagai broker error dan memicu failover.

Ini adalah **misklasifikasi tipe exception**, bukan sekadar bug kosmetik: health signal broker tercemar oleh penolakan kebijakan yang benar.

---

## 4. Perbandingan per tahap

| Tahap yang dimaksud | Implementasi terukur | Selisih |
|---|---|---|
| Sinyal hanya `StrategySignal` | 6 modul mengembalikan `dict`; `momentum_breakout` terukur 0 trade | M4 |
| Validasi pada instrumen yang dimaksud | semua admission WF memakai satu seri BTC-USD; backtest gate satu EURUSD 15m | M10 |
| Admission manusia + ledger | 96/96 `candidate`; 19 modul tanpa ledger; 0 `PAPER`/`LIVE` | M3, M11 |
| Satu gateway order | jalur `trading.py` memakai gateway; jalur `brokers.py` dan adapter non-MT5 memakai gate yang berbeda | M1, M2 |
| Policy refusal = denial, bukan broker failure | `OrderGatewayRefused` dibungkus `OrderError` lalu failover | M1 |
| Broker MT5X | default kode `MT5Broker`; template env `mt5x` | M5 |
| Path portabel | `os.getcwd()` di broker pack dan council logger | M6 |
| Provider MUE-X | registry mengklaim ratusan provider; discovery 0 | M7 |
| Agen eksekusi | `orders_placed=[]`, `NO_ORDERS_TRANSMITTED`, tanpa ToolNode | M8 |
| Atribusi strategi | `strategy_name` vs `strategy` tidak seragam | M9 |
| Identitas akun MT5X | validasi ada, tetapi residual falsy/overwrite | M12 |

---

## 5. Register mismatch

Severity: **Critical (conditional)** = dapat menghasilkan fill simulasi dari order yang ditolak, tetapi memerlukan ambang error + paper aktif; **High** = melanggar invariant atau membuat kapabilitas tidak dapat dipercaya; **Medium** = drift operasional/portabilitas; **Low** = residual.

| ID | Severity | Temuan | Bukti `file:line` | Dampak | Remediasi |
|---|---|---|---|---|---|
| **M1** | **Critical (conditional)** | `OrderGatewayRefused` diklasifikasikan sebagai broker error, memicu health poisoning dan failover ke `PaperExchangeBroker` tanpa gate | `quant_nanggroe/engine/execution/order_gateway.py:48`; `:134-148`; `quant_nanggroe/exchange/mt5_broker.py:752-759`; `quant_nanggroe/exchange/manager.py:413-429`; `:429-462`; `:97-109`; `quant_nanggroe/services.py:241-243`; `quant_nanggroe/exchange/paper_broker.py:273-335`; `:137-149` | Order yang ditolak admission dapat menjadi *simulated fill* setelah 5 error; health broker tercemar; journal/evidence dapat berisi fill yang tidak pernah diizinkan | Buat exception payung `PolicyRefusal` (atau turunkan `OrderGatewayRefused` dari `TradingPermissionDenied`), tangkap eksplisit sebelum `except Exception`; **jangan failover** untuk policy refusal; `PaperExchangeBroker.place_order` wajib memanggil gate yang sama; negative control dengan `max_errors=1`, strategi `candidate`, dan paper aktif harus membuktikan tidak ada fill |
| **M2** | **High** | Cakupan gateway tidak seragam: adapter non-MT5 hanya memanggil `enforce_trading_permission`, tanpa kill switch, size gate, atau admission ledger | `quant_nanggroe/exchange/ccxt_broker.py:463-467`; `quant_nanggroe/exchange/alpaca_broker.py:569-591`; `quant_nanggroe/exchange/ibkr_broker.py:468-478`; `quant_nanggroe/exchange/exness_broker.py:515` | Invariant `AGENTS.md:31` ("every order path passes the sanctioned execution gateway") tidak berlaku untuk semua adapter; perilaku gate berbeda per broker | Semua adapter memanggil `send_order_request`; adapter yang tidak dapat memenuhi kontrak ditandai `data_only`/non-trading; test kontrak per adapter |
| **M3** | **High** | `POST /api/brokers/{name}/order` tidak mengirim atribusi strategi; `ExchangeBrokerAdapter` hanya membaca `strategy_name`; admission gate kembali lebih awal untuk `not strategy` | `quant_nanggroe/api/routes/brokers.py:202-208`; `quant_nanggroe/api/routes/trading.py:106`; `quant_nanggroe/engine/execution/order_gateway.py:134-135` | Route tidak dapat dipakai untuk order yang dapat di-admission; penolakan bergantung pada gate permission berikutnya, bukan admission; dua route memiliki kontrak berbeda | Wajibkan `strategy_name`; validasi terhadap registry/ledger sebelum `Order`; satukan DTO dengan `trading.py`; hapus route jika tidak diperlukan |
| **M4** | **High** | Enam modul strategi mengembalikan `dict`, bukan `StrategySignal`; `momentum_breakout` terukur `ALL_FLAT`/0 trade | `quant_nanggroe/engine/strategies/momentum_breakout.py:32-45`; `rg` menemukan `market_maker.py`, `mean_reversion.py`, `scalping.py`, `stat_arb.py`, `volatility_breakout.py` dengan signature `-> dict`; `plan/reports/T12_3_GUARD_TUNING.md:207,238` | Walk-forward dan admission tidak dapat mengevaluasi strategi tersebut; hasil 0 trade adalah artefak kontrak, bukan bukti edge | Migrasikan ke `Strategy`/`StrategySignal`, atau tandai non-live dan keluarkan dari registry live; test kontrak yang gagal jika strategi live mengembalikan non-`StrategySignal` |
| **M5** | **Medium** | Lifecycle admission belum pernah dilalui; 19 strategi terdaftar tanpa entri ledger | `quant_nanggroe/engine/strategies/__init__.py:26-37` (auto-import semua `*.py`); `quant_nanggroe/engine/strategies/registry.py:72-84`; `paper_state/strategy_registry.json` (96 entri, semua `candidate`) | Tidak ada satu pun jalur `CANDIDATE → PAPER → LIVE` yang diuji end-to-end; 19 modul tidak terlihat oleh ledger | Rekonsiliasi registry vs ledger; test invariant "setiap strategi live punya entri ledger"; jangan promosikan tanpa `GateEvidence` |
| **M6** | **Medium** | Backend broker default tidak konsisten: kode memilih `MT5Broker` bila env tidak diset, template memilih `mt5x` | `quant_nanggroe/connectors/mt5x_broker.py:779-805`; `.env.example:103`; `.env.template:74`; `plan/qna_plan.json:1203` | Deployment dapat berjalan pada adapter yang berbeda dari yang dimaksud; perilaku gate/identitas berbeda | Fail closed bila backend tidak eksplisit pada mode live; satu sumber kebenaran; log backend terpilih saat startup |
| **M7** | **Medium** | Path bergantung `os.getcwd()` | `quant_nanggroe/exchange/broker_pack.py:463,485,488`; `quant_nanggroe/agents/debate/council_logger.py:50`; melanggar `AGENTS.md:82` | Mode trading dan lokasi log berubah menurut direktori kerja; dapat memilih mode yang salah secara senyap | Turunkan root dari `Path(__file__).resolve()`; test cwd-diff (jalankan dari dua cwd, hasil harus sama) |
| **M8** | **Medium** | Registry MUE-X mengklaim ratusan provider, discovery mengembalikan 0 | `quant_nanggroe/hedge_fund/signals/qna_strategies.py:4,17,50-52`; `quant_nanggroe/hedge_fund/signals/registry.py:4`; log `MUE-X strategies dir not found: ...\\external\\mue_x\\genes\\qna_strategies` | Sinyal MUE-X tidak aktif; health/registry dapat menyesatkan; klaim kapabilitas tidak sesuai runtime | Registry harus sama dengan hasil discovery; health `DEGRADED` bila direktori hilang; jangan tampilkan jumlah provider yang tidak dapat dimuat |
| **M9** | **Medium** | Agen eksekusi tidak memiliki jalur transmisi; `orders_placed=[]`, `NO_ORDERS_TRANSMITTED` | `quant_nanggroe/agents/execution/agent.py:132-147,169-176` | Aman (fail-closed), tetapi kapabilitas "execution agent" tidak terbukti; jangan sebut agen dapat mengeksekusi | Jika akan mengeksekusi, hubungkan hanya ke `ExecutionManager` dengan gate; jika tidak, dokumentasikan sebagai advisory/read-only dan hapus klaim eksekusi |
| **M10** | **High** (validasi) | Validasi admission memakai satu seri untuk semua strategi | `plan/reports/BACKTEST_ALL_2026-12-02.md:330-332` | Strategi FX, fundamental, dan cross-asset tidak divalidasi pada instrumen/sesi/biaya yang dimaksud; hasil adalah screen, bukan performa deployable | Dataset per instrumen; larang admission jika instrumen tidak sesuai; catat coverage dan biaya per strategi |
| **M11** | **Low** | Atribusi strategi tidak seragam: `strategy_name` vs `strategy` | `quant_nanggroe/api/routes/trading.py:287`; `quant_nanggroe/agents/tools/execution.py:135`; `quant_nanggroe/agents/execution/tools.py:230`; `quant_nanggroe/connectors/mt5_broker.py:614-615` | Sebagian order kehilangan atribusi pada jalur tertentu; audit/journal tidak konsisten | Satu skema metadata; tolak key yang tidak dikenal; test atribusi end-to-end |
| **M12** | **Low** | Residual validasi identitas MT5X: `falsy self.login` dan overwrite tanpa perbandingan | `quant_nanggroe/connectors/mt5x_broker.py:287-311` | Klaim HERMES bahwa identitas tidak divalidasi sudah **stale**; residual tetap ada pada kasus login `0`/kosong dan akun yang berubah | Cek `is None`/string kosong secara eksplisit; bandingkan account sebelum order; test negatif |
| **M13** | **Info** | Tidak ada `PAPER`/`LIVE`; kapital **NO-GO** | `paper_state/strategy_registry.json`; `quant_nanggroe/engine/risk/trading_permission.py` (`MIN_OOS_PROFIT_FACTOR=1.30`, `MIN_OOS_TRADES=200`) | Ini **bukan** pelanggaran; ini kebijakan yang benar. Tetapi tidak ada bukti end-to-end bahwa lifecycle dapat berjalan | Jangan promosikan tanpa gate; setelah bukti OOS valid, uji satu strategi di PAPER dengan gate penuh |

---

## 6. Bukti terukur

Perintah dan hasil yang dijalankan pada 2026-12-04:

```text
registered 115 / admitted 96
```

`admitted` di sini berarti "memiliki entri ledger", bukan "diizinkan trading". Seluruh 96 entri berstatus `candidate`; 19 modul terdaftar tanpa entri ledger:

```text
bollinger_mr, calendar_month_effect, cross_sectional_momentum,
donchian_trend, gap_trading, liquidity_filter, low_vol_anomaly,
macd_trend, market_anomalies, momentum_crash_protected,
opening_range_breakout, overnight_effect, partial_moment_momentum,
quality_factor, residual_momentum, rsi_reversal, stat_arb_residual,
value_factor, vol_risk_premium
```

Kontrak sinyal:

```text
$ rg -l 'def generate_signal\(self, data[^)]*\) -> dict' quant_nanggroe/engine/strategies --glob '*.py'
quant_nanggroe/engine/strategies/market_maker.py
quant_nanggroe/engine/strategies/mean_reversion.py
quant_nanggroe/engine/strategies/momentum_breakout.py
quant_nanggroe/engine/strategies/scalping.py
quant_nanggroe/engine/strategies/stat_arb.py
quant_nanggroe/engine/strategies/volatility_breakout.py
```

Walk-forward untuk `momentum_breakout_strategy`:

```text
0 folds, 0 trades, ERROR_UNMEASURED
returns dict with signal key; harness expects StrategySignal with direction
```

Sumber: `plan/reports/T12_3_GUARD_TUNING.md:202,207,238`.

Validasi satu seri:

```text
Every admission walk-forward uses one BTC-USD daily series for all strategies,
including FX, fundamental, and cross-asset strategies.
```

Sumber: `plan/reports/BACKTEST_ALL_2026-12-02.md:330-332`.

---

## 7. Batas laporan dan status

- Laporan ini **tidak** mengubah kode, permission, risk limit, kill switch, atau status kapital.
- M1 adalah temuan **kondisional**. Tidak ada klaim bahwa order live dapat dieksekusi sekarang; kapital tetap **NO-GO** dan tidak ada strategi `PAPER`/`LIVE`.
- M1 belum diuji dengan eksekusi end-to-end pada akun/paper aktif; buktinya adalah kombinasi pembacaan source dan kontrak exception. Negative control direkomendasikan sebelum perbaikan dianggap selesai.
- M2–M13 adalah mismatch arsitektur/evidence, bukan klaim kerentanan yang dapat dieksploitasi dari internet.
- Status gate Q4/Q6/Q7/Q8 tetap **FAIL** sesuai `plan/reports/q_gates/Q_GATE_TRUTH_2026-12-04.md`; laporan ini tidak mengubah status tersebut.
- Dokumen ini adalah **evidence/report**, bukan plan of record. Plan tetap `plan/UNIFIED_MASTER_PLAN.md`.
