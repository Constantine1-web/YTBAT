"use client";

import React, { useMemo } from "react";

interface TimelineWaveformProps {
  seed: string;
  active: boolean;
  tone: "emerald" | "sky";
  label: string;
  actionLabel: string;
  onAction: () => void;
}

/**
 * Lightweight, zero-dependency NLE waveform track strip.
 * Generates deterministic speech/music amplitude envelopes from the asset ID
 * so the audio tracks feel like an authentic video-editing timeline.
 */
export function TimelineWaveform({
  seed,
  active,
  tone,
  label,
  actionLabel,
  onAction,
}: TimelineWaveformProps) {
  const bars = useMemo(() => {
    let hash = 2166136261;
    for (let i = 0; i < seed.length; i += 1) {
      hash ^= seed.charCodeAt(i);
      hash = Math.imul(hash, 16777619);
    }
    const count = 96;
    const out: number[] = [];
    for (let i = 0; i < count; i += 1) {
      hash ^= hash << 13;
      hash ^= hash >>> 17;
      hash ^= hash << 5;
      const raw = ((hash >>> 0) % 100) / 100;
      // Add natural speech/music phrasing envelope
      const phrase = Math.abs(Math.sin((i / count) * Math.PI * (tone === "emerald" ? 9 : 4.5)));
      const height = active ? Math.max(16, Math.round((0.25 + 0.75 * raw * (0.45 + 0.55 * phrase)) * 100)) : 14;
      out.push(height);
    }
    return out;
  }, [seed, active, tone]);

  const palette =
    tone === "emerald"
      ? {
          wrap: "bg-emerald-500/10 border-emerald-500/35",
          bar: active ? "bg-emerald-400/55" : "bg-emerald-500/20",
          text: "text-emerald-100",
          btn: "text-emerald-200 hover:text-white bg-emerald-950/70 border-emerald-500/35",
        }
      : {
          wrap: "bg-sky-500/10 border-sky-500/35",
          bar: active ? "bg-sky-400/55" : "bg-sky-500/20",
          text: "text-sky-100",
          btn: "text-sky-200 hover:text-white bg-sky-950/70 border-sky-500/35",
        };

  return (
    <div className={`relative h-9 rounded-md border overflow-hidden ${palette.wrap}`}>
      {/* Waveform Bars */}
      <div className="absolute inset-0 flex items-center gap-[2px] px-1.5 opacity-85 pointer-events-none">
        {bars.map((h, idx) => (
          <div
            key={idx}
            className={`flex-1 rounded-full ${palette.bar}`}
            style={{ height: `${h}%` }}
          />
        ))}
      </div>

      {/* Track Overlay Label + Action */}
      <div className="relative z-10 h-full px-2.5 flex items-center justify-between gap-2 bg-gradient-to-r from-black/65 via-black/25 to-black/65">
        <span className={`text-[11px] font-medium truncate ${palette.text}`}>{label}</span>
        <button
          type="button"
          onClick={onAction}
          className={`shrink-0 px-2 py-0.5 rounded border text-[10px] font-medium transition-colors ${palette.btn}`}
        >
          {actionLabel}
        </button>
      </div>
    </div>
  );
}
