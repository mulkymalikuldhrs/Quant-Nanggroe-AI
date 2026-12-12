// UI appearance preferences: font scale + density. Plain module, no React —
// ThemeProvider calls applyAppearance() on mount so every page gets the
// stored values before first paint of content that matters.
// ponytail: "normal" font size writes no inline style so Tailwind's rem
// cascade stays the single source; compact/large scale everything for free
// because every text-*/spacing class is rem-based.

export const FONT_SIZE_KEY = "qna-font-size";
export const DENSITY_KEY = "qna-density";

export const FONT_SIZE_OPTIONS = [
  { id: "compact", label: "Compact", size: "14px" },
  { id: "normal", label: "Normal", size: null },
  { id: "large", label: "Large", size: "17px" },
] as const;

export type FontSizeId = (typeof FONT_SIZE_OPTIONS)[number]["id"];

export const DENSITY_OPTIONS = [
  { id: "comfortable", label: "Comfortable" },
  { id: "compact", label: "Compact" },
] as const;

export type DensityId = (typeof DENSITY_OPTIONS)[number]["id"];

export function storedFontSize(): FontSizeId {
  if (typeof window === "undefined") return "normal";
  try {
    const v = localStorage.getItem(FONT_SIZE_KEY);
    if (v === "compact" || v === "normal" || v === "large") return v;
  } catch {}
  return "normal";
}

export function storedDensity(): DensityId {
  if (typeof window === "undefined") return "comfortable";
  try {
    const v = localStorage.getItem(DENSITY_KEY);
    if (v === "compact") return "compact";
  } catch {}
  return "comfortable";
}

export function applyAppearance(): void {
  if (typeof window === "undefined") return;
  const root = document.documentElement;
  const opt = FONT_SIZE_OPTIONS.find((o) => o.id === storedFontSize());
  root.style.fontSize = opt?.size ?? "";
  root.classList.toggle("qna-dense", storedDensity() === "compact");
}

export function setFontSize(id: FontSizeId): void {
  try {
    localStorage.setItem(FONT_SIZE_KEY, id);
  } catch {}
  applyAppearance();
}

export function setDensity(id: DensityId): void {
  try {
    localStorage.setItem(DENSITY_KEY, id);
  } catch {}
  applyAppearance();
}
