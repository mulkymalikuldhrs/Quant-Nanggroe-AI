import { describe, expect, it } from "vitest";
import {
  atr,
  bollingerBands,
  ema,
  indicatorDescriptors,
  isSqueezed,
  rsi,
  supertrend,
} from "../indicators";

const C = (o: number, h: number, l: number, c: number) => ({ open: o, high: h, low: l, close: c });

describe("ema", () => {
  it("SMA seeding then k=2/(p+1), output starts at bar[period-1]", () => {
    // (1+2+3)/3 = 2 seed; e4 = 2 + 0.5*(4-2) = 3; e5 = 3 + 0.5*(5-3) = 4
    expect(ema([1, 2, 3, 4, 5], 3)).toEqual([2, 3, 4]);
  });

  it("too short -> null", () => {
    expect(ema([1, 2], 3)).toBeNull();
  });

  it("non-finite input -> null, never NaN", () => {
    expect(ema([1, NaN, 3], 3)).toBeNull();
    expect(ema([1, Infinity, 3], 3)).toBeNull();
  });
});

describe("rsi", () => {
  it("Wilder smoothing, hand-computed period=2", () => {
    const out = rsi([10, 12, 11, 13], 2);
    expect(out).toHaveLength(2);
    // diffs +2,-1,+2; avgGain=1 avgLoss=0.5 -> RS=2 -> 100-100/3
    expect(out![0]).toBeCloseTo(66.666667, 6);
    // Wilder step: gain=1.5 loss=0.25 -> RS=6 -> 100-100/7
    expect(out![1]).toBeCloseTo(85.714286, 6);
  });

  it("all-exact-first-window up move is 100, not NaN", () => {
    const out = rsi([1, 2, 3, 4], 2);
    expect(out![0]).toBe(100);
  });

  it("flat run between moves -> null for that bar, series survives", () => {
    const out = rsi([5, 5, 5, 5, 6, 6, 6], 3);
    expect(out).not.toBeNull();
    expect(out![0]).toBeNull(); // first window all flat
    expect(typeof out![1]).toBe("number");
  });

  it("too short -> null", () => {
    expect(rsi([10, 11], 14)).toBeNull();
  });

  it("non-finite -> null", () => {
    expect(rsi([10, NaN, 11, 12], 2)).toBeNull();
  });
});

describe("atr", () => {
  const candles = [C(1, 2, 1, 1.5), C(2, 3, 1.5, 2.5), C(2.5, 2.8, 2, 2.4)];
  it("SMA seed then Wilder smoothing, hand-computed", () => {
    // trs: 1 (h-l), 1.5 (gap rule), 0.8; first=avg(1,1.5)=1.25, then wilder (1.25+0.8)/2
    expect(atr(candles, 2)).toEqual([1.25, 1.025]);
  });

  it("too short -> null", () => {
    expect(atr(candles.slice(0, 1), 14)).toBeNull();
  });

  it("non-finite OHLC -> null", () => {
    expect(atr([{ open: 1, high: NaN, low: 0.5, close: 1 }], 1)).toBeNull();
  });
});

describe("supertrend", () => {
  // Hand-computed with factor=1, atrPeriod=3:
  // trs: 2,3,1,2,1 -> atr series from bar2: 2, 2, 5/3, 13/9
  // bar2: hl2=3 -> u=5 l=1, init trend up, st=1
  // bar3: atr 2 -> u=5 l=1; prev close 3>1 so lb stays 1; close 3.5 inside -> st=1
  // bar4: atr 5/3 -> u=4.7667 l=1.4333; lb->1.4333; close 3 -> st=1.4333
  // bar5: atr 13/9 -> u=4.1444 l=1.2556; lb stays 1.4333 (no reset); st=1.4333
  const candles = [C(2, 3, 1, 2), C(2, 5, 2, 3), C(2.5, 3.5, 2.5, 3), C(3, 4, 2, 3.5), C(3.5, 3.6, 2.6, 3), C(3, 3.2, 2.2, 2.5)];
  it("all-up drift keeps direction=1 on the lower band", () => {
    const out = supertrend(candles, 1, 3);
    expect(out).toHaveLength(4);
    expect(out!.every((p) => p.direction === 1)).toBe(true);
    expect(out![0].value).toBeCloseTo(1, 6);
    expect(out![1].value).toBeCloseTo(1, 6);
    expect(out![2].value).toBeCloseTo(1.433333, 6);
    expect(out![3].value).toBeCloseTo(1.433333, 6);
  });

  it("hard breakdown flips direction", () => {
      // last candle collapses far below the lower band -> direction -1
    // canonical Pine value: ub_final = min(hl2+atr, ub_prev) with the flip
    // bar's own ATR (TR=h-l=3.1 for low 0.1), NOT the fixture's earlier
    // 3.894444, which mixed low=0.3 hl2 (1.75) with low=0.1 TR (3.1).
    const flipped = [...candles.slice(0, 5), C(3, 3.2, 0.1, 0.2)];
    const out = supertrend(flipped, 1, 3);
    const last = out![out!.length - 1];
    expect(last.direction).toBe(-1);
    expect(last.value).toBeCloseTo(3.794444, 6);
  });

  it("fewer bars than atrPeriod -> null", () => {
    expect(supertrend(candles.slice(0, 4), 3, 14)).toBeNull();
  });
});

describe("bollingerBands", () => {
  it("population stdev, hand-computed on [1,2,3] p=3 mult=2", () => {
    const out = bollingerBands([1, 2, 3], 3, 2);
    expect(out).toHaveLength(1);
    const b = out![0];
    expect(b.middle).toBe(2);
    expect(b.upper).toBeCloseTo(3.632993, 6); // 2 + 2*sqrt(2/3)
    expect(b.lower).toBeCloseTo(0.367007, 6);
    expect(b.width).toBeCloseTo(1.632993, 6); // (upper-lower)/mid
  });

  it("too short -> null", () => {
    expect(bollingerBands([1, 2, 3], 20, 2)).toBeNull();
  });

  it("non-finite -> null", () => {
    expect(bollingerBands([1, 2, NaN, 4], 3, 2)).toBeNull();
  });
});

describe("isSqueezed", () => {
  // Wide regime for 60 bars, then 10 flat bars -> current width 0, rank ~0 -> squeezed.
  const squeezedCloses = Array.from({ length: 70 }, (_, i) => (i >= 60 ? 30 : i % 2 ? 30 : 10));
  // Flat regime, then wild tail -> current width ranks near the top -> not squeezed.
  const expandedCloses = Array.from({ length: 70 }, (_, i) =>
    i >= 60 ? (i % 2 ? 30 : 10) : 30,
  );

  it("current width at the bottom of the rolling window -> true", () => {
    expect(isSqueezed(squeezedCloses)).toBe(true);
  });

  it("current width near the top of the rolling window -> false", () => {
    expect(isSqueezed(expandedCloses)).toBe(false);
  });

  it("too short to rank -> null", () => {
    expect(isSqueezed(Array.from({ length: 30 }, () => 5))).toBeNull();
  });

  it("accepts precomputed bands", () => {
    const bands = bollingerBands(squeezedCloses);
    expect(isSqueezed(squeezedCloses, bands)).toBe(true);
  });
});

describe("indicatorDescriptors", () => {
  it("covers the six chips the bar renders", () => {
    const keys = indicatorDescriptors.map((d) => d.key);
    expect(keys).toEqual(["ema", "ema50", "rsi", "supertrend", "squeeze", "bbw"]);
  });
});
