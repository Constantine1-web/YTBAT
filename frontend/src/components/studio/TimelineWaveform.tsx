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

    const points = 180;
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
      const envelope =
        tone === "emerald"
          ? 0.25 + 0.75 * Math.abs(Math.sin(t * Math.PI * 13) * Math.cos(t * Math.PI * 3.1))
          : 0.35 + 0.65 * Math.abs(Math.sin(t * Math.PI * 5.2 + 0.6));
      const amp = active ? Math.max(4, 7 + 40 * noise * envelope) : 2;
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
          wrap: "bg-[#2CE5A0]/10 border-[#2CE5A0]/25 hover:border-[#2CE5A0]/45",
          stroke: active ? "#2CE5A0" : "#2d5d4b",
          gradTop: active ? "#2CE5A0" : "#3a7d65",
          iconCls: "text-[#2CE5A0]",
        }
      : {
          wrap: "bg-[#60A5FA]/10 border-[#60A5FA]/25 hover:border-[#60A5FA]/45",
          stroke: active ? "#60A5FA" : "#2e4b66",
          gradTop: active ? "#60A5FA" : "#3f6a94",
          iconCls: "text-[#60A5FA]",
        };

  return (
    <div className={`relative h-8 rounded-[4px] border overflow-hidden transition-colors ${palette.wrap}`}>
      <svg
        viewBox="0 0 1000 100"
        preserveAspectRatio="none"
        className="absolute inset-0 w-full h-full pointer-events-none"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={palette.gradTop} stopOpacity={active ? "0.4" : "0.15"} />
            <stop offset="100%" stopColor="#111114" stopOpacity="0.06" />
          </linearGradient>
        </defs>
        <path d={fillPath} fill={`url(#${gradId})`} />
        <path d={strokePath} fill="none" stroke={palette.stroke} strokeWidth="1.5" strokeOpacity={active ? "0.9" : "0.35"} />
      </svg>

      <div className="relative z-10 h-full px-2 flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[10px] font-medium truncate text-[#F5F5F7]">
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
            onClick={(e) => {
              e.stopPropagation();
              onAction();
            }}
            className="shrink-0 px-1.5 py-0.5 rounded-[3px] bg-[#141417]/90 border border-[#34343D] text-[9px] font-medium text-[#F5F5F7] hover:bg-[#23232A]"
          >
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  );
}
