"use client";

import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Maximize2, Minimize2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useState } from "react";

interface ChartCardProps {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  className?: string;
  action?: React.ReactNode;
  loading?: boolean;
  fullscreen?: boolean;
}

export function ChartCard({
  title,
  subtitle,
  children,
  className,
  action,
  loading = false,
  fullscreen: allowFullscreen = false,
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
        <div>{children}</div>
      )}
    </Card>
  );
}
