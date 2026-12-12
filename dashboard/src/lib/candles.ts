/**
 * Independent implementation of candle normalization logic.
 * Based on published algorithm descriptions from astra-quant-agent (AGPL-3.0).
 * No source code copied; only mathematical definitions reimplemented.
 */

export type NormalizedCandle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type ExchangeCandlePayload = {
  timestamp: number | string;
  open: number | string;
  high: number | string;
  low: number | string;
  close: number | string;
  volume: number | string;
  [key: string]: unknown;
};

/**
 * Normalizes a single exchange candle payload into a typed array.
 * Rejects non-finite values and out-of-order timestamps.
 */
export function normalizeCandle(payload: ExchangeCandlePayload): NormalizedCandle {
  const time = toFiniteNumber(payload.timestamp, "timestamp");
  const open = toFiniteNumber(payload.open, "open");
  const high = toFiniteNumber(payload.high, "high");
  const low = toFiniteNumber(payload.low, "low");
  const close = toFiniteNumber(payload.close, "close");
  const volume = toFiniteNumber(payload.volume, "volume");

  validateOHLC(open, high, low, close);

  return { time, open, high, low, close, volume };
}

/**
 * Normalizes an array of exchange candle payloads.
 * Rejects non-finite values, out-of-order timestamps, and duplicate timestamps.
 */
export function normalizeCandles(payloads: ExchangeCandlePayload[]): NormalizedCandle[] {
  if (payloads.length === 0) {
    return [];
  }

  const normalized: NormalizedCandle[] = [];
  let prevTime: number | null = null;

  for (const payload of payloads) {
    const candle = normalizeCandle(payload);

    if (prevTime !== null && candle.time <= prevTime) {
      throw new Error(
        `Out-of-order or duplicate timestamp: ${candle.time} <= ${prevTime}`
      );
    }

    normalized.push(candle);
    prevTime = candle.time;
  }

  return normalized;
}

function toFiniteNumber(value: number | string, field: string): number {
  const num = typeof value === "string" ? parseFloat(value) : value;

  if (!Number.isFinite(num)) {
    throw new Error(`Non-finite value for ${field}: ${value}`);
  }

  return num;
}

function validateOHLC(open: number, high: number, low: number, close: number): void {
  if (high < low) {
    throw new Error(`High (${high}) < Low (${low})`);
  }
  if (open < low || open > high) {
    throw new Error(`Open (${open}) outside [Low=${low}, High=${high}]`);
  }
  if (close < low || close > high) {
    throw new Error(`Close (${close}) outside [Low=${low}, High=${high}]`);
  }
}

/**
 * Fetches and normalizes candles from an exchange endpoint.
 * Pure function - no side effects, no network calls.
 * The actual fetch should be done by the caller.
 */
export async function fetchAndNormalizeCandles(
  fetchFn: () => Promise<ExchangeCandlePayload[]>
): Promise<NormalizedCandle[]> {
  const payloads = await fetchFn();
  return normalizeCandles(payloads);
}