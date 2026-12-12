> **ARCHIVED — superseded by the 2026-10 audit** (`data/oos_evidence/probability_distribution.json`).

> This document contained the old config: `exit_z=0.1`, `PF=1.3202`, `257 trades`.
> The 2026-10 audit improved these to `exit_z=0.05`, `PF=1.334`, `249 trades`.
> It is retained for historical reference only and must not be cited as current.
> Measured state lives in `TRUTH.md` and `data/trading_permission.json`.


Dokumen ini merupakan ringkasan analisis terhadap distribusi probabilitas yang digunakan dalam trading kuantitatif, berdasarkan file sumber `E:\Downloads\Distribusi Probabilitas dalam Kuantitatif Trading.md`. Dokumen asal merupakan respons dari Gemini atas prompt pengguna yang meminta penjelasan cara kerja, rumus, dan penerapan distribusi tersebut dalam trading, algoritmik, dan kuantitatif keuangan.

---

## 1. Daftar Distribusi yang Dibahas

Berdasarkan dokumen sumber, terdapat **15 distribusi probabilitas** yang dibahas secara rinci:

1. **Binomial Distribution (Distribusi Binomial)**
2. **Lognormal Distribution (Distribusi Lognormal)**
3. **Poisson Distribution (Distribusi Poisson)**
4. **Student-t Distribution (Distribusi Student-t)**
5. **Pareto Distribution (Distribusi Pareto)**
6. **Normal / Gaussian Distribution (Distribusi Normal/Gauss)**
7. **Geometric Distribution (Distribusi Geometrik)**
8. **Weibull Distribution (Distribusi Weibull)**
9. **Exponential Distribution (Distribusi Eksponensial)**
10. **Generalized Extreme Value Distribution (GEV)**
11. **Skew-Normal Distribution (Distribusi Normal Miring)**
12. **Gamma Distribution (Distribusi Gamma)**
13. **Cauchy Distribution (Distribusi Cauchy/Lorentz)**
14. **Generalized Hyperbolic Distribution (GH Distribution)**
15. **Beta Distribution (Distribusi Beta)**

---

## 2. Parameter Kunci dari Setiap Distribusi

Berikut adalah parameter utama untuk setiap distribusi yang dibahas:

### Binomial
- **n**: jumlah percobaan/independen
- **k**: jumlah keberhasilan yang ditargetkan
- **p**: probabilitas sukses pada setiap percobaan

> *"Distribusi ini menghitung jumlah keberhasilan (k) dari percobaan independen n yang masing-masing punya peluang sukses yang sama, yaitu p."*

### Lognormal
- **μ**: mean dari return log
- **σ**: standar deviasi dari return log
> *"Jika return logaritmik harga aset berdistribusi normal, maka harga aset itu sendiri berdistribusi lognormal."*

### Poisson
- **λ** (_lambda_): laju rata-rata kejadian per interval waktu/ruang

### Student-t
- **ν** (_nu_): derajat kebebasan
> *"Semakin besar ν, ia mendekati distribusi normal; namun untuk ν yang kecil, ekornya menjadi gemuk."*

### Pareto
- **α** (_alpha_): indeks ekor
- **xₘ** (_x min_): nilai minimum

### Normal (Gaussian)
- **μ**: mean/rata-rata
- **σ**: standar deviasi
> *"Rata-rata (mean), median, dan modus berada di titik tengah yang sama, dengan lebar distribusi diatur oleh standar deviasi (σ)."*

### Geometrik
- **p**: peluang keberhasilan pada setiap percobaan

### Weibull
- **λ**: parameter skala
- **k**: parameter bentuk

### Eksponensial
- **λ**: laju rata-rata kejadian

### GEV (Generalized Extreme Value)
- Kombinasi dari tiga distribusi ekstrim (Gumbel, Fréchet, Weibull) yang dikontrol oleh parameter bentuk.

### Skew-Normal
- **α**: parameter kemiringan/asimetris
- **μ**: lokasi
- **σ**: skala
> *"Jika α = 0, ia menjadi distribusi normal biasa."*

### Gamma
- **k**: parameter bentuk
- **θ**: parameter skala

### Cauchy
- **x₀**: lokasi (median)
- **γ**: parameter skala
> *"Memiliki ekor yang sangat ekstrem (...) sampai-sampai nilai rata-rata (mean) dan variansnya secara matematis tidak terdefinisi."*

