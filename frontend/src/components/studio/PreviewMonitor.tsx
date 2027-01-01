"use client";

import React from "react";
import { Check, Clapperboard, Eye, Loader2, Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { ProductionProgressBar } from "@/components/studio/ProductionProgressBar";
import { formatShortTime } from "@/lib/status";
import type { PipelineProgress } from "@/lib/types";

const PIPELINE_STEPS = [
  { key: "IDEA_CREATED", label: "Topic" },
  { key: "RESEARCHING", label: "Research" },
  { key: "SCRIPT_DEVELOPMENT", label: "Script" },
  { key: "STORYBOARD_GENERATION", label: "Storyboard" },
  { key: "MEDIA_GENERATION", label: "Visuals" },
  { key: "AUDIO_PRODUCTION", label: "Voice & Music" },
  { key: "VIDEO_EDITING", label: "Edit & Captions" },
  { key: "QUALITY_ASSURANCE", label: "QA Check" },
];

const STATE_ORDER = [
  "IDEA_CREATED",
  "RESEARCHING",
  "EDITORIAL_EVALUATION",
  "SCRIPT_DEVELOPMENT",
  "STORYBOARD_GENERATION",
  "MEDIA_GENERATION",
  "AUDIO_PRODUCTION",
  "VIDEO_EDITING",
  "QUALITY_ASSURANCE",
  "AWAITING_PRODUCTION_APPROVAL",
];

interface PreviewMonitorProps {
  production: Record<string, any>;
  pipelineProgress?: PipelineProgress | null;
  selectedScene: Record<string, any> | null;
  scenesCount: number;
  monitorMode: "scene" | "final";
  onMonitorModeChange: (mode: "scene" | "final") => void;
  showSafeZone: boolean;
  onToggleSafeZone: () => void;
  isPlaying: boolean;
  playheadSec: number;
  effectiveDurationSec: number;
  activeCaptionText?: string | null;
  videoRef: React.RefObject<HTMLVideoElement | null>;
  onLoadedMetadata: (dur: number) => void;
  onTimeUpdate: (curSec: number, durSec: number) => void;
  onPlayStateChange: (playing: boolean) => void;
  onTogglePlay: () => void;
  onSeek: (targetSec: number) => void;
  onStepScene: (delta: -1 | 1) => void;
  compact?: boolean;
}

export function PreviewMonitor({
  production,
  pipelineProgress,
  selectedScene,
  scenesCount,
  monitorMode,
  onMonitorModeChange,
  showSafeZone,
  onToggleSafeZone,
  isPlaying,
  playheadSec,
  effectiveDurationSec,
  activeCaptionText,
  videoRef,
  onLoadedMetadata,
  onTimeUpdate,
  onPlayStateChange,
  onTogglePlay,
  onSeek,
  onStepScene,
  compact = false,
}: PreviewMonitorProps) {
  const isLongform = production.output_format === "longform_16x9";
  const playheadPct = Math.min(100, Math.max(0, (playheadSec / Math.max(0.1, effectiveDurationSec)) * 100));
  const isSceneVideo =
    selectedScene?.asset_type === "scene_video" || selectedScene?.asset_type === "stock_video";

  const currentIdx = STATE_ORDER.indexOf(production.state);
  const isActivelyBuilding = currentIdx >= 0 && currentIdx < STATE_ORDER.indexOf("AWAITING_PRODUCTION_APPROVAL");
  const hasVisualToPlay =
    (monitorMode === "final" && Boolean(production.final_video_asset_id)) ||
    (monitorMode === "scene" && Boolean(selectedScene?.selected_asset_id));

  return (
    <section className={`flex flex-col bg-studio-bg ${compact ? "min-h-[420px]" : "h-full min-h-0"}`}>
      {/* Top Minimal Stage Bar */}
      <div className="h-9 shrink-0 px-3 flex items-center justify-between gap-2 border-b border-studio-border bg-studio-sidebar">
        <div className="inline-flex items-center gap-0.5 rounded-[6px] bg-studio-panel2 border border-studio-border p-0.5">
          <button
            type="button"
            onClick={() => onMonitorModeChange("scene")}
            className={`rounded-[5px] px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
              monitorMode === "scene"
                ? "bg-[#7C6AE6]/25 text-studio-text"
                : "text-studio-muted hover:text-studio-text"
            }`}
          >
            {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")}` : "Scene"}
          </button>
          <button
            type="button"
            onClick={() => onMonitorModeChange("final")}
            className={`rounded-[5px] px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
              monitorMode === "final"
                ? "bg-[#7C6AE6]/25 text-studio-text"
                : "text-studio-muted hover:text-studio-text"
            }`}
          >
            Final Cut
          </button>
        </div>

        <div className="flex items-center gap-2 text-[11px] font-mono text-studio-subtle">
          <button
            type="button"
            onClick={onToggleSafeZone}
            className={`inline-flex items-center gap-1 rounded-[5px] border px-2 py-0.5 font-sans text-[11px] transition-colors ${
              showSafeZone
                ? "border-[#7C6AE6]/50 bg-[#7C6AE6]/18 text-studio-text"
                : "border-studio-border bg-studio-panel2 text-studio-muted hover:text-studio-text"
            }`}
          >
            <Eye className="h-3 w-3" />
            <span>Safe Zone</span>
          </button>
          <span className="hidden sm:inline">{isLongform ? "1920×1080" : "1080×1920"}</span>
        </div>
      </div>

      {/* Dominant 9:16 or 16:9 Stage Canvas */}
      <div className="flex-1 min-h-0 flex items-center justify-center p-3 overflow-hidden">
        <div
          onClick={hasVisualToPlay ? onTogglePlay : undefined}
          className={`relative rounded-[12px] overflow-hidden border border-[#2A2A32] bg-black shadow-[0_20px_60px_rgba(0,0,0,0.75)] select-none ${
            isLongform
              ? "w-full max-w-[780px] aspect-[16/9]"
              : "h-full max-h-[520px] aspect-[9/16]"
          } ${hasVisualToPlay ? "cursor-pointer" : ""}`}
        >
          {monitorMode === "final" && production.final_video_asset_id ? (
            <AuthorizedVideo
              assetId={production.final_video_asset_id}
              videoRef={videoRef}
              controls={false}
              onLoadedMetadata={(e) => onLoadedMetadata(e.currentTarget.duration || 0)}
              onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime, e.currentTarget.duration || 0)}
              onPlay={() => onPlayStateChange(true)}
              onPause={() => onPlayStateChange(false)}
              onEnded={() => onPlayStateChange(false)}
              className="w-full h-full object-contain bg-black"
            />
          ) : monitorMode === "scene" && selectedScene?.selected_asset_id ? (
            isSceneVideo ? (
              <AuthorizedVideo
                assetId={selectedScene.selected_asset_id}
                videoRef={videoRef}
                controls={false}
                playsInline
                onLoadedMetadata={(e) => onLoadedMetadata(e.currentTarget.duration || 0)}
                onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime, e.currentTarget.duration || 0)}
                onPlay={() => onPlayStateChange(true)}
                onPause={() => onPlayStateChange(false)}
                onEnded={() => onPlayStateChange(false)}
                className="w-full h-full object-contain bg-black"
              />
            ) : (
              <AuthorizedImage
                assetId={selectedScene.selected_asset_id}
                alt={`Scene ${selectedScene.scene_number}`}
                className="w-full h-full object-cover"
              />
            )
          ) : isActivelyBuilding ? (
            <div className="w-full h-full bg-[#111114] p-4 flex flex-col justify-center gap-3">
              <div className="flex items-center justify-between gap-2 text-[12px] font-semibold text-[#F5F5F7]">
                <span className="inline-flex items-center gap-1.5">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-[#2CE5A0]" />
                  <span>Producing Short</span>
                </span>
                {pipelineProgress && (
                  <span className="font-mono text-[11px] text-[#2CE5A0]">{pipelineProgress.percent}%</span>
                )}
              </div>

              {pipelineProgress ? (
                <ProductionProgressBar variant="compact" progress={pipelineProgress} />
              ) : null}

              <div className="space-y-1">
                {(pipelineProgress?.steps || PIPELINE_STEPS.map((st) => {
                  const stIdx = STATE_ORDER.indexOf(st.key);
                  return {
                    key: st.key,
                    label: st.label,
                    status: currentIdx > stIdx ? "done" : currentIdx === stIdx ? "active" : "pending",
                    est_sec: 0,
                  };
                })).map((st) => {
                  const done = st.status === "done";
                  const active = st.status === "active";
                  return (
                    <div
                      key={st.key}
                      className={`flex items-center justify-between gap-2 text-[10px] px-2 py-1 rounded-[4px] ${
                        active
                          ? "bg-[#1F1F26] text-[#F5F5F7] font-medium"
                          : done
                            ? "text-[#2CE5A0]"
                            : "text-[#71717A]"
                      }`}
                    >
                      <span className="inline-flex items-center gap-1.5 truncate">
                        {done ? (
                          <Check className="h-3 w-3 shrink-0" />
                        ) : active ? (
                          <Loader2 className="h-3 w-3 animate-spin shrink-0" />
                        ) : (
                          <span className="h-1.5 w-1.5 rounded-full bg-[#34343D] mx-0.5 shrink-0" />
                        )}
                        <span className="truncate">{st.label}</span>
                      </span>
                      {st.est_sec > 0 && !done && (
                        <span className="font-mono text-[9px] text-[#71717A] shrink-0">~{st.est_sec}s</span>
                      )}
                    </div>
                  );
                })}
              </div>
              <p className="text-[10px] text-[#71717A] leading-relaxed">
                {pipelineProgress?.eta_label
                  ? `From here to Final Review: ${pipelineProgress.eta_label}`
                  : "Runs straight through to Final Review before YouTube upload."}
              </p>
            </div>
          ) : (
            <div className="w-full h-full bg-[#111114] flex flex-col items-center justify-center p-5 text-center gap-2 text-[#71717A]">
              <Clapperboard className="h-6 w-6 text-[#52525B]" />
              <span className="text-[12px] text-[#A1A1AA]">
                {monitorMode === "final" ? "Final cut will appear here after render." : "Scene preview pending."}
              </span>
            </div>
          )}

          {/* Live Caption Overlay in Scene mode */}
          {monitorMode === "scene" && activeCaptionText && (
            <div className="pointer-events-none absolute inset-x-3 bottom-[24%] flex justify-center">
              <div className="rounded-[4px] bg-black/80 px-2.5 py-1 text-center text-[11px] font-semibold text-white leading-snug">
                {activeCaptionText}
              </div>
            </div>
          )}

          {/* YouTube Safe-Zone Overlay */}
          {showSafeZone && isLongform && (
            <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-3 text-[9px] font-medium">
              <div className="rounded-[3px] bg-white/10 border border-dashed border-white/40 px-2 py-1 text-center text-white/75">
                16:9 Action Safe Margin (Top)
              </div>
              <div className="flex items-end justify-between gap-2 pb-0.5">
                <div className="flex-1 rounded-[3px] bg-[#EF4444]/15 border border-dashed border-[#EF4444]/65 px-2 py-1.5 text-center text-[#FCA5A5]">
                  Lower-Third Subtitle Safe Zone
                </div>
                <div className="w-28 rounded-[3px] bg-[#F59E0B]/15 border border-dashed border-[#F59E0B]/65 py-1.5 text-center text-[#FCD34D]">
                  End-Screen Card
                </div>
              </div>
            </div>
          )}
          {showSafeZone && !isLongform && (
            <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-2 text-[9px] font-medium">
              <div className="rounded-[3px] bg-white/10 border border-dashed border-white/50 px-2 py-1 text-center text-white/80">
                Top Safe Margin
              </div>
              <div className="flex items-end justify-between gap-1.5 pb-1">
                <div className="flex-1 rounded-[3px] bg-[#EF4444]/15 border border-dashed border-[#EF4444]/70 px-1.5 py-2.5 text-center text-[#FCA5A5]">
                  Title &amp; Handle Zone
                </div>
                <div className="w-8 rounded-[3px] bg-[#F59E0B]/15 border border-dashed border-[#F59E0B]/70 py-3 text-center text-[#FCD34D] leading-tight">
                  Like<br />Chat<br />Share
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Integrated CapCut Transport Bar */}
      <div className="h-11 shrink-0 bg-[#141417] border-t border-[#242429] px-3 flex items-center gap-3">
        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => onStepScene(-1)}
            aria-label="Previous scene"
            className="h-7 w-7 rounded-[5px] flex items-center justify-center text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#23232A]"
          >
            <SkipBack className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onTogglePlay}
            aria-label={isPlaying ? "Pause" : "Play"}
            className="h-7 w-7 rounded-full bg-[#F5F5F7] text-[#0E0E10] hover:bg-white flex items-center justify-center"
          >
            {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5 ml-0.5" />}
          </button>
          <button
            type="button"
            onClick={() => onStepScene(1)}
            aria-label="Next scene"
            className="h-7 w-7 rounded-[5px] flex items-center justify-center text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#23232A]"
          >
            <SkipForward className="h-3.5 w-3.5" />
          </button>
        </div>

        <span className="text-[11px] font-mono text-[#F5F5F7] tabular-nums whitespace-nowrap shrink-0">
          {formatShortTime(playheadSec)} <span className="text-[#71717A]">/ {formatShortTime(effectiveDurationSec)}</span>
        </span>

        {/* Thin Scrub Track */}
        <div
          role="slider"
          aria-label="Playback position"
          aria-valuemin={0}
          aria-valuemax={Math.round(effectiveDurationSec)}
          aria-valuenow={Math.round(playheadSec)}
          tabIndex={0}
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
            onSeek(ratio * effectiveDurationSec);
          }}
          className="relative flex-1 h-1 rounded-full bg-[#2A2A32] cursor-pointer"
        >
          <div className="h-full rounded-full bg-[#7C6AE6]" style={{ width: `${playheadPct}%` }} />
          <div
            className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-2.5 w-2.5 rounded-full bg-[#F4F4F6] ring-2 ring-[#7C6AE6] shadow"
            style={{ left: `${playheadPct}%` }}
          />
        </div>

        {selectedScene && (
          <span className="hidden sm:inline text-[11px] font-mono text-[#71717A] shrink-0">
            S{String(selectedScene.scene_number).padStart(2, "0")}/{scenesCount}
          </span>
        )}
      </div>
    </section>
  );
}
