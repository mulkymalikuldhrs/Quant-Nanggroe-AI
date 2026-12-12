"use client";

import { cn } from "@/lib/utils";
import { ChevronUp, ChevronDown, ChevronsUpDown } from "lucide-react";
import { useMemo, useState } from "react";

interface Column<T> {
  key: string;
  label?: string;
  header?: string;
  sortable?: boolean;
  align?: "left" | "right" | "center";
  render: (row: T) => React.ReactNode;
  width?: string;
  // F34: `sortable` without a value accessor cannot order anything — the only
  // thing the table had was `render`, a ReactNode. Callers that want real
  // sorting supply the underlying field here; absent it we sort on the
  // key of the row object, which is the only other thing we can see.
  sortValue?: (row: T) => string | number | boolean | null | undefined;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  data: T[];
  keyExtractor?: (row: T) => string;
  className?: string;
  loading?: boolean;
  emptyMessage?: string;
  compact?: boolean;
  onRowClick?: (row: T) => void;
}

export function DataTable<T>({
  columns,
  data,
  keyExtractor,
  className,
  loading = false,
  emptyMessage = "No data",
  compact = false,
  onRowClick,
}: DataTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir(sortDir === "asc" ? "desc" : "asc");
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  // F34: handleSort used to set sortKey/sortDir and nothing else — rows came
  // from a bare `data.map`, so the arrow moved while the order never changed.
  // The sort indicator is only honest if the rows actually move, so derive
  // them here. A stable comparator with nulls last, so an unmeasured value
  // never sorts as 0 and masquerades as the smallest real reading.
  const sorted = useMemo(() => {
    if (sortKey == null) return data;
    const dir = sortDir === "asc" ? 1 : -1;
    const col = columns.find((c) => c.key === sortKey);
    if (!col) return data;
    const read = (row: T) =>
      col.sortValue
        ? col.sortValue(row)
        : (row as Record<string, unknown>)[col.key] as string | number | boolean | null | undefined;
    return data
      .map((row, i) => ({ row, i }))
      .sort((a, b) => {
        const av = read(a.row);
        const bv = read(b.row);
        const aNull = av == null;
        const bNull = bv == null;
        if (aNull && bNull) return a.i - b.i;
        if (aNull) return 1;
        if (bNull) return -1;
        let cmp: number;
        if (typeof av === "number" && typeof bv === "number") cmp = av - bv;
        else if (typeof av === "boolean" && typeof bv === "boolean") cmp = Number(av) - Number(bv);
        else cmp = String(av).localeCompare(String(bv), undefined, { numeric: true });
        return cmp !== 0 ? cmp * dir : a.i - b.i;
      })
      .map((x) => x.row);
  }, [data, columns, sortKey, sortDir]);

  if (loading) {
    return (
      <div className={cn("space-y-2", className)}>
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="flex gap-3">
            {columns.map((col, j) => (
              <div
                key={j}
                className="h-4 animate-shimmer rounded"
                style={{ width: col.width || "100%" }}
              />
            ))}
          </div>
        ))}
      </div>
    );
  }

  if (data.length === 0) {
    return (
      <div className={cn(
        "flex items-center justify-center py-8 text-xs text-white/20",
        className,
      )}>
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className={cn("overflow-x-auto", className)}>
      <table className="w-full">
        <thead>
          <tr className="border-b border-white/[0.06]">
            {columns.map((col) => (
              <th
                key={col.key}
                className={cn(
                  "text-[10px] font-medium text-white/20 uppercase tracking-[0.1em] pb-2",
                  col.align === "right" && "text-right",
                  col.align === "center" && "text-center",
                  col.sortable && "cursor-pointer hover:text-white/40 transition-colors",
                  compact ? "px-2" : "px-3",
                )}
                style={{ width: col.width }}
                onClick={() => col.sortable && handleSort(col.key)}
              >
                <span className="inline-flex items-center gap-1">
                  {col.label || col.header || col.key}
                  {col.sortable && (
                    sortKey === col.key
                      ? sortDir === "asc"
                        ? <ChevronUp className="w-3 h-3" />
                        : <ChevronDown className="w-3 h-3" />
                      : <ChevronsUpDown className="w-3 h-3 opacity-30" />
                  )}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, rowIdx) => (
            <tr
              key={keyExtractor ? keyExtractor(row) : `row-${rowIdx}`}
              className={cn(
                "border-b border-white/[0.03] transition-colors duration-150",
                onRowClick && "cursor-pointer hover:bg-white/[0.02]",
              )}
              onClick={() => onRowClick?.(row)}
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn(
                    "text-xs text-white/70 font-mono",
                    "py-2",
                    col.align === "right" && "text-right",
                    col.align === "center" && "text-center",
                    compact ? "px-2" : "px-3",
                  )}
                >
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