### Generalized Hyperbolic
- Parameter fleksibel meliputi skewness dan kurtosis
> *"Distribusi ini mencakup banyak distribusi lain (seperti Student-t, Variance-Gamma, Normal-Inverse Gaussian) sebagai kasus khususnya."*

### Beta
- **α**: parameter bentuk pertama
- **β**: parameter bentuk kedua
> *"Berbeda dari distribusi lainnya, Distribusi Beta hanya bekerja pada rentang interval terbatas antara 0 dan 1 [0, 1]."*

---

## 3. Penggunaan Distribusi untuk Model Harga Aset

### Lognormal — fondasi utama Black-Scholes
> *"Merupakan fondasi utama dalam model penentuan harga opsi terkenal, yaitu Black-Scholes-Merton."*

Distribusi lognormal menjadi dasar dari model **Black-Scholes-Merton** karena harga aset tidak bisa negatif dan return logaritmiknya diasumsikan normal. Ini mencegah nilai harga saham menjadi negatif.

### Binomial — model pohon harga opsi
> *"Menjadi mesin utama di balik model pohon Cox-Ross-Rubinstein untuk pricing opsi."*

Model binomial digunakan dalam **pohon Cox-Ross-Rubinstein**, di mana harga aset dapat naik atau turun pada setiap langkah sebelum konvergen ke distribusi lognormal Black-Scholes.

### Normal — dasar awal analisis statistik
> *"Menjadi asumsi dasar awal dalam kalkulasi Value at Risk (VaR) parametrik sederhana."*

Distribusi normal digunakan untuk perhitungan Z-Score dalam strategi mean reversion dan pairs trading.

### GH Distribution — model return aset modern
> *"Dipakai oleh hedge fund papan atas untuk pemodelan return harian dan intra-day aset crypto, forex, maupun ekuitas yang sangat volatile."*

GH Distribution dipilih karena kemampuannya menangkap skewedness dan kurtosis secara bersamaan.

### Cauchy — pemodelan ekor ekstrem
> *"Digunakan dalam studi fisika kuantum dan econophysics untuk memodelkan perilaku pembalikan harga ekstrim yang tidak mengikuti Teorema Limit Pusat (CLT)."*

---

## 4. Penggunaan untuk Perhitungan Risiko dan Position Sizing

### Student-t — manajemen risiko VaR
> *"Sangat populer dalam manajemen risiko kuantitatif (seperti perhitungan Value at Risk / VaR). Return ekuitas harian biasanya paling pas dicocokkan dengan ν antara 3 sampai 6."*

Distribusi Student-t lebih akurat untuk VaR karena ekor lebih berat dibandingkan normal.

### Pareto — pemodelan risiko ekstrim
> *"Merupakan distribusi paling berbahaya yang dipelajari dalam pemodelan risiko ekstrim (tail-risk models), market crash, serta analisis distribusi kekayaan dan keuntungan trader luar biasa."*

### GEV — analisis nilai ekstrim
> *"Digunakan oleh pengelola dana kuantitatif untuk mengantisipasi kejadian Black Swan atau Flash Crash. Mengukur risiko ekstrim ekosistem pasar (Expected Shortfall / Tail VaR)."*

### Geometrik — analisis losing winning streak
> *"Dipakai untuk menganalisis Losing Streak atau Winning Streak (...): berapa peluang strategi mengalami kerugian 5 kali berturut-turut sebelum mendapatkan 1 transaksi untung."*

### Beta — Bayesian inference untuk win rate
> *"Dipakai dalam Bayesian Inference untuk memperbarui estimasi win rate suatu algoritma trading secara real-time seiring bertambahnya sampel transaks."*

### Cauchy — stress testing ekstram
> *"Jika suatu strategi hancur saat diuji pada data berdistribusi Cauchy, berarti strategi tersebut sangat rentan terhadap anomali harga atau kecelakaan pasar masuk."*

---

## 5. Penggunaan untuk Sinyal Trading

### Normal — sinyal mean reversion
> *"Digunakan untuk menghitung nilai Z-Score dalam strategi Mean Reversion / Pairs Trading (mengukur sejauh mana harga menyimpang dari rata-ratanya sebelum kembali)."*

Z-Score berdasarkan distribusi normal membantu mengidentifikasi peluang beli/jual ketika harga jauh dari rata-rata.

