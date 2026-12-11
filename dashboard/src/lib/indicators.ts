// ponytail: pure USD math ported from E:\tv-indicators (ema 9/21, rsi 14,
// supertrend factor 3, bb 20/2.0). Short input -> null, never zero.

export type CandleOHLC = { open: number; high: number; low: number; close: number };

const allFinite = (v: number[]) => v.every(Number.isFinite);

export function ema(values: number[], period: number): number[] | null {
  const n = values.length;
  if (period < 1 || n < period || !allFinite(values)) return null;
  let e = 0;
  for (let i = 0; i < period; i++) e += values[i];
  e /= period;
  const out: number[] = [e];
  const k = 2 / (period + 1);
  for (let i = period; i < n; i++) {
    e = e + k * (values[i] - e);
    out.push(e);
  }
  return out;
}

// Wilder smoothing; a flat run (zero gain AND zero loss) is mathematically
// undefined RSI, not 100 — it surfaces as null for that bar, never as a number.
export function rsi(values: number[], period = 14): (number | null)[] | null {
  const n = values.length;
  if (period < 1 || n <= period || !allFinite(values)) return null;
  let gain = 0;
  let loss = 0;
  for (let i = 1; i <= period; i++) {
    const d = values[i] - values[i - 1];
    if (d >= 0) gain += d;
    else loss -= d;
  }
  gain /= period;
  loss /= period;
  const out: (number | null)[] = [];
  const push = () => {
    if (gain === 0 && loss === 0) {
      out.push(null);
      return;
    }
    const rs = loss === 0 ? Infinity : gain / loss;
    out.push(rs === Infinity ? 100 : 100 - 100 / (1 + rs));
  };
  push();
  for (let i = period + 1; i < n; i++) {
    const d = values[i] - values[i - 1];
    gain = (gain * (period - 1) + Math.max(d, 0)) / period;
    loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
    push();
  }
  return out;
}

// First-bar TR is high-low by convention; subsequent use the classic max of
// range vs gap-open. First ATR = SMA of the first `period` TRs, then Wilder.
export function atr(candles: CandleOHLC[], period = 14): number[] | null {
  const n = candles.length;
  if (period < 1 || n < period) return null;
  const h = candles.map((c) => c.high);
  const l = candles.map((c) => c.low);
  const cl = candles.map((c) => c.close);
  if (![...h, ...l, ...cl].every(Number.isFinite)) return null;
  const trs: number[] = [h[0] - l[0]];
  for (let i = 1; i < n; i++) {
    trs.push(Math.max(h[i] - l[i], Math.abs(h[i] - cl[i - 1]), Math.abs(l[i] - cl[i - 1])));
  }
  let a = 0;
  for (let i = 0; i < period; i++) a += trs[i];
  a /= period;
  const out: number[] = [a];
  for (let i = period; i < n; i++) {
    a = (a * (period - 1) + trs[i]) / period;
    out.push(a);
  }
  return out;
}

export type TrendPoint = { value: number; direction: 1 | -1 };

// TV supertrend semantics: final bands clamp, direction flips on close
// crossing the opposite band. First ATR-aligned candle initialises trend=1
// off the lower band.
export function supertrend(
  candles: CandleOHLC[],
  factor = 3,
  atrPeriod = 14,
): TrendPoint[] | null {
  const as = atr(candles, atrPeriod);
  if (!as) return null;
  const base = atrPeriod - 1;
  const hl2 = (c: CandleOHLC) => (c.high + c.low) / 2;
  const first = candles[base];
  const u0 = hl2(first) + factor * as[0];
  const l0 = hl2(first) - factor * as[0];
  const out: TrendPoint[] = [{ value: l0, direction: 1 }];
  let dir: 1 | -1 = 1;
  let ub = u0;
  let lb = l0;
  for (let j = 1; j < as.length; j++) {
    const i = j + base;
    const c = candles[i];
    const u = hl2(c) + factor * as[j];
    const l = hl2(c) - factor * as[j];
    const prevClose = candles[i - 1].close;
    // Canonical Pine ta.supertrend, order is load-bearing: direction flips on
    // close crossing the PREVIOUS final band, then each basic band either
    // ratchets tighter (prevClose still on the band's favorable side) or
    // resets loose to the basic band. The pre-fix version had the two
    // branches inverted, which silently reset the trailing lower band on a
    // plain up-drift bar (1.4333 -> 1.2555 regression against the fixture).
    if (c.close > ub) dir = 1;
    else if (c.close < lb) dir = -1;
    ub = prevClose < ub ? Math.min(u, ub) : u;
    lb = prevClose > lb ? Math.max(l, lb) : l;
    out.push({ value: dir === 1 ? lb : ub, direction: dir });
  }
  return out;
}

export type BollingerBand = { middle: number; upper: number; lower: number; width: number };

// Population stdev, matching Pine ta.stdev.
export function bollingerBands(values: number[], period = 20, mult = 2): BollingerBand[] | null {
  const n = values.length;
  if (period < 2 || n < period || !allFinite(values)) return null;
  const out: BollingerBand[] = [];
  for (let i = period - 1; i < n; i++) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j++) sum += values[j];
    const m = sum / period;
    let sq = 0;
    for (let j = i - period + 1; j <= i; j++) sq += (values[j] - m) ** 2;
    const sd = Math.sqrt(sq / period);
    const b: BollingerBand = {
      middle: m,
      upper: m + mult * sd,
      lower: m - mult * sd,
      width: (2 * mult * sd) / m,
    };
    // A zero-price window makes width undefined; fail closed, don't emit NaN.
    if (!Number.isFinite(b.width)) return null;
    out.push(b);
  }
  return out;
}

const SQUEEZE_WINDOW = 50;

// Current band width ranked against the trailing window. Flat markets sit at
// rank 0 -> squeezed (correct: zero width is the tightest state there is).
export function isSqueezed(closes: number[], bb?: BollingerBand[] | null): boolean | null {
  const bands = bb ?? bollingerBands(closes);
  if (!bands || bands.length < SQUEEZE_WINDOW) return null;
  const widths = bands.map((b) => b.width);
  const cur = widths[widths.length - 1];
  const win = widths.slice(-SQUEEZE_WINDOW);
  let below = 0;
  for (const w of win) if (w < cur) below++;
  return below / SQUEEZE_WINDOW <= 0.3;
}

export const indicatorDescriptors = [
  { key: "ema", label: "EMA 21" },
  { key: "ema50", label: "EMA 50" },
  { key: "rsi", label: "RSI 14" },
  { key: "supertrend", label: "Supertrend" },
  { key: "squeeze", label: "Squeeze" },
  { key: "bbw", label: "BB Width" },
] as const;
