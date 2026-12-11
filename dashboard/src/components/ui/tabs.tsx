"use client";

import * as React from "react";
import * as TabsPrimitive from "@radix-ui/react-tabs";
import { cn } from "@/lib/utils";

// Ten pages consume this compound, so the whole keyboard contract lives here once.
// Radix owns: role="tablist"/"tab"/"tabpanel", the generated id pair
// (aria-controls <-> aria-labelledby) that lets a panel be named by its tab,
// the roving tabIndex, and Arrow/Home/End navigation. Hand-rolling that here
// would be re-derivable, buggier, and would need the same repair ten times.
type TabsProps = React.ComponentPropsWithoutRef<typeof TabsPrimitive.Root>;

function Tabs({ className, ...props }: TabsProps) {
  return <TabsPrimitive.Root className={cn("", className)} {...props} />;
}

type TabsListProps = React.ComponentPropsWithoutRef<typeof TabsPrimitive.List>;

function TabsList({ className, ...props }: TabsListProps) {
  return (
    <TabsPrimitive.List
      className={cn(
        "flex items-center gap-1 p-1 rounded-md bg-white/[0.03] border border-white/[0.06] w-fit",
        className,
      )}
      {...props}
    />
  );
}

type TabsTriggerProps = React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>;

function TabsTrigger({ className, children, ...props }: TabsTriggerProps) {
  return (
    <TabsPrimitive.Trigger
      className={cn(
        "relative px-3 py-1.5 text-xs font-medium rounded-sm transition-[color,background-color,border-color,opacity] duration-200 whitespace-nowrap",
        // roving tabIndex means only the selected tab is in the tab order, so the
        // focus ring has to come from the focus ring, not the selected styling
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/20",
        "data-[state=active]:text-white data-[state=active]:bg-white/[0.08] data-[state=active]:shadow-sm",
        "data-[state=inactive]:text-white/30 hover:text-white/60 hover:bg-white/[0.03]",
        "disabled:opacity-40 disabled:cursor-not-allowed",
        className,
      )}
      {...props}
    >
      {children}
    </TabsPrimitive.Trigger>
  );
}

type TabsContentProps = React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>;

function TabsContent({ className, children, ...props }: TabsContentProps) {
  return (
    <TabsPrimitive.Content
      // tabIndex={0} (Radix sets it) makes the panel itself reachable so a
      // keyboard user can scroll it without tabbing through its controls first.
      className={cn("animate-fade-in focus-visible:outline-none", className)}
      {...props}
    >
      {children}
    </TabsPrimitive.Content>
  );
}

export { Tabs, TabsList, TabsTrigger, TabsContent };