### Binomial — pengujian statistik significance
> *"Dipakai untuk menguji hit rate suatu strategi. Jika strategi menghasilkan 55 kemenangan dari 100 trades dengan peluang asli 50%, distribusi binomial bisa membuktikan apakah itu murni karena keberuntungan atau punya edge."*

Ini penting untuk membedakan sinyal yang valid dari sekadar kebetulan.

### Exponential — model duration antar transaksi
> *"Memodelkan Duration Between Trades (durasi antartransaksi) dalam pemutaran eksekusi pasar High-Frequency Trading (HFT)."*

Distribusi ini membantu mengoptimalkan timing eksekusi HFT.

### Weibull — analisis ketahanan rezim pasar
> *"Menganalisis ketahanan rezim pasar (Market Regime)—misalnya, mengukur berapa lama sebuah tren bullish/bearish akan bertahan sebelum terjadi pembatalan (reversal)."*

Ini berguna untuk sinyal breakout atau reversal tren.

### Poisson — model kedatangan pesanan pasar
> *"Digunakan dalam pemodelan kedataran pesan pasar (trade arrivals), kegagalan pinjaman (loan defaults), serta loncatan harga (jumps) dalam model Merton's jump-diffusion."*

### Skew-Normal — model asymmetric returns
> *"Memodelkan Asymmetric Returns di mana probabilitas terjadi kerugian atau keuntungan tidak seimbang."*

Juga digunakan untuk memodelkan **Volatility Smile/Skew** dalam options trading.

### Beta — estimasi real-time win rate
> *"Memodelkan Recovery Rates (persentase dana yang bisa diselamatkan) ketika suatu perusahaan mengalami kebangkrutan/gagal bayar pinjaman."*

---

## 6. Ringkasan dan Filosofi Trading

Keseluruhan dokumen menekankan pentingnya memilih distribusi yang tepat untuk berbagai keperluan kuantitatif:

1. **Model harga aset** membutuhkan distribusi yang tidak memungkinkkan nilai negatif (seperti lognormal).
2. **Manajemen risiko** memerlukan distribusi dengan ekor gemuk (seperti Student-t, Pareto, Cauchy) untuk menangkap outlier ekstrem.
3. **Pemodelan sinyal** membutuhkan distribusi yang mencerminkan karakteristik psikologis dan statistik perilaku pasar.

> *"Jika kita salah mengasumsikan risiko menggunakan distribusi normal biasa, kita akan meremehkan risiko pasar yang ekstrim (fat tails)."*

Pemilihan distribusi yang tepat dapat meningkatkan akurasi model, mengurangi false signal, dan memperbaiki kelangsungan strategi trading dalam jangka panjang.

---

## 7. Referensi dan Sumber Pustaka

Dokumen sumber merujuk ke beberapa buku akademik penting:

1. **Hull, John C.** - *Options, Futures, and Other Derivatives*
2. **Shreve, Steven E.** - *Stochastic Calculus for Finance I & II*
3. **McNeil, Alexander J., Frey, Rüdiger, & Embrechts, Paul** - *Quantitative Risk Management: Concepts, Techniques, and Tools*
4. **Cont, Rama** - *Empirical Properties of Asset Returns: Stylized Facts and Statistical Issues*
5. **Embrechts, Paul, Klüppelberg, Claudia, & Mikosch, Thomas** - *Modelling Extremal Events for Insurance and Finance*
6. **Tsay, Ruey S.** - *Analysis of Financial Time Series*
7. **Bouchaud, Jean-Philippe, & Potters, Marc** - *Theory of Financial Risk and Derivative Pricing*
8. **Azzalini, Adelchi** - *The Skew-Normal and Related Families*
9. **Barndorff-Nielsen, Ole E.** - *Processes of Normal Inverse Gaussian Type*
10. **Meissner, Gunter** - *Correlation Risk Modeling and Management*
11. **Gentle, James E.** - *Random Number Generation and Monte Carlo Methods*

---

*Rangkuman ini disimpan untuk tujuan dokumentasi dan riset pengembangan strategi kuantitatif pada repo Quant-Nanggroe-AI.*

---

## 8. Strategi Trading Berbasis Distribusi Probabilitas (Implementasi)

Berdasarkan distribusi probabilitas yang dibahas di atas, berikut tiga strategi
kuantitatif yang dapat diterapkan pada pasar kripto/BTC:

### Strategi 1: Mean Reversion (Normal Distribution)

