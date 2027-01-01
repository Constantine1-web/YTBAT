"use client";

import React, { useState } from "react";
import { Eye, EyeOff, Mic, Minus, Music2, Plus, Sparkles, Type } from "lucide-react";
import { AuthorizedImage } from "@/components/media/AuthorizedMedia";
import { TimelineWaveform } from "@/components/studio/TimelineWaveform";
import { formatShortTime } from "@/lib/status";

interface SceneOffset {
  id: string;
  start: number;
  end: number;
  duration: number;
}

interface MultiTrackTimelineProps {
  production: Record<string, any>;
  scenes: Array<Record<string, any>>;
  sceneOffsets: SceneOffset[];
  plannedTotalSec: number;
  effectiveDurationSec: number;
  playheadSec: number;
  selectedSceneId: string | null;
  mediaSummary: Record<string, any>;
  onSelectScene: (id: string, switchMonitor?: boolean) => void;
  onSelectContext: (ctx: "scene" | "captions" | "audio") => void;
  onSeek: (targetSec: number) => void;
}

export function MultiTrackTimeline({
  production,
  scenes,
  sceneOffsets,
  plannedTotalSec,
  effectiveDurationSec,
  playheadSec,
  selectedSceneId,
  mediaSummary,
  onSelectScene,
  onSelectContext,
  onSeek,
}: MultiTrackTimelineProps) {
  const [zoom, setZoom] = useState(100);
  const [showCaptions, setShowCaptions] = useState(true);
  const [showVideo, setShowVideo] = useState(true);

  const playheadPct = Math.min(100, Math.max(0, (playheadSec / Math.max(0.1, effectiveDurationSec)) * 100));

  const handleRulerClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    onSeek(ratio * effectiveDurationSec);
  };

  return (
    <section
      aria-label="Multi-track timeline"
      className="h-[208px] shrink-0 bg-studio-sidebar border-t border-studio-border flex flex-col overflow-hidden"
    >
      {/* Compact Timeline Toolbar */}
      <div className="h-8 shrink-0 px-3 border-b border-studio-border bg-studio-panel2/50 flex items-center justify-between gap-2">
        <div className="flex items-center gap-3 text-[11px]">
          <span className="font-semibold text-[#F5F5F7]">Timeline</span>
          <span className="font-mono text-[#A1A1AA] tabular-nums">
            {formatShortTime(playheadSec)} / {formatShortTime(effectiveDurationSec)}
          </span>
          <span className="hidden md:inline text-[#71717A]">
            Click ruler to seek · Click any clip to inspect
          </span>
        </div>

        <div className="flex items-center gap-1.5 text-[#A1A1AA]">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(100, z - 25))}
            aria-label="Zoom out timeline"
            className="p-0.5 rounded hover:bg-[#23232A] hover:text-[#F5F5F7]"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <input
            type="range"
            min={100}
            max={260}
            step={10}
            value={zoom}
            onChange={(e) => setZoom(Number(e.target.value))}
            aria-label="Timeline zoom"
            className="w-20 accent-[#F5F5F7]"
          />
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(260, z + 25))}
            aria-label="Zoom in timeline"
            className="p-0.5 rounded hover:bg-[#23232A] hover:text-[#F5F5F7]"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
          <span className="text-[10px] font-mono w-8 text-right text-[#71717A]">{zoom}%</span>
        </div>
      </div>

      {/* Horizontally Scrollable Multi-Track Lane */}
      <div className="flex-1 min-h-0 px-3 py-1.5 overflow-x-auto overflow-y-hidden">
        <div
          className="relative flex flex-col gap-1.5 min-w-[700px]"
          style={{ width: zoom > 100 ? `${zoom}%` : "100%" }}
        >
          {/* Ruler */}
          <div className="flex items-center gap-2">
            <div className="w-20 shrink-0 text-[9px] uppercase tracking-[0.08em] text-[#71717A] font-semibold">
              Track
            </div>
            <div
              onClick={handleRulerClick}
              role="presentation"
              className="flex-1 relative h-4 flex items-center justify-between text-[9px] font-mono text-[#71717A] cursor-pointer border-b border-[#242429]"
            >
              {[0, 0.2, 0.4, 0.6, 0.8, 1].map((frac) => (
                <span key={frac}>{formatShortTime(effectiveDurationSec * frac)}</span>
              ))}
              {/* Soft Indigo Playhead */}
              <div
                className="pointer-events-none absolute top-0 -bottom-[142px] w-[1.5px] bg-[#7C6AE6] z-30"
                style={{ left: `${playheadPct}%` }}
              >
                <span className="block -ml-[4px] h-2.5 w-2.5 rounded-t-[2px] rounded-b-[4px] bg-[#7C6AE6] shadow" />
              </div>
            </div>
          </div>

          {/* V1 Scenes Filmstrip Track */}
          <div className="flex items-center gap-2">
            <div className="w-20 shrink-0 flex items-center gap-1.5 text-[10px] text-[#A1A1AA]">
              <button
                type="button"
                onClick={() => setShowVideo((v) => !v)}
                aria-label="Toggle video track"
                className="hover:text-[#F5F5F7]"
              >
                {showVideo ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-[#52525B]" />}
              </button>
              <span className="font-mono text-[#71717A]">V1</span>
              <span className="truncate font-medium">Scenes</span>
            </div>
            <div className="flex-1 relative h-11 flex items-center gap-0.5">
              {showVideo && scenes.length > 0 ? (
                scenes.map((sc, idx) => {
                  const pct = Math.max(7, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                  const active = selectedSceneId === sc.id;
                  const isVid = sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
                  return (
                    <React.Fragment key={sc.id}>
                      <button
                        type="button"
                        onClick={() => {
                          onSelectScene(sc.id, true);
                          onSelectContext("scene");
                        }}
                        style={{ width: `${pct}%` }}
                        className={`relative h-10 rounded-[5px] border overflow-hidden text-left transition-colors bg-studio-panel2 ${
                          active
                            ? "border-[#7C6AE6] ring-1 ring-[#7C6AE6]/70"
                            : "border-studio-borderStrong hover:border-[#4b5169]"
                        }`}
                      >
                        {sc.selected_asset_id && !isVid && (
                          <AuthorizedImage
                            assetId={sc.selected_asset_id}
                            alt={`Scene ${sc.scene_number}`}
                            className="absolute inset-0 w-full h-full object-cover opacity-65"
                          />
                        )}
                        <div className="relative z-10 h-full w-full bg-gradient-to-r from-black/80 via-black/25 to-black/70 px-1.5 py-0.5 flex flex-col justify-between">
                          <span className="text-[9px] font-semibold text-white">
                            S{String(sc.scene_number).padStart(2, "0")}
                          </span>
                          <span className="text-[9px] font-mono text-white/80">
                            {Number(sc.duration_sec).toFixed(1)}s
                          </span>
                        </div>
                      </button>
                      {idx < scenes.length - 1 && (
                        <button
                          type="button"
                          onClick={() => {
                            onSelectScene(sc.id);
                            onSelectContext("scene");
                          }}
                          title={`Transition: ${sc.transition || "cut"}`}
                          className="z-20 -mx-2 shrink-0 h-4 w-4 rounded-[3px] bg-[#23232A] border border-[#3E3E48] flex items-center justify-center text-[9px] text-[#A1A1AA] hover:text-[#F5F5F7]"
                        >
                          {sc.transition === "cut" ? "|" : "⋈"}
                        </button>
                      )}
                    </React.Fragment>
                  );
                })
              ) : (
                <div className="h-10 w-full rounded-[4px] bg-[#16161B] border border-dashed border-[#2A2A32] px-3 flex items-center text-[11px] text-[#71717A]">
                  Filmstrip clips populate once storyboard scenes are ready.
                </div>
              )}
            </div>
          </div>

          {/* T1 Captions Track */}
          <div className="flex items-center gap-2">
            <div className="w-20 shrink-0 flex items-center gap-1.5 text-[10px] text-[#A1A1AA]">
              <button
                type="button"
                onClick={() => setShowCaptions((v) => !v)}
                aria-label="Toggle captions track"
                className="hover:text-[#F5F5F7]"
              >
                {showCaptions ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-[#52525B]" />}
              </button>
              <Type className="h-3 w-3 text-[#60A5FA] shrink-0" />
              <span className="truncate font-medium">Text</span>
            </div>
            <div className="flex-1 relative h-5 flex items-center gap-0.5">
              {showCaptions && scenes.length > 0 ? (
                scenes.map((sc) => {
                  const pct = Math.max(7, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                  return (
                    <button
                      key={sc.id}
                      type="button"
                      onClick={() => {
                        onSelectScene(sc.id);
                        onSelectContext("captions");
                      }}
                      style={{ width: `${pct}%` }}
                      className="h-5 rounded-[3px] bg-[#60A5FA]/15 hover:bg-[#60A5FA]/25 border border-[#60A5FA]/30 px-1.5 text-left text-[9px] text-[#BFDBFE] truncate transition-colors"
                    >
                      {sc.on_screen_text || sc.narration_segment || `S${sc.scene_number}`}
                    </button>
                  );
                })
              ) : (
                <div className="h-5 w-full rounded-[3px] bg-[#16161B] border border-dashed border-[#242429] px-2 flex items-center text-[9px] text-[#71717A]">
                  Word-synced captions
                </div>
              )}
            </div>
          </div>

          {/* A1 Narration Waveform Track */}
          <div className="flex items-center gap-2">
            <div className="w-20 shrink-0 flex items-center gap-1.5 text-[10px] text-[#A1A1AA]">
              <Mic className="h-3 w-3 text-[#2CE5A0] shrink-0" />
              <span className="truncate font-medium">Voice</span>
            </div>
            <div className="flex-1 relative cursor-pointer" onClick={() => onSelectContext("audio")}>
              <TimelineWaveform
                seed={String(mediaSummary.narration_asset_id || production.id || "voice")}
                active={Boolean(mediaSummary.narration_asset_id)}
                tone="emerald"
                label={mediaSummary.narration_asset_id ? "Narration audio" : "Narration pending"}
                actionLabel="Voice"
                onAction={() => onSelectContext("audio")}
              />
            </div>
          </div>

          {/* A2 Music Track + FX Markers */}
          <div className="flex items-center gap-2">
            <div className="w-20 shrink-0 flex items-center gap-1.5 text-[10px] text-[#A1A1AA]">
              <Music2 className="h-3 w-3 text-[#60A5FA] shrink-0" />
              <span className="truncate font-medium">Music</span>
            </div>
            <div className="flex-1 grid grid-cols-[3fr_1fr] gap-1.5">
              <div className="cursor-pointer" onClick={() => onSelectContext("audio")}>
                <TimelineWaveform
                  seed={String(mediaSummary.music_asset_id || "music-bed")}
                  active={Boolean(mediaSummary.music_asset_id)}
                  tone="sky"
                  label={
                    mediaSummary.music_track
                      ? `${mediaSummary.music_track.licensor_name || "Licensed"} · ${mediaSummary.music_track.license_name || "Cleared"}`
                      : "No background music"
                  }
                  actionLabel="Swap"
                  onAction={() => onSelectContext("audio")}
                />
              </div>
              <div className="relative h-8 rounded-[4px] bg-[#16161B] border border-[#242429] px-2 flex items-center gap-1 overflow-hidden">
                <Sparkles className="h-3 w-3 text-[#F59E0B] shrink-0" />
                <span className="text-[10px] text-[#A1A1AA] truncate">
                  {sceneOffsets.length > 1 ? `${sceneOffsets.length - 1} SFX cues` : "FX cues"}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
