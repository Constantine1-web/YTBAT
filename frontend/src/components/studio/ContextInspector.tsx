"use client";

import React, { useState } from "react";
import {
  Check,
  ChevronDown,
  RotateCcw,
  Save,
  Search,
  Terminal,
  Upload,
  XCircle,
} from "lucide-react";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatShortTime, getMusicLicenseInfo } from "@/lib/status";
import type { SceneConsistencyResult } from "@/lib/consistency";
import type { MusicTrackItem } from "@/lib/types";

export type InspectorContext = "scene" | "captions" | "audio";

const CAMERA_CHOICES = [
  { value: "zoom_in", label: "Slow zoom in" },
  { value: "zoom_out", label: "Slow zoom out" },
  { value: "pan_left", label: "Pan left" },
  { value: "pan_right", label: "Pan right" },
  { value: "tilt_up", label: "Tilt up" },
  { value: "static", label: "Static" },
];

const TRANSITION_CHOICES = [
  { value: "crossfade", label: "Dissolve" },
  { value: "fade", label: "Fade" },
  { value: "slide_left", label: "Slide left" },
  { value: "slide_right", label: "Slide right" },
  { value: "wipe_left", label: "Wipe" },
  { value: "fade_black", label: "Fade to black" },
  { value: "cut", label: "Cut" },
];

const VISUAL_TYPE_OPTIONS = [
  "ai_video",
  "ai_image",
  "licensed_stock",
  "animated_map",
  "motion_graphic",
  "data_viz",
  "historical_illustration",
];

interface ContextInspectorProps {
  context: InspectorContext;
  onContextChange: (ctx: InspectorContext) => void;
  production: Record<string, any>;
  detail: Record<string, any>;
  selectedScene: Record<string, any> | null;
  selectedOffset?: { start: number; end: number; duration: number };
  sceneConsistency?: SceneConsistencyResult | null;
  rubricLabel?: string;
  sceneEdits: {
    prompt: string;
    onScreenText: string;
    camera: string;
    transition: string;
    visualType: string;
    duration: string;
  };
  onSceneEditChange: (field: keyof ContextInspectorProps["sceneEdits"], val: string) => void;
  onSaveScene: () => void;
  onRegenerateScene: () => void;
  sceneCandidates: Array<Record<string, any>>;
  candQuery: string;
  onCandQueryChange: (q: string) => void;
  searchingCands: boolean;
  onSearchCandidates: () => void;
  onSelectCandidate: (cand: Record<string, any>) => void;
  uploadingCustom: boolean;
  onUploadCustom: (file: File) => void;
  captions: Array<{ start: number; end: number; text: string }>;
  onCaptionsChange: (next: Array<{ start: number; end: number; text: string }>) => void;
  onSaveCaptions: () => void;
  musicLibrary: MusicTrackItem[];
  onSelectMusic: (id: string | null) => void;
  onRetryStep: () => void;
  onArchive: () => void;
  busy: boolean;
}

