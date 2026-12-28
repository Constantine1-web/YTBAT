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
    <section className="studio-card overflow-hidden" aria-label="Multi-track timeline">
      {/* Timeline Toolbar */}
      <div className="px-4 py-2 border-b border-studio-border flex flex-wrap items-center justify-between gap-2 bg-studio-panel2/40">
        <div className="flex items-center gap-3 text-[12px]">
          <span className="font-semibold text-studio-text">Timeline</span>
          <span className="text-studio-subtle hidden sm:inline">
            Click ruler to jump · Click any clip or track to inspect
          </span>
          <span className="text-[11px] font-mono text-studio-muted tabular-nums">
            {formatShortTime(playheadSec)} / {formatShortTime(effectiveDurationSec)}
          </span>
        </div>

        <div className="flex items-center gap-1.5 text-studio-muted">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(100, z - 25))}
            aria-label="Zoom out timeline"
            className="p-1 rounded hover:bg-studio-elevated hover:text-studio-text"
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
            className="w-20 accent-[#9B83FF]"
          />
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(260, z + 25))}
            aria-label="Zoom in timeline"
            className="p-1 rounded hover:bg-studio-elevated hover:text-studio-text"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
          <span className="text-[10px] font-mono w-9 text-right">{zoom}%</span>
        </div>
      </div>

      {/* Horizontally Scrollable Track Area */}
      <div className="p-3 sm:p-4 overflow-x-auto">
        <div className="space-y-2 min-w-[680px]" style={{ width: zoom > 100 ? `${zoom}%` : "100%" }}>
          {/* Ruler */}
          <div className="flex items-center gap-2">
            <div className="w-24 shrink-0 text-[10px] uppercase tracking-[0.08em] text-studio-subtle font-semibold pl-1">
              Tracks
            </div>
            <div
              onClick={handleRulerClick}
              role="presentation"
              className="flex-1 relative h-5 flex items-center justify-between text-[10px] font-mono text-studio-subtle cursor-pointer border-b border-studio-border"
            >
              {[0, 0.25, 0.5, 0.75, 1].map((frac) => (
                <span key={frac}>{formatShortTime(effectiveDurationSec * frac)}</span>
              ))}
              <div
                className="pointer-events-none absolute -bottom-1 top-0 w-0.5 bg-studio-accent z-20"
                style={{ left: `${playheadPct}%` }}
              >
                <span className="block -ml-[3px] h-2 w-2 rounded-full bg-studio-accent" />
              </div>
            </div>
          </div>

          {/* Track 1: Video Scenes */}
          <div className="flex items-center gap-2">
            <div className="w-24 shrink-0 flex items-center gap-1.5 text-[11px] text-studio-muted pl-1">
              <button
                type="button"
                onClick={() => setShowVideo((v) => !v)}
                aria-label="Toggle video scenes track"
                className="hover:text-studio-text"
              >
                {showVideo ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-studio-subtle" />}
              </button>
              <span className="truncate font-medium">Scenes</span>
            </div>
            <div className="flex-1 relative h-12 flex items-center gap-1">
              {showVideo && scenes.length > 0 ? (
                scenes.map((sc, idx) => {
                  const pct = Math.max(8, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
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
                        className={`relative h-11 rounded-[6px] border overflow-hidden text-left transition-colors bg-studio-panel2 ${
                          active
                            ? "border-studio-accent ring-1 ring-studio-accent/50"
                            : "border-studio-borderStrong hover:border-[#4b5169]"
                        }`}
                      >
                        {sc.selected_asset_id && !isVid && (
                          <AuthorizedImage
                            assetId={sc.selected_asset_id}
                            alt={`Scene ${sc.scene_number}`}
                            className="absolute inset-0 w-full h-full object-cover opacity-55"
                          />
                        )}
                        <div className="relative z-10 h-full w-full bg-gradient-to-r from-black/80 via-black/40 to-black/65 px-2 py-1 flex flex-col justify-between">
                          <span className="text-[10px] font-semibold text-white truncate">
                            S{String(sc.scene_number).padStart(2, "0")}
                          </span>
                          <span className="text-[9px] font-mono text-white/75 truncate">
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
                          className="z-10 -mx-2 shrink-0 h-5 w-5 rounded-[4px] bg-studio-elevated border border-studio-borderStrong flex items-center justify-center text-[10px] text-studio-muted hover:text-studio-text"
                        >
                          {sc.transition === "cut" ? "|" : "⋈"}
                        </button>
                      )}
                    </React.Fragment>
                  );
                })
              ) : (
                <div className="h-11 w-full rounded-[6px] bg-studio-panel2 border border-dashed border-studio-borderStrong px-3 flex items-center text-[11px] text-studio-subtle">
                  Scene clips appear here once the storyboard is created.
                </div>
              )}
              <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-studio-accent/80 z-20" style={{ left: `${playheadPct}%` }} />
            </div>
          </div>

          {/* Track 2: Captions */}
          <div className="flex items-center gap-2">
            <div className="w-24 shrink-0 flex items-center gap-1.5 text-[11px] text-studio-muted pl-1">
              <button
                type="button"
                onClick={() => setShowCaptions((v) => !v)}
                aria-label="Toggle captions track"
                className="hover:text-studio-text"
              >
                {showCaptions ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-studio-subtle" />}
              </button>
              <Type className="h-3 w-3 text-studio-accent shrink-0" />
              <span className="truncate font-medium">Captions</span>
            </div>
            <div className="flex-1 relative h-7 flex items-center gap-1">
              {showCaptions && scenes.length > 0 ? (
                scenes.map((sc) => {
                  const pct = Math.max(8, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                  return (
                    <button
                      key={sc.id}
                      type="button"
                      onClick={() => {
                        onSelectScene(sc.id);
                        onSelectContext("captions");
                      }}
                      style={{ width: `${pct}%` }}
                      className="h-6 rounded-[5px] bg-[#9B83FF]/14 hover:bg-[#9B83FF]/24 border border-[#9B83FF]/30 px-2 text-left text-[10px] text-[#C9BCFF] truncate transition-colors"
                    >
                      {sc.on_screen_text || sc.narration_segment || `Caption ${sc.scene_number}`}
                    </button>
                  );
                })
              ) : (
                <div className="h-6 w-full rounded-[5px] bg-studio-panel2 border border-dashed border-studio-border px-2.5 flex items-center text-[10px] text-studio-subtle">
                  Word-synced caption beats appear here.
                </div>
              )}
              <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-studio-accent/80 z-20" style={{ left: `${playheadPct}%` }} />
            </div>
          </div>

          {/* Track 3: Narration */}
          <div className="flex items-center gap-2">
            <div className="w-24 shrink-0 flex items-center gap-1.5 text-[11px] text-studio-muted pl-1">
              <Mic className="h-3 w-3 text-studio-emerald shrink-0" />
              <span className="truncate font-medium">Narration</span>
            </div>
            <div className="flex-1 relative cursor-pointer" onClick={() => onSelectContext("audio")}>
              <TimelineWaveform
                seed={String(mediaSummary.narration_asset_id || production.id || "voice")}
                active={Boolean(mediaSummary.narration_asset_id)}
                tone="emerald"
                label={mediaSummary.narration_asset_id ? "Clean voiceover narration" : "Narration pending"}
                actionLabel="Audio"
                onAction={() => onSelectContext("audio")}
              />
              <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-studio-accent/80 z-20" style={{ left: `${playheadPct}%` }} />
            </div>
          </div>

          {/* Track 4: Background Music */}
          <div className="flex items-center gap-2">
            <div className="w-24 shrink-0 flex items-center gap-1.5 text-[11px] text-studio-muted pl-1">
              <Music2 className="h-3 w-3 text-studio-sky shrink-0" />
              <span className="truncate font-medium">Music</span>
            </div>
            <div className="flex-1 relative cursor-pointer" onClick={() => onSelectContext("audio")}>
              <TimelineWaveform
                seed={String(mediaSummary.music_asset_id || "music-bed")}
                active={Boolean(mediaSummary.music_asset_id)}
                tone="sky"
                label={
                  mediaSummary.music_track
                    ? `${mediaSummary.music_track.licensor_name || "Licensed"} · ${mediaSummary.music_track.license_name || "Cleared"}`
                    : "No background music linked"
                }
                actionLabel="Change"
                onAction={() => onSelectContext("audio")}
              />
              <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-studio-accent/80 z-20" style={{ left: `${playheadPct}%` }} />
            </div>
          </div>

          {/* Track 5: Sound Effects (auto-mixed transition cues) */}
          <div className="flex items-center gap-2">
            <div className="w-24 shrink-0 flex items-center gap-1.5 text-[11px] text-studio-muted pl-1">
              <Sparkles className="h-3 w-3 text-studio-amber shrink-0" />
              <span className="truncate font-medium">SFX Cues</span>
            </div>
            <div className="flex-1 relative h-6 rounded-[5px] bg-studio-panel2/80 border border-studio-border flex items-center px-1">
              {sceneOffsets.length > 1 ? (
                sceneOffsets.slice(0, -1).map((off, idx) => {
                  const leftPct = Math.min(97, Math.max(2, (off.end / plannedTotalSec) * 100));
                  const tr = scenes[idx]?.transition || "cut";
                  return (
                    <span
                      key={off.id}
                      title={`Auto-mixed ${tr} cue at ${formatShortTime(off.end)}`}
                      style={{ left: `${leftPct}%` }}
                      className="absolute -translate-x-1/2 rounded bg-[#F0BD70]/15 border border-[#F0BD70]/35 px-1.5 py-0.2 text-[9px] text-studio-amber whitespace-nowrap"
                    >
                      {tr === "cut" ? "hit" : "whoosh"}
                    </span>
                  );
                })
              ) : (
                <span className="text-[10px] text-studio-subtle px-2">
                  Auto-mixed transition cues appear between scenes
                </span>
              )}
              <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-studio-accent/80 z-20" style={{ left: `${playheadPct}%` }} />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
