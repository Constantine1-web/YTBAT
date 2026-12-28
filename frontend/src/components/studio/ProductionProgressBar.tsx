"use client";

import React, { useEffect, useState } from "react";
import { ArrowRight, Clock, Loader2 } from "lucide-react";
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
  variant?: "banner" | "compact";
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

  const liveElapsed = progress.elapsed_sec + (progress.is_active ? tickDelta : 0);
  const liveRemaining = progress.is_active ? Math.max(3, progress.estimated_remaining_sec - tickDelta) : 0;
  const totalEst = Math.max(1, progress.estimated_total_sec);
  const smoothPct = progress.is_active
    ? Math.min(99, Math.max(progress.percent, Math.round(((progress.percent / 100) * totalEst + tickDelta * 0.5) / totalEst * 100)))
    : progress.percent;

  const sceneSuffix = progress.scene_progress
    ? ` (${progress.scene_progress.completed}/${progress.scene_progress.total} scenes)`
    : "";

  if (variant === "compact") {
    return (
      <div className={`min-w-[140px] space-y-1 ${className}`}>
        <div className="flex items-center justify-between gap-2 text-[10px] font-mono">
          <span className="text-[#F5F5F7] truncate">
            {progress.current_stage_label}
            {progress.scene_progress && progress.current_stage_key === "MEDIA_GENERATION"
              ? ` ${progress.scene_progress.completed}/${progress.scene_progress.total}`
              : ""}
          </span>
          <span className="text-[#2CE5A0] shrink-0">
            {smoothPct}% · {progress.is_active ? `~${formatSec(liveRemaining)}` : "Done"}
          </span>
        </div>
        <div className="h-1 w-full rounded-full bg-[#242429] overflow-hidden">
          <div
            className="h-full rounded-full bg-[#2CE5A0] transition-all duration-700"
            style={{ width: `${smoothPct}%` }}
          />
        </div>
      </div>
    );
  }

  // Banner variant inside NLE Editor right under StudioHeader
  return (
    <div
      role="status"
      aria-live="polite"
      className={`shrink-0 border-b border-[#242429] bg-[#111114] px-3 py-2 space-y-1.5 ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-2 min-w-0">
          {progress.is_active && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#2CE5A0] shrink-0" />}
          <span className="font-semibold text-[#F5F5F7] whitespace-nowrap">
            Step {progress.current_step_index}/{progress.total_steps} · {progress.current_stage_label}
            <span className="text-[#A1A1AA] font-normal">{sceneSuffix}</span>
          </span>
          {progress.next_stage_label && (
            <span className="hidden md:inline-flex items-center gap-1 text-[#71717A] whitespace-nowrap">
              <ArrowRight className="h-3 w-3" />
              <span>Next: {progress.next_stage_label}</span>
            </span>
          )}
        </div>

        <div className="flex items-center gap-3 font-mono text-[11px] shrink-0">
          <span className="text-[#71717A] hidden sm:inline">Elapsed {formatSec(liveElapsed)}</span>
          <span className="inline-flex items-center gap-1 text-[#2CE5A0] font-medium">
            <Clock className="h-3 w-3" />
            {progress.is_active ? `~${formatSec(liveRemaining)} remaining` : progress.eta_label}
          </span>
          <span className="text-[#F5F5F7] font-semibold w-9 text-right">{smoothPct}%</span>
        </div>
      </div>

      {/* Continuous + Segmented Progress Track */}
      <div className="relative h-1.5 w-full rounded-full bg-[#242429] overflow-hidden">
        <div
          className="h-full rounded-full bg-[#2CE5A0] transition-all duration-700"
          style={{ width: `${smoothPct}%` }}
        />
      </div>
    </div>
  );
}
