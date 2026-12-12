import { describe, expect, it } from "vitest";
import {
  normalizeCandle,
  normalizeCandles,
  NormalizedCandle,
  ExchangeCandlePayload,
} from "../candles";

const validPayload: ExchangeCandlePayload = {
  timestamp: 1700000000000,
  open: "100.5",
  high: "101.0",
  low: "99.0",
  close: "100.0",
  volume: "1000",
};

describe("normalizeCandle", () => {
  it("normalizes string numbers to finite numbers", () => {
    const result = normalizeCandle(validPayload);
    expect(result.time).toBe(1700000000000);
    expect(result.open).toBe(100.5);
    expect(result.high).toBe(101.0);
    expect(result.low).toBe(99.0);
    expect(result.close).toBe(100.0);
    expect(result.volume).toBe(1000);
  });

  it("accepts numeric inputs directly", () => {
    const payload: ExchangeCandlePayload = {
      timestamp: 1700000000000,
      open: 100.5,
      high: 101.0,
      low: 99.0,
      close: 100.0,
      volume: 1000,
    };
    const result = normalizeCandle(payload);
    expect(result.open).toBe(100.5);
  });

  it("rejects NaN timestamp", () => {
    const payload = { ...validPayload, timestamp: NaN };
    expect(() => normalizeCandle(payload)).toThrow("Non-finite value for timestamp");
  });

  it("rejects Infinity open", () => {
    const payload = { ...validPayload, open: Infinity };
    expect(() => normalizeCandle(payload)).toThrow("Non-finite value for open");
  });

  it("rejects NaN in any field", () => {
    const payload = { ...validPayload, high: NaN };
    expect(() => normalizeCandle(payload)).toThrow("Non-finite value for high");
  });

  it("rejects invalid string that parses to NaN", () => {
    const payload = { ...validPayload, low: "not-a-number" };
    expect(() => normalizeCandle(payload)).toThrow("Non-finite value for low");
  });

  it("validates OHLC relationship - high >= low", () => {
    const payload = { ...validPayload, high: 98, low: 100 };
    expect(() => normalizeCandle(payload)).toThrow("High (98) < Low (100)");
  });

  it("validates open within [low, high]", () => {
    const payload = { ...validPayload, open: 102 };
    expect(() => normalizeCandle(payload)).toThrow("Open (102) outside");
  });

  it("validates close within [low, high]", () => {
    const payload = { ...validPayload, close: 98 };
    expect(() => normalizeCandle(payload)).toThrow("Close (98) outside");
  });
});

describe("normalizeCandles", () => {
  it("normalizes array of valid payloads", () => {
    const payloads: ExchangeCandlePayload[] = [
      { ...validPayload, timestamp: 1000 },
      { ...validPayload, timestamp: 2000, open: "101", close: "101" },
    ];
    const result = normalizeCandles(payloads);
    expect(result).toHaveLength(2);
    expect(result[0].time).toBe(1000);
    expect(result[1].time).toBe(2000);
  });

  it("returns empty array for empty input", () => {
    expect(normalizeCandles([])).toEqual([]);
  });

  it("rejects out-of-order timestamps", () => {
    const payloads: ExchangeCandlePayload[] = [
      { ...validPayload, timestamp: 2000 },
      { ...validPayload, timestamp: 1000 },
    ];
    expect(() => normalizeCandles(payloads)).toThrow("Out-of-order or duplicate timestamp");
  });

  it("rejects duplicate timestamps", () => {
    const payloads: ExchangeCandlePayload[] = [
      { ...validPayload, timestamp: 1000 },
      { ...validPayload, timestamp: 1000 },
    ];
    expect(() => normalizeCandles(payloads)).toThrow("Out-of-order or duplicate timestamp");
  });

  it("rejects if any candle has non-finite values", () => {
    const payloads: ExchangeCandlePayload[] = [
      validPayload,
      { ...validPayload, timestamp: 2000, open: NaN },
    ];
    expect(() => normalizeCandles(payloads)).toThrow("Non-finite value for open");
  });
});