"use client";

import React, { useEffect, useState } from "react";
import { ArrowRight, Check, Clock, Loader2 } from "lucide-react";
import type { PipelineProgress } from "@/lib/types";

function formatSec(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return rem === 0 ? `${m}m` : `${m}m ${String(rem).padStart(2, "0")}s`;
}

interface ProductionProgressBarProps {
  progress?: PipelineProgress | null;
  variant?: "banner" | "compact" | "card";
  className?: string;
}

export function ProductionProgressBar({
  progress,
  variant = "banner",
  className = "",
}: ProductionProgressBarProps) {
  const [tickDelta, setTickDelta] = useState(0);

  useEffect(() => {
    setTickDelta(0);
    if (!progress?.is_active) return;
    const baseMs = progress.computed_at ? Date.parse(progress.computed_at) : Date.now();
    const timer = setInterval(() => {
      const diff = Math.max(0, Math.floor((Date.now() - (Number.isNaN(baseMs) ? Date.now() : baseMs)) / 1000));
      setTickDelta(Math.min(diff, 120));
    }, 1000);
    return () => clearInterval(timer);
  }, [progress?.computed_at, progress?.is_active, progress?.current_stage_key]);

  if (!progress) return null;

  const hasRollingRange =
    progress.eta_range?.basis === "rolling_p50_p80" &&
    progress.eta_range.min_sec !== null &&
    progress.eta_range.max_sec !== null;
  const displayEta = progress.is_active
    ? hasRollingRange
      ? progress.eta_label
      : progress.eta_label || "Estimating…"
    : progress.eta_label;

  const liveElapsed = progress.elapsed_sec + (progress.is_active ? tickDelta : 0);
  const totalEst = Math.max(1, progress.estimated_total_sec);
  const smoothPct = progress.is_active
    ? Math.min(
        99,
        Math.max(
          progress.percent,
          Math.round((((progress.percent / 100) * totalEst + tickDelta * 0.4) / totalEst) * 100)
        )
      )
    : progress.percent;

  const sceneSuffix = progress.scene_progress
    ? ` (${progress.scene_progress.completed}/${progress.scene_progress.total} scenes)`
    : "";

  if (variant === "compact") {
    return (
      <div className={`min-w-[140px] space-y-1.5 ${className}`}>
        <div className="flex items-center justify-between gap-2 text-[11px]">
          <span className="text-studio-text truncate font-medium">
            {progress.current_stage_label}
            {progress.scene_progress && progress.current_stage_key === "MEDIA_GENERATION"
              ? ` ${progress.scene_progress.completed}/${progress.scene_progress.total}`
              : ""}
          </span>
          <span className="text-[#B6AAFF] font-mono shrink-0 text-[10px]">
            {smoothPct}% · {progress.is_active ? displayEta : "Done"}
          </span>
        </div>
        <div className="h-1.5 w-full rounded-full bg-studio-bg overflow-hidden">
          <div
            className="h-full rounded-full bg-[#7C6AE6] transition-all duration-700"
            style={{ width: `${smoothPct}%` }}
          />
        </div>
      </div>
    );
  }

  if (variant === "card") {
    return (
      <div className={`space-y-3 ${className}`}>
        <div className="flex items-center justify-between gap-2 text-[12px]">
          <span className="inline-flex items-center gap-1.5 font-semibold text-studio-text min-w-0 truncate">
            {progress.is_active && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#B6AAFF] shrink-0" />}
            <span className="truncate">
              {progress.current_stage_label}
              {sceneSuffix}
            </span>
          </span>
          <span className="font-mono text-[11px] font-semibold text-studio-text shrink-0">{smoothPct}%</span>
        </div>

        <div className="h-2 w-full rounded-full bg-studio-bg overflow-hidden">
          <div
            className="h-full rounded-full bg-[#7C6AE6] transition-all duration-700"
            style={{ width: `${smoothPct}%` }}
          />
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px] text-studio-subtle font-mono">
          <span>Elapsed {formatSec(liveElapsed)}</span>
          <span className="inline-flex items-center gap-1 text-studio-emerald">
            <Clock className="h-3 w-3" />
            {displayEta}
          </span>
        </div>

        {Array.isArray(progress.steps) && progress.steps.length > 0 && (
          <div className="space-y-1 pt-1 border-t border-studio-border">
            {progress.steps.map((st) => {
              const done = st.status === "done";
              const active = st.status === "active";
              return (
                <div
                  key={st.key}
                  className={`flex items-center justify-between gap-2 text-[11px] px-2 py-1 rounded-[6px] ${
                    active
                      ? "bg-[#7C6AE6]/15 text-studio-text font-medium"
                      : done
                        ? "text-studio-emerald"
                        : "text-studio-subtle"
                  }`}
                >
                  <span className="inline-flex items-center gap-2 truncate">
                    {done ? (
                      <Check className="h-3 w-3 shrink-0" />
                    ) : active ? (
                      <Loader2 className="h-3 w-3 animate-spin shrink-0 text-[#B6AAFF]" />
                    ) : (
                      <span className="h-1.5 w-1.5 rounded-full bg-studio-borderStrong mx-0.5 shrink-0" />
                    )}
                    <span className="truncate">{st.label}</span>
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  // Banner variant inside NLE Editor right under StudioHeader
  return (
    <div
      role="status"
      aria-live="polite"
      className={`shrink-0 border-b border-studio-border bg-studio-sidebar px-3.5 py-2 space-y-1.5 ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-2 min-w-0">
          {progress.is_active && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#B6AAFF] shrink-0" />}
          <span className="font-semibold text-studio-text whitespace-nowrap">
            Step {progress.current_step_index}/{progress.total_steps} · {progress.current_stage_label}
            <span className="text-studio-muted font-normal">{sceneSuffix}</span>
          </span>
          {progress.next_stage_label && (
            <span className="hidden md:inline-flex items-center gap-1 text-studio-subtle whitespace-nowrap">
              <ArrowRight className="h-3 w-3" />
              <span>Next: {progress.next_stage_label}</span>
            </span>
          )}
        </div>

        <div className="flex items-center gap-3 font-mono text-[11px] shrink-0">
          <span className="text-studio-subtle hidden sm:inline">Elapsed {formatSec(liveElapsed)}</span>
          <span className="inline-flex items-center gap-1 text-studio-emerald font-medium">
            <Clock className="h-3 w-3" />
            {displayEta}
          </span>
          <span className="text-studio-text font-semibold w-9 text-right">{smoothPct}%</span>
        </div>
      </div>

      <div className="relative h-1.5 w-full rounded-full bg-studio-bg overflow-hidden">
        <div
          className="h-full rounded-full bg-[#7C6AE6] transition-all duration-700"
          style={{ width: `${smoothPct}%` }}
        />
      </div>
    </div>
  );
}
