"use client";

import React, { useMemo } from "react";
import { Mic, Music2 } from "lucide-react";

interface TimelineWaveformProps {
  seed: string;
  active: boolean;
  tone: "emerald" | "sky";
  label: string;
  actionLabel?: string;
  onAction?: () => void;
}

/**
 * Smooth continuous SVG audio waveform track inspired by pro NLE timelines.
 * Renders an organic multi-harmonic speech/music amplitude curve with translucent
 * gradient fill and crisp top contour line (emerald green for narration, ocean blue for music).
 */
export function TimelineWaveform({
  seed,
  active,
  tone,
  label,
  actionLabel,
  onAction,
}: TimelineWaveformProps) {
  const { fillPath, strokePath, gradId } = useMemo(() => {
    let hash = 2166136261;
    for (let i = 0; i < seed.length; i += 1) {
      hash ^= seed.charCodeAt(i);
      hash = Math.imul(hash, 16777619);
    }

    const points = 160;
    const width = 1000;
    const midY = 50;
    const topPts: Array<[number, number]> = [];
    const botPts: Array<[number, number]> = [];

    for (let i = 0; i <= points; i += 1) {
      hash ^= hash << 13;
      hash ^= hash >>> 17;
      hash ^= hash << 5;
      const noise = ((hash >>> 0) % 1000) / 1000;
      const x = (i / points) * width;
      const t = i / points;
      // Speech has tighter phrase clusters; music has broader swells
      const envelope =
        tone === "emerald"
          ? 0.25 + 0.75 * Math.abs(Math.sin(t * Math.PI * 11) * Math.cos(t * Math.PI * 3.2))
          : 0.35 + 0.65 * Math.abs(Math.sin(t * Math.PI * 4.5 + 0.6));
      const amp = active ? Math.max(5, (8 + 38 * noise * envelope)) : 3;
      topPts.push([x, midY - amp]);
      botPts.push([x, midY + amp * 0.72]);
    }

    const topStr = topPts.map(([x, y], idx) => `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    const botStr = botPts
      .reverse()
      .map(([x, y]) => `L${x.toFixed(1)},${y.toFixed(1)}`)
      .join(" ");

    return {
      fillPath: `${topStr} ${botStr} Z`,
      strokePath: topStr,
      gradId: `wf-${tone}-${Math.abs(hash) % 99999}`,
    };
  }, [seed, active, tone]);

  const palette =
    tone === "emerald"
      ? {
          wrap: "bg-[#0F241D]/90 border-emerald-500/35 hover:border-emerald-400/55",
          stroke: active ? "#34D399" : "#065F46",
          gradTop: active ? "#34D399" : "#10B981",
          gradBot: "#064E3B",
          iconCls: "text-emerald-300",
          textCls: "text-emerald-100",
          btnCls: "bg-emerald-950/80 border-emerald-500/40 text-emerald-200 hover:text-white hover:bg-emerald-900/80",
        }
      : {
          wrap: "bg-[#111E33]/90 border-sky-500/35 hover:border-sky-400/55",
          stroke: active ? "#38BDF8" : "#1E3A5F",
          gradTop: active ? "#38BDF8" : "#0EA5E9",
          gradBot: "#0C4A6E",
          iconCls: "text-sky-300",
          textCls: "text-sky-100",
          btnCls: "bg-sky-950/80 border-sky-500/40 text-sky-200 hover:text-white hover:bg-sky-900/80",
        };

  return (
    <div className={`relative h-10 rounded-md border overflow-hidden transition-colors ${palette.wrap}`}>
      <svg
        viewBox="0 0 1000 100"
        preserveAspectRatio="none"
        className="absolute inset-0 w-full h-full pointer-events-none"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={palette.gradTop} stopOpacity={active ? "0.65" : "0.22"} />
            <stop offset="100%" stopColor={palette.gradBot} stopOpacity="0.12" />
          </linearGradient>
        </defs>
        <path d={fillPath} fill={`url(#${gradId})`} />
        <path d={strokePath} fill="none" stroke={palette.stroke} strokeWidth="1.8" strokeOpacity={active ? "0.9" : "0.35"} />
      </svg>

      {/* Crisp Track File Overlay */}
      <div className="relative z-10 h-full px-2.5 flex items-center justify-between gap-2">
        <span className={`inline-flex items-center gap-1.5 text-[11px] font-medium truncate drop-shadow ${palette.textCls}`}>
          {tone === "emerald" ? (
            <Mic className={`h-3 w-3 shrink-0 ${palette.iconCls}`} />
          ) : (
            <Music2 className={`h-3 w-3 shrink-0 ${palette.iconCls}`} />
          )}
          <span className="truncate">{label}</span>
        </span>
        {actionLabel && onAction && (
          <button
            type="button"
            onClick={onAction}
            className={`shrink-0 px-2 py-0.5 rounded border text-[10px] font-medium transition-colors ${palette.btnCls}`}
          >
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  );
}
