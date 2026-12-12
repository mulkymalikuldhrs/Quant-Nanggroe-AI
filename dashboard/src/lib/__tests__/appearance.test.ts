// @vitest-environment jsdom
// Global env is "node"; this module targets document.documentElement, so it
// needs a DOM (convention: first-line pragma, see sidebar-render.test.tsx).

import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  DENSITY_KEY,
  FONT_SIZE_KEY,
  applyAppearance,
  setDensity,
  setFontSize,
  storedDensity,
  storedFontSize,
} from "../appearance";

// This jsdom recipe is installed bare (no setup file) and does not provide
// localStorage; the module stores its try/catch around every access, so a
// minimal stub is enough. vi.stubGlobal is torn down automatically.
const backing = new Map<string, string>();
vi.stubGlobal("localStorage", {
  getItem: (k: string) => backing.get(k) ?? null,
  setItem: (k: string, v: string) => backing.set(k, v),
  removeItem: (k: string) => backing.delete(k),
});

describe("appearance prefs", () => {
  beforeEach(() => {
    backing.clear();
    applyAppearance();
  });

  it("defaults when nothing is stored", () => {
    expect(storedFontSize()).toBe("normal");
    expect(storedDensity()).toBe("comfortable");
    expect(document.documentElement.style.fontSize).toBe("");
    expect(document.documentElement.classList.contains("qna-dense")).toBe(false);
  });

  it("ignores a corrupted stored font-size value", () => {
    localStorage.setItem(FONT_SIZE_KEY, "gigantic");
    expect(storedFontSize()).toBe("normal");
  });

  it("setFontSize persists and updates the root font size", () => {
    setFontSize("large");
    expect(localStorage.getItem(FONT_SIZE_KEY)).toBe("large");
    expect(storedFontSize()).toBe("large");
    expect(document.documentElement.style.fontSize).toBe("17px");

    setFontSize("normal");
    expect(document.documentElement.style.fontSize).toBe("");
  });

  it("setDensity toggles the dense class", () => {
    setDensity("compact");
    expect(localStorage.getItem(DENSITY_KEY)).toBe("compact");
    expect(storedDensity()).toBe("compact");
    expect(document.documentElement.classList.contains("qna-dense")).toBe(true);

    setDensity("comfortable");
    expect(document.documentElement.classList.contains("qna-dense")).toBe(false);
  });
});
