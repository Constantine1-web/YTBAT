"use client";

import React from "react";
import { Clapperboard, Eye, Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { formatShortTime } from "@/lib/status";

interface PreviewMonitorProps {
  production: Record<string, any>;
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
  const playheadPct = Math.min(100, Math.max(0, (playheadSec / Math.max(0.1, effectiveDurationSec)) * 100));
  const isSceneVideo =
    selectedScene?.asset_type === "scene_video" || selectedScene?.asset_type === "stock_video";

  return (
    <section className={`studio-card flex flex-col justify-between p-4 ${compact ? "" : "h-full min-h-[560px]"}`}>
      {/* Top Monitor Switcher */}
      <div className="flex items-center justify-between gap-2">
        <div className="inline-flex items-center gap-0.5 rounded-[8px] border border-studio-border bg-studio-panel2 p-0.5">
          <button
            type="button"
            onClick={() => onMonitorModeChange("scene")}
            className={`rounded-[6px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
              monitorMode === "scene"
                ? "bg-studio-elevated text-studio-text border border-studio-borderStrong"
                : "text-studio-muted hover:text-studio-text"
            }`}
          >
            {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")}` : "Scene"}
          </button>
          <button
            type="button"
            onClick={() => onMonitorModeChange("final")}
            className={`rounded-[6px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
              monitorMode === "final"
                ? "bg-studio-elevated text-studio-text border border-studio-borderStrong"
                : "text-studio-muted hover:text-studio-text"
            }`}
          >
            Final Cut
          </button>
        </div>

        <div className="flex items-center gap-2 text-[11px] text-studio-muted">
          <span className="hidden sm:inline">1080 × 1920</span>
          {selectedScene && (
            <span className="text-studio-subtle tabular-nums">
              {selectedScene.scene_number}/{scenesCount}
            </span>
          )}
        </div>
      </div>

      {/* Dominant 9:16 Phone Bezel */}
      <div className="flex-1 flex items-center justify-center py-4">
        <div
          onClick={onTogglePlay}
          className={`relative ${
            compact ? "w-[220px]" : "w-[248px] xl:w-[276px]"
          } aspect-[9/16] rounded-[24px] overflow-hidden border-[5px] border-studio-elevated bg-black shadow-2xl cursor-pointer select-none`}
        >
          {monitorMode === "final" ? (
            production.final_video_asset_id ? (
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
            ) : (
              <div className="w-full h-full flex flex-col items-center justify-center p-5 text-center text-[12px] text-studio-subtle gap-2">
                <Clapperboard className="h-6 w-6" />
                <span>Final Short renders here once assembled.</span>
              </div>
            )
          ) : selectedScene?.selected_asset_id ? (
            isSceneVideo ? (
              <AuthorizedVideo
                assetId={selectedScene.selected_asset_id}
                videoRef={videoRef}
                controls={false}
                onPlay={() => onPlayStateChange(true)}
                onPause={() => onPlayStateChange(false)}
                onEnded={() => onPlayStateChange(false)}
                className="w-full h-full object-cover"
              />
            ) : (
              <AuthorizedImage
                assetId={selectedScene.selected_asset_id}
                alt={`Scene ${selectedScene.scene_number}`}
                className="w-full h-full object-cover"
              />
            )
          ) : (
            <div className="w-full h-full flex items-center justify-center p-5 text-center text-[12px] text-studio-subtle">
              {selectedScene ? `Scene ${selectedScene.scene_number} visual is queued.` : "Select a scene."}
            </div>
          )}

          {/* Live Caption Preview Line (in Scene mode or paused preview) */}
          {monitorMode === "scene" && activeCaptionText && (
            <div className="pointer-events-none absolute inset-x-3 bottom-[24%] flex justify-center">
              <div className="rounded-[6px] bg-black/75 border border-white/15 px-2.5 py-1 text-center text-[12px] font-semibold text-white leading-snug shadow-lg">
                {activeCaptionText}
              </div>
            </div>
          )}

          {/* YouTube Shorts Safe-Zone Overlay */}
          {showSafeZone && (
            <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-2.5 text-[9px] font-medium text-white/85">
              <div className="rounded-[4px] bg-[#76B9F5]/20 border border-dashed border-[#76B9F5]/70 px-2 py-1 text-center text-[#76B9F5]">
                Top Header Safe Margin
              </div>
              <div className="flex items-end justify-between gap-2 pb-1">
                <div className="flex-1 rounded-[4px] bg-[#F17E8F]/20 border border-dashed border-[#F17E8F]/75 px-2 py-2.5 text-center text-[#F17E8F]">
                  Channel &amp; Title Overlay Zone
                </div>
                <div className="w-9 rounded-[4px] bg-[#F0BD70]/20 border border-dashed border-[#F0BD70]/75 py-4 text-center text-[#F0BD70] leading-tight">
                  Like<br />Chat<br />Share
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Transport & Scrubber */}
      <div className="space-y-2.5 pt-2.5 border-t border-studio-border">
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
          className="relative h-1.5 rounded-full bg-studio-panel2 cursor-pointer"
        >
          <div className="h-full rounded-full bg-studio-accent" style={{ width: `${playheadPct}%` }} />
          <div
            className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-3 w-3 rounded-full bg-white shadow"
            style={{ left: `${playheadPct}%` }}
          />
        </div>

        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => onStepScene(-1)}
              aria-label="Previous scene"
              className="p-1.5 rounded-[6px] text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
            >
              <SkipBack className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onTogglePlay}
              aria-label={isPlaying ? "Pause preview" : "Play preview"}
              className="h-8 w-8 rounded-full bg-studio-text text-studio-bg hover:opacity-90 flex items-center justify-center"
            >
              {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 ml-0.5" />}
            </button>
            <button
              type="button"
              onClick={() => onStepScene(1)}
              aria-label="Next scene"
              className="p-1.5 rounded-[6px] text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
            >
              <SkipForward className="h-4 w-4" />
            </button>
          </div>

          <span className="text-[11px] font-mono text-studio-muted tabular-nums">
            {formatShortTime(playheadSec)} / {formatShortTime(effectiveDurationSec)}
          </span>
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px]">
          <button
            type="button"
            onClick={onToggleSafeZone}
            className={`inline-flex items-center gap-1.5 rounded-[6px] border px-2 py-1 font-medium transition-colors ${
              showSafeZone
                ? "border-studio-accent/50 bg-[#9B83FF]/12 text-studio-accent"
                : "border-studio-border bg-studio-panel2 text-studio-muted hover:text-studio-text"
            }`}
          >
            <Eye className="h-3 w-3" />
            <span>{showSafeZone ? "Hide Safe Zone" : "YouTube Safe Zone"}</span>
          </button>
          <span className="text-studio-subtle hidden sm:inline">Space to play</span>
        </div>
      </div>
    </section>
  );
}
