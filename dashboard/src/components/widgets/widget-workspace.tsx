"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronUp, LayoutGrid, RotateCcw, RefreshCw, X } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  GRID_COLS,
  GRID_GAP,
  ROW_HEIGHT,
  defaultLayout,
  rectToPixels,
  type WidgetCategory,
  type WidgetDef,
  type WidgetLayout,
  type WidgetRect,
} from "./types";

const CATEGORY_LABEL: Record<WidgetCategory, string> = {
  info: "Information",
  action: "Controls",
  system: "System",
};

function overlaps(a: WidgetRect, b: WidgetRect) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

/**
 * Move one widget and push any collided widget downward. Only the moved
 * widget is authoritative; the others keep their x. A canvas where two
 * widgets can silently sit on top of each other makes a dropped panel look
 * lost, which is worse than an imperfect packing.
 */
function relocate(layout: WidgetLayout, id: string, x: number, y: number): WidgetLayout {
  const next: WidgetLayout = { ...layout, [id]: { ...layout[id], x, y } };
  const others = Object.keys(next).filter((k) => k !== id);
  for (let pass = 0; pass < 24; pass += 1) {
    let moved = false;
    for (const key of others) {
      const a = next[key];
      const b = next[id];
      if (overlaps(a, b)) {
        next[key] = { ...a, y: b.y + b.h };
        moved = true;
      }
    }
    if (!moved) break;
  }
  return next;
}

export interface WidgetWorkspaceProps {
  defs: WidgetDef[];
  renderWidget: (id: string) => React.ReactNode;
  /** Per-page key. Layout is scoped, so two workspaces cannot overwrite. */
  storageKey: string;
  onRefresh?: () => void;
  emptyHint?: string;
}