export function ContextInspector({
  context,
  onContextChange,
  production,
  detail,
  selectedScene,
  selectedOffset,
  sceneConsistency,
  rubricLabel,
  sceneEdits,
  onSceneEditChange,
  onSaveScene,
  onRegenerateScene,
  sceneCandidates,
  candQuery,
  onCandQueryChange,
  searchingCands,
  onSearchCandidates,
  onSelectCandidate,
  uploadingCustom,
  onUploadCustom,
  captions,
  onCaptionsChange,
  onSaveCaptions,
  musicLibrary,
  onSelectMusic,
  onRetryStep,
  onArchive,
  busy,
}: ContextInspectorProps) {
  const [uploadErr, setUploadErr] = useState<string | null>(null);
  const mediaSummary = detail.media_summary || {};
  const activeMusic = musicLibrary.find((m) => m.id === production.music_asset_id) || null;
  const musicInfo = activeMusic ? getMusicLicenseInfo(activeMusic) : null;

  const handleFileInput = (file: File) => {
    setUploadErr(null);
    if (file.size > 52_428_800) {
      setUploadErr("File exceeds the 50 MB limit. Compress it and try again.");
      return;
    }
    const ok = /\.(mp4|webm|mov|png|jpg|jpeg|webp)$/i.test(file.name) || file.type.startsWith("image/") || file.type.startsWith("video/");
    if (!ok) {
      setUploadErr("Supported formats: MP4, WebM, MOV, PNG, JPG, or WebP.");
      return;
    }
    onUploadCustom(file);
  };

  return (
    <section className="flex flex-col overflow-hidden h-full min-h-0 bg-studio-sidebar">
      {/* Contextual Switcher Header */}
      <div className="p-2 border-b border-studio-border flex items-center gap-1 bg-studio-panel2/40 shrink-0" role="tablist">
        {(
          [
            { id: "scene", label: "Scene" },
            { id: "captions", label: "Captions" },
            { id: "audio", label: "Audio" },
          ] as const
        ).map((t) => {
          const active = context === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onContextChange(t.id)}
              className={`flex-1 rounded-[6px] px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                active
                  ? "bg-[#7C6AE6]/20 text-studio-text border border-[#7C6AE6]/40"
                  : "border border-transparent text-studio-muted hover:text-studio-text"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {context === "scene" && (
          <>
            {!selectedScene ? (
              <p className="text-[12px] text-studio-subtle py-8 text-center">
                Select any scene from the timeline or Media Library to inspect and edit it.
              </p>
            ) : (
              <>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="text-[14px] font-semibold text-studio-text truncate">
                      Scene {String(selectedScene.scene_number).padStart(2, "0")}
                    </h2>
                    <p className="text-[11px] text-studio-muted">
                      {selectedOffset
                        ? `${formatShortTime(selectedOffset.start)}–${formatShortTime(selectedOffset.end)} · `
                        : ""}
                      {selectedScene.duration_sec}s
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 justify-end">
                    {selectedScene.visual_source_tier === "ai_generated" && (
                      <StatusBadge tone="purple">Original AI Art</StatusBadge>
                    )}
                    {selectedScene.visual_alignment && (
                      <StatusBadge
                        tone={
                          selectedScene.visual_alignment.aligned === false ||
                          (selectedScene.visual_alignment.match_score ?? 100) < 65
                            ? "yellow"
                            : "green"
                        }
                      >
                        {selectedScene.visual_alignment.match_score}% Match
                      </StatusBadge>
                    )}
                  </div>
                </div>

                {selectedScene.selected_asset_id && (
                  selectedScene.asset_type === "scene_video" || selectedScene.asset_type === "stock_video" ? (
                    <div className="h-36 rounded-[8px] overflow-hidden border border-studio-border bg-black">
                      <AuthorizedVideo
                        assetId={selectedScene.selected_asset_id}
                        controls
                        muted
                        playsInline
                        className="w-full h-full object-contain"
                      />
                    </div>
                  ) : (
                    <div className="h-32 rounded-[8px] overflow-hidden border border-studio-border bg-studio-bg">
                      <AuthorizedImage
                        assetId={selectedScene.selected_asset_id}
                        alt={`Scene ${selectedScene.scene_number}`}
                        className="w-full h-full object-cover"
                      />
                    </div>
                  )
                )}

                {sceneConsistency && (
                  <div className="studio-subcard p-3 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold text-studio-text">
                        Clip Consistency{rubricLabel ? ` · ${rubricLabel}` : ""}
                      </span>
                      <StatusBadge
                        tone={
                          sceneConsistency.verdict === "aligned"
                            ? "green"
                            : sceneConsistency.verdict === "review"
                              ? "yellow"
                              : sceneConsistency.verdict === "mismatch"
                                ? "red"
                                : "neutral"
                        }
                      >
                        {sceneConsistency.compositeScore !== null
                          ? `${sceneConsistency.compositeScore}% · ${sceneConsistency.suggestedAction}`
                          : "Pending"}
                      </StatusBadge>
                    </div>
                    <div className="grid grid-cols-3 gap-1.5 text-[10px] text-center">
                      <div className="rounded bg-studio-bg border border-studio-border py-1">
                        <div className="text-studio-text font-semibold font-mono">
                          {sceneConsistency.visionScore ?? "—"}
                        </div>
                        <div className="text-studio-subtle">Vision</div>
                      </div>
                      <div className="rounded bg-studio-bg border border-studio-border py-1">
                        <div className="text-studio-text font-semibold font-mono">
                          {sceneConsistency.lexicalScore}%
                        </div>
                        <div className="text-studio-subtle">Script sync</div>
                      </div>
                      <div className="rounded bg-studio-bg border border-studio-border py-1">
                        <div className="text-studio-text font-semibold font-mono">
                          {sceneConsistency.nicheFitScore}%
                        </div>
                        <div className="text-studio-subtle">Niche fit</div>
                      </div>
                    </div>
                    <p className="text-[11px] text-studio-muted leading-snug">
                      {sceneConsistency.reasons[0]}
                    </p>
                    {sceneConsistency.overlapKeywords.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {sceneConsistency.overlapKeywords.map((kw) => (
                          <span
                            key={kw}
                            className="rounded px-1.5 py-0.5 text-[9px] bg-[#4DD4A2]/10 border border-[#4DD4A2]/25 text-[#4DD4A2]"
                          >
                            {kw}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {selectedScene.narration_segment && (
                  <div className="studio-subcard p-3 text-[12px] text-studio-muted leading-relaxed">
                    <span className="block text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1">
                      Spoken narration
                    </span>
                    {selectedScene.narration_segment}
                  </div>
                )}

                <div>
                  <label className="block text-[11px] font-medium text-studio-subtle mb-1">
                    On-screen caption
                  </label>
                  <textarea
                    rows={2}
                    value={sceneEdits.onScreenText}
                    onChange={(e) => onSceneEditChange("onScreenText", e.target.value)}
                    placeholder="Short callout text..."
                    className="studio-input !text-[12px]"
                  />
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="block text-[10px] font-medium text-studio-subtle mb-1">Motion</label>
                    <select
                      value={sceneEdits.camera}
                      onChange={(e) => onSceneEditChange("camera", e.target.value)}
                      className="studio-input !text-[11px] !px-2"
                    >
                      {CAMERA_CHOICES.map((c) => (
                        <option key={c.value} value={c.value}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] font-medium text-studio-subtle mb-1">Transition</label>
                    <select
                      value={sceneEdits.transition}
                      onChange={(e) => onSceneEditChange("transition", e.target.value)}
                      className="studio-input !text-[11px] !px-2"
                    >
                      {TRANSITION_CHOICES.map((t) => (
                        <option key={t.value} value={t.value}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] font-medium text-studio-subtle mb-1">Seconds</label>
                    <input
                      type="number"
                      step="0.5"
                      min="1.5"
                      max="30"
                      value={sceneEdits.duration}
                      onChange={(e) => onSceneEditChange("duration", e.target.value)}
                      className="studio-input !text-[11px] !px-2 font-mono"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="primary"
                    size="sm"
                    loading={busy}
                    onClick={onSaveScene}
                    icon={<Save className="h-3.5 w-3.5" />}
                  >
                    Save Scene
                  </Button>
                  <Button
                    size="sm"
                    disabled={busy}
                    onClick={onRegenerateScene}
                    icon={<RotateCcw className="h-3.5 w-3.5" />}
                  >
                    Regenerate Original Visual
                  </Button>
                </div>

                {/* Visual Alternatives & Custom Upload */}
                <div className="pt-3 border-t border-studio-border space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <h3 className="text-[12px] font-semibold text-studio-text">Visual alternatives</h3>
                      <p className="text-[10px] text-studio-subtle">Max 50 MB · MP4, WebM, PNG, JPG, WebP</p>
                    </div>
                    <label className="studio-btn !py-1 !px-2.5 text-[11px] cursor-pointer">
                      <Upload className="h-3 w-3" />
                      <span>{uploadingCustom ? "Uploading..." : "Upload"}</span>
                      <input
                        type="file"
                        accept="image/*,video/*"
                        disabled={uploadingCustom}
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) handleFileInput(f);
                          e.currentTarget.value = "";
                        }}
                        className="hidden"
                      />
                    </label>
                  </div>

                  {uploadErr && <p className="text-[11px] text-studio-danger">{uploadErr}</p>}

                  <div className="flex gap-1.5">
                    <input
                      value={candQuery}
                      onChange={(e) => onCandQueryChange(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !searchingCands) onSearchCandidates();
                      }}
                      placeholder="Search replacement visuals..."
                      className="studio-input !py-1.5 !text-[12px] flex-1"
                    />
                    <Button
                      size="sm"
                      loading={searchingCands}
                      onClick={onSearchCandidates}
                      icon={<Search className="h-3 w-3" />}
                    >
                      Find
                    </Button>
                  </div>

                    {sceneCandidates.length === 0 && (
                      <p className="text-[10px] text-studio-subtle leading-relaxed">
                        Original AI zero-stock mode is active — external stock search returns empty by design. Use{" "}
                        <strong className="text-studio-text font-medium">Regenerate Original Visual</strong> or upload your own clip above.
                      </p>
                    )}

                    {sceneCandidates.length > 0 && (
                    <div className="grid grid-cols-2 gap-2">
                      {sceneCandidates.slice(0, 6).map((cand, idx) => (
                        <div key={idx} className="studio-subcard overflow-hidden flex flex-col">
                          <div className="h-20 bg-studio-bg overflow-hidden">
                            {cand.preview_url || cand.thumb_url ? (
                              <img
                                src={cand.preview_url || cand.thumb_url}
                                alt={cand.title || `Alternative ${idx + 1}`}
                                className="w-full h-full object-cover"
                              />
                            ) : (
                              <div className="w-full h-full flex items-center justify-center text-[10px] text-studio-subtle">
                                Option {idx + 1}
                              </div>
                            )}
                          </div>
                          <div className="p-2 flex-1 flex flex-col justify-between gap-1.5">
                            <div className="text-[10px] text-studio-text line-clamp-2 leading-snug">
                              {cand.title || `Alternative ${idx + 1}`}
                            </div>
                            <Button
                              size="sm"
                              disabled={busy}
                              onClick={() => onSelectCandidate(cand)}
                              className="w-full !py-1 !text-[10px]"
                            >
                              Use This Clip
                            </Button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}
          </>
        )}

        {context === "captions" && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-studio-text">Caption Inspector</h2>
              <StatusBadge tone="green">High contrast</StatusBadge>
            </div>
            <div className="studio-subcard p-3 space-y-1.5 text-[12px]">
              <div className="flex justify-between">
                <span className="text-studio-muted">Positioning</span>
                <span className="text-studio-text font-medium">Shorts safe zone</span>
              </div>
              <div className="flex justify-between">
                <span className="text-studio-muted">Word sync</span>
                <span className="text-studio-emerald font-medium">Automatic (Whisper)</span>
              </div>
              <p className="text-[11px] text-studio-subtle pt-1">
                Font family and outline styling are managed by the render pipeline for mobile readability.
              </p>
            </div>

            {captions.length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-4 text-center">No timed captions yet.</p>
            ) : (
              <div className="space-y-2">
                {captions.map((seg, idx) => (
                  <div key={idx} className="studio-subcard p-2 space-y-1">
                    <div className="text-[10px] font-mono text-studio-subtle">
                      {seg.start.toFixed(1)}s → {seg.end.toFixed(1)}s
                    </div>
                    <input
                      value={seg.text}
                      onChange={(e) => {
                        const next = [...captions];
                        next[idx] = { ...seg, text: e.target.value };
                        onCaptionsChange(next);
                      }}
                      className="studio-input !py-1 !text-[12px]"
                    />
                  </div>
                ))}
                <Button
                  variant="primary"
                  size="sm"
                  loading={busy}
                  onClick={onSaveCaptions}
                  icon={<Save className="h-3.5 w-3.5" />}
                  className="w-full"
                >
                  Save Captions
                </Button>
              </div>
            )}
          </div>
        )}

        {context === "audio" && (
          <div className="space-y-3.5">
            <h2 className="text-[14px] font-semibold text-studio-text">Audio Inspector</h2>
            <div className="studio-subcard p-3 space-y-2 text-[12px]">
              <div className="flex justify-between">
                <span className="text-studio-muted">Silence trimming</span>
                <span className="text-studio-emerald font-medium">Pause-preserving</span>
              </div>
              <div className="flex justify-between">
                <span className="text-studio-muted">Music ducking</span>
                <span className="text-studio-text font-medium">Sidechain auto</span>
              </div>
              <div className="flex justify-between">
                <span className="text-studio-muted">Transition SFX</span>
                <span className="text-studio-text font-medium">Auto-mixed</span>
              </div>
            </div>

            {mediaSummary.narration_asset_id && (
              <div className="studio-subcard p-3 space-y-1.5">
                <div className="text-[11px] font-semibold text-studio-text">Narration stem</div>
                <AuthorizedAudio assetId={mediaSummary.narration_asset_id} />
              </div>
            )}

            <div className="studio-subcard p-3 space-y-2">
              <div className="text-[11px] font-semibold text-studio-text">Background track</div>
              <select
                aria-label="Select background track"
                value={production.music_asset_id || ""}
                onChange={(e) => onSelectMusic(e.target.value || null)}
                className="studio-input !text-[12px]"
              >
                <option value="">— No music —</option>
                {musicLibrary.map((t) => {
                  const info = getMusicLicenseInfo(t);
                  return (
                    <option key={t.id} value={t.id}>
                      {t.storage_key.split("/").pop()} ({info.licenseName})
                    </option>
                  );
                })}
              </select>
              {musicInfo && (
                <div className="text-[11px] text-studio-muted">
                  License: <strong className="text-studio-text">{musicInfo.licenseName}</strong>
                  {musicInfo.requiresAttribution ? " · Attribution required in description." : " · No credit required."}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Collapsible Advanced Controls & History */}
        <details className="pt-3 border-t border-studio-border">
          <summary className="cursor-pointer inline-flex items-center gap-1.5 text-[11px] font-medium text-studio-subtle hover:text-studio-text">
            <ChevronDown className="h-3.5 w-3.5" />
            <span>Advanced diagnostics &amp; history</span>
          </summary>
          <div className="mt-3 space-y-3 text-[11px]">
            {selectedScene && (
              <div className="studio-subcard p-3 space-y-2">
                <div>
                  <label className="block text-[10px] text-studio-subtle mb-1">Generation prompt</label>
                  <textarea
                    rows={3}
                    value={sceneEdits.prompt}
                    onChange={(e) => onSceneEditChange("prompt", e.target.value)}
                    className="studio-input !text-[11px] font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-studio-subtle mb-1">Visual treatment</label>
                  <select
                    value={sceneEdits.visualType}
                    onChange={(e) => onSceneEditChange("visualType", e.target.value)}
                    className="studio-input !text-[11px]"
                  >
                    {VISUAL_TYPE_OPTIONS.map((v) => (
                      <option key={v} value={v}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
                <Button size="sm" disabled={busy} onClick={onSaveScene}>
                  Save prompt spec
                </Button>
              </div>
            )}

            <div className="studio-subcard p-3 space-y-1 font-mono">
              <div className="flex justify-between">
                <span className="text-studio-subtle">State</span>
                <span className="text-studio-text">{production.state}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-studio-subtle">Est. cost</span>
                <span className="text-studio-emerald">${Number(production.estimated_cost_usd || 0).toFixed(4)}</span>
              </div>
              {production.last_error && (
                <div className="text-studio-danger break-words pt-1">{production.last_error}</div>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              <Button size="sm" disabled={busy} onClick={onRetryStep} icon={<RotateCcw className="h-3 w-3" />}>
                Retry step
              </Button>
              {production.state !== "CANCELLED" && production.state !== "PUBLISHED" && (
                <Button
                  size="sm"
                  variant="danger"
                  disabled={busy}
                  onClick={onArchive}
                  icon={<XCircle className="h-3 w-3" />}
                >
                  Archive
                </Button>
              )}
            </div>

            {(detail.approvals || []).length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
                  Decision history
                </div>
                {detail.approvals.map((ap: any) => (
                  <div key={ap.id} className="flex items-center justify-between text-studio-muted">
                    <span className="inline-flex items-center gap-1">
                      <Check className="h-3 w-3 text-studio-emerald" />
                      {ap.stage} · {ap.decision}
                    </span>
                    <span>{ap.created_at ? new Date(ap.created_at).toLocaleDateString() : ""}</span>
                  </div>
                ))}
              </div>
            )}

            {(detail.agent_runs || []).length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle flex items-center gap-1">
                  <Terminal className="h-3 w-3" />
                  Worker logs ({detail.agent_runs.length})
                </div>
                <div className="max-h-36 overflow-y-auto space-y-1">
                  {detail.agent_runs.slice(0, 10).map((r: any) => (
                    <div key={r.id} className="studio-subcard px-2 py-1.5 font-mono text-[10px] flex justify-between">
                      <span className="text-studio-text truncate">{r.worker_name}</span>
                      <span className={r.status === "completed" ? "text-studio-emerald" : "text-studio-amber"}>
                        {r.status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </details>
      </div>
    </section>
  );
}
