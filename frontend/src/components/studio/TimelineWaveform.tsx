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
      const envelope =
        tone === "emerald"
          ? 0.25 + 0.75 * Math.abs(Math.sin(t * Math.PI * 11) * Math.cos(t * Math.PI * 3.2))
          : 0.35 + 0.65 * Math.abs(Math.sin(t * Math.PI * 4.5 + 0.6));
      const amp = active ? Math.max(5, 8 + 38 * noise * envelope) : 3;
      topPts.push([x, midY - amp]);
      botPts.push([x, midY + amp * 0.7]);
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
          wrap: "bg-[#65D9AF]/10 border-[#65D9AF]/25 hover:border-[#65D9AF]/45",
          stroke: active ? "#65D9AF" : "#2d5d4b",
          gradTop: active ? "#65D9AF" : "#3a7d65",
          gradBot: "#151720",
          iconCls: "text-[#65D9AF]",
          textCls: "text-[#F3F1F8]",
          btnCls: "bg-[#151720]/90 border-[#65D9AF]/30 text-[#65D9AF] hover:bg-[#1D202B]",
        }
      : {
          wrap: "bg-[#76B9F5]/10 border-[#76B9F5]/25 hover:border-[#76B9F5]/45",
          stroke: active ? "#76B9F5" : "#2e4b66",
          gradTop: active ? "#76B9F5" : "#3f6a94",
          gradBot: "#151720",
          iconCls: "text-[#76B9F5]",
          textCls: "text-[#F3F1F8]",
          btnCls: "bg-[#151720]/90 border-[#76B9F5]/30 text-[#76B9F5] hover:bg-[#1D202B]",
        };

  return (
    <div className={`relative h-9 rounded-[6px] border overflow-hidden transition-colors ${palette.wrap}`}>
      <svg
        viewBox="0 0 1000 100"
        preserveAspectRatio="none"
        className="absolute inset-0 w-full h-full pointer-events-none"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={palette.gradTop} stopOpacity={active ? "0.45" : "0.18"} />
            <stop offset="100%" stopColor={palette.gradBot} stopOpacity="0.08" />
          </linearGradient>
        </defs>
        <path d={fillPath} fill={`url(#${gradId})`} />
        <path d={strokePath} fill="none" stroke={palette.stroke} strokeWidth="1.6" strokeOpacity={active ? "0.85" : "0.35"} />
      </svg>

      <div className="relative z-10 h-full px-2.5 flex items-center justify-between gap-2">
        <span className={`inline-flex items-center gap-1.5 text-[11px] font-medium truncate ${palette.textCls}`}>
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
            className={`shrink-0 px-2 py-0.5 rounded-[5px] border text-[10px] font-medium transition-colors ${palette.btnCls}`}
          >
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  );
}