export function WidgetWorkspace({
  defs,
  renderWidget,
  storageKey,
  onRefresh,
  emptyHint,
}: WidgetWorkspaceProps) {
  const canvasRef = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState<WidgetLayout>(() => defaultLayout(defs));
  const [hidden, setHidden] = useState<string[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const [chooserOpen, setChooserOpen] = useState(false);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dragOverId, setDragOverId] = useState<string | null>(null);
  const [narrow, setNarrow] = useState(false);

  const defById = useMemo(() => new Map(defs.map((d) => [d.id, d])), [defs]);
  const visible = defs.filter((d) => !hidden.includes(d.id));

  // Restore only in the browser. Rendering a stored layout on the server would
  // produce markup that differs from the first client render.
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(storageKey);
      if (raw) {
        const parsed = JSON.parse(raw) as { layout?: WidgetLayout; hidden?: string[] };
        if (parsed.layout) {
          const merged = { ...defaultLayout(defs) };
          for (const def of defs) {
            const saved = parsed.layout[def.id];
            if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) {
              merged[def.id] = {
                x: Math.max(0, Math.min(GRID_COLS - Math.min(saved.w, GRID_COLS), saved.x)),
                y: Math.max(0, saved.y),
                w: Math.max(def.minW ?? 3, Math.min(saved.w, GRID_COLS)),
                h: Math.max(def.minH ?? 3, saved.h),
                collapsed: Boolean(saved.collapsed),
              };
            }
          }
          setLayout(merged);
        }
        if (Array.isArray(parsed.hidden)) {
          setHidden(parsed.hidden.filter((id) => defById.has(id)));
        }
      }
    } catch {
      // A corrupt layout is not a reason to refuse to render the workspace.
      // Falling back to the default is safe because it is generated, not
      // inherited, and it is immediately overwritten on the next change.
    }
    setHydrated(true);
    // defs/storageKey are stable per page; re-running would clobber a drag.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    try {
      window.localStorage.setItem(storageKey, JSON.stringify({ layout, hidden }));
    } catch {
      // Private-mode quota failures must not break the dashboard.
    }
  }, [layout, hidden, hydrated, storageKey]);

  useEffect(() => {
    // jsdom (the test environment) has no matchMedia. A missing media-query
    // API is not a rendering failure: desktop is the conservative default,
    // and the CSS media query still stacks widgets when the browser is narrow.
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(max-width: 767px)");
    const update = () => setNarrow(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const cellAt = useCallback((clientX: number, clientY: number, w: number) => {
    const el = canvasRef.current;
    if (!el) return { x: 0, y: 0 };
    const box = el.getBoundingClientRect();
    const colWidth = (box.width - (GRID_COLS - 1) * GRID_GAP) / GRID_COLS;
    const step = colWidth + GRID_GAP;
    const x = Math.max(0, Math.min(GRID_COLS - w, Math.round((clientX - box.left - 4) / step)));
    const y = Math.max(0, Math.round((clientY - box.top - 4) / (ROW_HEIGHT + GRID_GAP)));
    return { x, y };
  }, []);

  const startDrag = (event: React.DragEvent, id: string) => {
    event.dataTransfer.setData("text/x-qna-widget", id);
    event.dataTransfer.effectAllowed = "move";
    setDraggingId(id);
  };

  const onDrop = (event: React.DragEvent) => {
    event.preventDefault();
    const id = event.dataTransfer.getData("text/x-qna-widget") || draggingId;
    setDraggingId(null);
    setDragOverId(null);
    if (!id || !layout[id]) return;
    const { x, y } = cellAt(event.clientX, event.clientY, layout[id].w);
    setLayout((prev) => relocate(prev, id, x, y));
  };

  const startResize = (event: React.PointerEvent, id: string) => {
    event.preventDefault();
    event.stopPropagation();
    const el = canvasRef.current;
    if (!el) return;
    const box = el.getBoundingClientRect();
    const colWidth = (box.width - (GRID_COLS - 1) * GRID_GAP) / GRID_COLS;
    const startX = event.clientX;
    const startY = event.clientY;
    const start = layout[id];
    const minW = defById.get(id)?.minW ?? 3;
    const minH = defById.get(id)?.minH ?? 3;

    const onMove = (move: PointerEvent) => {
      const dw = Math.round((move.clientX - startX) / (colWidth + GRID_GAP));
      const dh = Math.round((move.clientY - startY) / (ROW_HEIGHT + GRID_GAP));
      setLayout((prev) => ({
        ...prev,
        [id]: {
          ...prev[id],
          w: Math.max(minW, Math.min(GRID_COLS - start.x, start.w + dw)),
          h: Math.max(minH, start.h + dh),
        },
      }));
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  const toggleCollapse = (id: string) => {
    setLayout((prev) => ({ ...prev, [id]: { ...prev[id], collapsed: !prev[id]?.collapsed } }));
  };

  const hide = (id: string) => setHidden((prev) => [...prev, id]);
  const show = (id: string) => setHidden((prev) => prev.filter((h) => h !== id));
  const reset = () => {
    setLayout(defaultLayout(defs));
    setHidden([]);
  };

  const canvasHeight = useMemo(() => {
    const bottom = Math.max(
      ...visible.map((def) => {
        const r = layout[def.id];
        return r ? (r.y + (r.collapsed ? 1 : r.h)) * (ROW_HEIGHT + GRID_GAP) : 0;
      }),
      0,
    );
    return Math.max(bottom + 8, 160);
  }, [visible, layout]);

  const body = narrow ? (
    <div className="space-y-2">
      {visible.map((def) => {
        const rect = layout[def.id] ?? { x: 0, y: 0, w: 12, h: def.h };
        return (
          <div key={def.id} className="tw-widget" style={{ position: "relative" }}>
            <WidgetChrome
              def={def}
              collapsed={Boolean(rect.collapsed)}
              onCollapse={() => toggleCollapse(def.id)}
              onHide={() => hide(def.id)}
              dragHandleProps={{}}
            />
            <div className="tw-widget-body">{renderWidget(def.id)}</div>
          </div>
        );
      })}
    </div>
  ) : (
    <div
      ref={canvasRef}
      className="tw-workspace"
      style={{ height: canvasHeight }}
      onDragOver={(event) => {
        if (draggingId) event.preventDefault();
      }}
      onDrop={onDrop}
    >
      {visible.map((def) => {
        const rect = layout[def.id] ?? { x: 0, y: 0, w: def.w, h: def.h };
        const px = rectToPixels(rect);
        const isDragging = draggingId === def.id;
        return (
          <div
            key={def.id}
            className={cn(
              "tw-widget",
              rect.collapsed && "collapsed",
              isDragging && "is-dragging",
              dragOverId === def.id && "is-drag-over",
            )}
            style={{ left: px.left, top: px.top, width: px.width, height: px.height }}
            onDragEnter={() => setDragOverId(def.id)}
            onDragLeave={() => setDragOverId((prev) => (prev === def.id ? null : prev))}
          >
            <WidgetChrome
              def={def}
              collapsed={Boolean(rect.collapsed)}
              onCollapse={() => toggleCollapse(def.id)}
              onHide={() => hide(def.id)}
              dragHandleProps={{
                draggable: true,
                onDragStart: (event: React.DragEvent) => startDrag(event, def.id),
                onDragEnd: () => {
                  setDraggingId(null);
                  setDragOverId(null);
                },
              }}
            />
            {!rect.collapsed && <div className="tw-widget-body">{renderWidget(def.id)}</div>}
            {!rect.collapsed && (
              <span
                className="tw-resize-handle"
                role="separator"
                aria-label={`Resize ${def.title}`}
                onPointerDown={(event) => startResize(event, def.id)}
              />
            )}
          </div>
        );
      })}
      {chooserOpen && (
        <div className="tw-chooser" role="group" aria-label="Widget chooser">
          <div className="tw-chooser-head">Widgets</div>
          {(Object.keys(CATEGORY_LABEL) as WidgetCategory[]).map((category) => {
            const items = defs.filter((d) => d.category === category);
            if (items.length === 0) return null;
            return (
              <div key={category}>
                <div className="tw-chooser-head">{CATEGORY_LABEL[category]}</div>
                {items.map((def) => {
                  const hiddenNow = hidden.includes(def.id);
                  return (
                    <button
                      key={def.id}
                      type="button"
                      className="tw-chooser-item"
                      aria-pressed={!hiddenNow}
                      onClick={() => (hiddenNow ? show(def.id) : hide(def.id))}
                    >
                      <span className={cn("tw-chooser-dot", def.category)} aria-hidden="true" />
                      <span className="truncate">{def.title}</span>
                      <span className="ml-auto font-mono text-[9px] text-white/30">
                        {hiddenNow ? "off" : "on"}
                      </span>
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );

  return (
    <div className="relative">
      <div className="tw-toolbar">
        <button
          type="button"
          className="tw-tool"
          aria-expanded={chooserOpen}
          aria-pressed={chooserOpen}
          onClick={() => setChooserOpen((v) => !v)}
        >
          <LayoutGrid className="w-3 h-3" aria-hidden="true" />
          Widgets
        </button>
        {onRefresh && (
          <button type="button" className="tw-tool" onClick={onRefresh}>
            <RefreshCw className="w-3 h-3" aria-hidden="true" />
            Refresh
          </button>
        )}
        <button type="button" className="tw-tool" onClick={reset}>
          <RotateCcw className="w-3 h-3" aria-hidden="true" />
          Reset layout
        </button>
        <span className="font-mono text-[9px] text-white/25 ml-auto">
          Drag a header to move · drag the corner to resize · layout saved in this browser
        </span>
      </div>
      {visible.length === 0 ? (
        <div className="tw-workspace flex items-center justify-center p-8">
          <div className="text-center space-y-2">
            <p className="text-xs text-white/50">{emptyHint ?? "Every widget is hidden."}</p>
            <button type="button" className="tw-tool" onClick={() => setChooserOpen(true)}>
              Choose widgets
            </button>
          </div>
        </div>
      ) : (
        body
      )}
    </div>
  );
}

function WidgetChrome({
  def,
  collapsed,
  onCollapse,
  onHide,
  dragHandleProps,
}: {
  def: WidgetDef;
  collapsed: boolean;
  onCollapse: () => void;
  onHide: () => void;
  dragHandleProps: React.HTMLAttributes<HTMLDivElement> & { draggable?: boolean };
}) {
  return (
    <div className="tw-widget-header" {...dragHandleProps}>
      <span className="tw-widget-title">{def.title}</span>
      <span className="tw-widget-actions">
        <button
          type="button"
          className="tw-widget-action"
          onClick={onCollapse}
          aria-label={collapsed ? `Expand ${def.title}` : `Collapse ${def.title}`}
          aria-expanded={!collapsed}
        >
          {collapsed ? <ChevronDown className="w-3 h-3" /> : <ChevronUp className="w-3 h-3" />}
        </button>
        <button
          type="button"
          className="tw-widget-action"
          onClick={onHide}
          aria-label={`Hide ${def.title}`}
        >
          <X className="w-3 h-3" />
        </button>
      </span>
    </div>
  );
}
