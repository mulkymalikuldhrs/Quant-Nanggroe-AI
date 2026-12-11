/**
 * Widget workspace types.
 *
 * The grid is a fixed 12-column / 28px-row canvas. A widget stores an
 * integer cell rectangle, not pixels, so a layout survives a window resize
 * and a different DPI unchanged. Nothing here is visual; the chrome lives in
 * globals.css under `.tw-*`.
 */

export type WidgetCategory = "info" | "action" | "system";

export interface WidgetDef {
  id: string;
  /** Shown in the chrome and the chooser. Sentence case, no decoration. */
  title: string;
  category: WidgetCategory;
  /** Default rectangle, in grid cells. */
  w: number;
  h: number;
  minW?: number;
  minH?: number;
}

export interface WidgetRect {
  x: number;
  y: number;
  w: number;
  h: number;
  collapsed?: boolean;
}

export type WidgetLayout = Record<string, WidgetRect>;

export const GRID_COLS = 12;
export const ROW_HEIGHT = 28;
export const GRID_GAP = 6;

/** Pixel rectangle for one widget, matching the CSS box model exactly. */
export function rectToPixels(rect: WidgetRect) {
  const colWidth = `(100% - ${GRID_COLS - 1} * ${GRID_GAP}px) / ${GRID_COLS}`;
  return {
    left: `calc((${colWidth}) * ${rect.x} + ${rect.x * GRID_GAP}px)`,
    top: rect.y * (ROW_HEIGHT + GRID_GAP),
    width: `calc((${colWidth}) * ${rect.w} + ${(rect.w - 1) * GRID_GAP}px)`,
    height: rect.h * (ROW_HEIGHT + GRID_GAP) - GRID_GAP,
  };
}

/** Stack widgets two per row, in definition order, with no overlap. */
export function defaultLayout(defs: WidgetDef[]): WidgetLayout {
  const layout: WidgetLayout = {};
  let y = 0;
  let column = 0;
  for (const def of defs) {
    const w = Math.min(Math.max(def.w, 3), GRID_COLS);
    if (w === GRID_COLS || column + w > GRID_COLS) {
      if (column > 0) {
        y += Math.max(...defs
          .filter((d) => layout[d.id] && layout[d.id].y < y + ROW_HEIGHT)
          .map((d) => layout[d.id].h), 0);
        column = 0;
      }
    }
    layout[def.id] = { x: column, y, w, h: def.h };
    column += w;
    if (column >= GRID_COLS) {
      y += def.h;
      column = 0;
    }
  }
  return layout;
}