**Distribusi:** Normal/Gaussian — ``dokumen §5: "Digunakan untuk menghitung nilai Z-Score dalam strategi Mean Reversion / Pairs Trading"``

**Parameter kunci:**
- `lookback=5` (rolling window for mean/std of price)
- `entry_z=0.3` (z-score magnitude to trigger entry)
- `exit_z=0.1` (z-score magnitude at which to exit)
- `confidence_level=0.95` (Normal distribution confidence → conf_z=1.645)
- `stop_loss_pct=2.0%`
- `take_profit_pct=3.0%`

**Sinyal BUY/SELL/HOLD:**
- **BUY** ketika z-score < -entry_z (harga jauh di bawah mean → revert up)
- **SELL** ketika z-score > +entry_z (harga jauh di atas mean → revert down)
- **EXIT** ketika |z-score| < exit_z (mean reversion selesai)

**Position sizing:** Fixed fractional — ukuran posisi proporsional dengan confidence
(min 0.5, max 1.0). Confidence dihitung dari magnitudo z-score relatif thresold.

**Stop loss / Take profit:** Berdasarkan persentase dari entry price:
- SL = entry_price * (1 ± stop_loss_pct/100)
- TP = entry_price * (1 ± take_profit_pct/100)

**Quantile-based exit:** Exit ketika z-score kembali ke dalam range normal
(|z| < exit_z = 0.1), yang setara dengan kembalinya harga ke dalam
10th percentile of rolling distribution.

### Strategi 2: Momentum Breakout (Lognormal Volume Distribution)

**Distribusi:** Lognormal — ``dokumen §3: "Jika return logaritmik harga aset berdistribusi normal, maka harga aset itu sendiri berdistribusi lognormal"``

**Parameter kunci:**
- `volume_lookback=20` (window for log-volume mean/std)
- `volume_quantile=0.90` (90th percentile threshold for volume surge)
- `price_breakout_threshold=0.02` (2% price breakout from recent high/low)

**Sinyal:**
- **BUY** ketika volume > 90th percentile AND harga breakout di atas resistance
- **SELL** ketika volume > 90th percentile AND harga breakout di bawah support
- **HOLD** pada semua kondisi lain

**Position sizing:** Berdasarkan konfirmsi volume — semakin besar volume spike
dibandingkan 90th percentile, semakin besar posisi.

### Strategi 3: Risk-Parity Volatility Scaling (Student-t)

**Distribusi:** Student-t — ``dokumen §4: "Sangat populer dalam manajemen risiko kuantitatif (VaR). Return ekuitas harian biasanya paling pas dicocokkan dengan ν antara 3 sampai 6"``

**Parameter kunci:**
- `vol_lookback=30` (rolling window for volatility)
- `nu=3.5` (Student-t degrees of freedom, fitted from BTC returns)
- `risk_budget=0.01` (1% risk per trade)

**Sinyal:** Gunakan Student-t quantiles untuk VaR calculation:
- VaR = μ + σ * t_ppf(α, ν) untuk tail risk
- Position size = risk_budget / VaR (inverse-volatility scaling)

**Position sizing:** Volatility-parity — posisi lebih kecil saat volatilitas tinggi,
lebih besar saat volatilitas rendah. Student-t tail adjustment memungkinkan
posisi lebih konservatif pada ekor berat.

---

### Implementasi yang Dipilih: Strategi 1 (Normal z-score Mean Reversion)

Strategi yang diimplementasikan di `quant_nanggroe/engine/strategies/probability_distribution_strategy.py`
menggunakan **Normal distribution z-score mean reversion** karena:
1. Secara eksplisit disebutkan dalam dokumen untuk strategi mean reversion
2. CCI (Commodity Channel Index) yang sudah ter-validasi sebelumnya adalah
   oscillator terstandarisasi yang serupa (z-score of typical price)
3. Hasil paper trade menunjukkan gate lulus: PF=1.3202, 257 trades, WR=0.541

### Hasil Paper Trade (BTC-USD 1d, Valetax costs)

| Metric | Value | Gate |
|--------|-------|------|
| Net Profit Factor | 1.3202 | >= 1.30 |
| OOS Trades | 257 | >= 200 |
| Win Rate | 0.541 | — |
| Net P&L | $65,988.28 | — |
| Basis | net | net |

**Verdict: GATE_PASSED** — Strategy registered in `trading_permission.json`.



<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
