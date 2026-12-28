"use client";

import React from "react";
import { Clapperboard, Loader2 } from "lucide-react";
import { getActiveStepProgress } from "@/lib/status";
import type { InboxCard } from "@/lib/types";

interface ActiveProductionsBarProps {
  items: InboxCard[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function ActiveProductionsBar({ items, selectedId, onSelect }: ActiveProductionsBarProps) {
  if (items.length === 0) return null;

  return (
    <section className="space-y-2" aria-label="Active production activity">
      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle px-0.5">
        <Loader2 className="h-3.5 w-3.5 animate-spin text-studio-accent" />
        <span>In production ({items.length})</span>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5">
        {items.slice(0, 3).map((item) => {
          const step = getActiveStepProgress(item.state);
          const active = selectedId === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              className={`text-left studio-card px-3.5 py-3 space-y-2 transition-colors ${
                active ? "border-studio-accent/60 bg-studio-panel2" : "hover:border-studio-borderStrong"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-studio-text truncate">
                  <Clapperboard className="h-3.5 w-3.5 text-studio-accent shrink-0" />
                  <span className="truncate">{item.title}</span>
                </span>
                <span className="text-[11px] font-medium text-studio-accent shrink-0">{step.pct}%</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-studio-elevated overflow-hidden">
                <div
                  className="h-full rounded-full bg-studio-accent transition-all duration-500"
                  style={{ width: `${step.pct}%` }}
                />
              </div>
              <div className="text-[11px] text-studio-muted truncate">{step.label}</div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
