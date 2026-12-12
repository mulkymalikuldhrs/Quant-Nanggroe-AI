"use client";

import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Maximize2, Minimize2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useState } from "react";

export interface ChartDataTable {
  columns: string[];
  rows: Array<Array<string | number | null>>;
  caption: string;
}

interface ChartCardProps {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  className?: string;
  action?: React.ReactNode;
  loading?: boolean;
  fullscreen?: boolean;
  /** Text equivalent of the plotted data. Required when `dataTable` is set. */
  summary?: string;
  /** Non-visual alternative for WCAG 1.1.1. Downsample large series and say so in the caption. */
  dataTable?: ChartDataTable;
}

export function ChartCard({
  title,
  subtitle,
  children,
  className,
  action,
  loading = false,
  fullscreen: allowFullscreen = false,
  summary,
  dataTable,
}: ChartCardProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <Card
      className={cn(
        "relative",
        expanded && "fixed inset-4 z-50 overflow-auto",
        className,
      )}
    >
      <CardHeader>
        <div>
          <CardTitle>{title}</CardTitle>
          {subtitle && <CardDescription>{subtitle}</CardDescription>}
        </div>
        <div className="flex items-center gap-2">
          {action}
          {allowFullscreen && (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 w-7"
              onClick={() => setExpanded(!expanded)}
            >
              {expanded ? <Minimize2 className="w-3 h-3" /> : <Maximize2 className="w-3 h-3" />}
            </Button>
          )}
        </div>
      </CardHeader>

      {loading ? (
        <div className="space-y-3">
          <div className="h-4 w-3/4 animate-shimmer rounded" />
          <div className="h-[200px] animate-shimmer rounded-lg" />
        </div>
      ) : (
        <>
          <div role={summary ? "img" : undefined} aria-label={summary}>
            {children}
          </div>
          {dataTable && (
            <details className="mt-3 border-t border-white/8 pt-3">
              <summary className="cursor-pointer text-xs text-white/50 hover:text-white/80">
                View data table
              </summary>
              <div className="mt-2 max-h-64 overflow-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <caption className="sr-only">{dataTable.caption}</caption>
                  <thead className="sticky top-0 bg-black/80 text-white/50">
                    <tr>
                      {dataTable.columns.map((column) => (
                        <th key={column} scope="col" className="px-2 py-1 font-normal">
                          {column}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {dataTable.rows.map((row, rowIndex) => (
                      <tr key={rowIndex} className="border-t border-white/5">
                        {row.map((cell, cellIndex) => (
                          <td key={cellIndex} className="px-2 py-1 text-white/70">
                            {cell === null ? "—" : cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
        </>
      )}
    </Card>
  );
}
