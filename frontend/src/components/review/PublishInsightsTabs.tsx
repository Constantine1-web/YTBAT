"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Calendar, CheckSquare } from "lucide-react";

const TABS = [
  { href: "/review", label: "Review Queue", icon: CheckSquare },
  { href: "/publishing", label: "Calendar & Scheduled", icon: Calendar },
  { href: "/analytics", label: "Channel Insights", icon: BarChart3 },
];

export function PublishInsightsTabs() {
  const pathname = usePathname();
  return (
    <div
      role="tablist"
      aria-label="Publish and Insights sections"
      className="inline-flex flex-wrap items-center gap-1 rounded-[10px] border border-studio-border bg-studio-sidebar p-1"
    >
      {TABS.map((tab) => {
        const Icon = tab.icon;
        const active = pathname.startsWith(tab.href);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            prefetch
            role="tab"
            aria-selected={active}
            className={`inline-flex items-center gap-1.5 rounded-[7px] px-3 py-1.5 text-[12px] font-medium transition-colors whitespace-nowrap ${
              active
                ? "bg-[#7C6AE6]/20 text-studio-text border border-[#7C6AE6]/35"
                : "text-studio-muted hover:text-studio-text hover:bg-studio-panel2 border border-transparent"
            }`}
          >
            <Icon className={`h-3.5 w-3.5 ${active ? "text-[#B6AAFF]" : ""}`} />
            <span>{tab.label}</span>
          </Link>
        );
      })}
    </div>
  );
}
