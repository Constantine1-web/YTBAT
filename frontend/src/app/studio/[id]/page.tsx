"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Clapperboard,
  Eye,
  FileEdit,
  FileText,
  Film,
  Layers,
  Music2,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  SkipBack,
  SkipForward,
  Sparkles,
  Terminal,
  Volume2,
  XCircle,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { TimelineWaveform } from "@/components/studio/TimelineWaveform";

function formatTimecode(sec: number): string {
  const safe = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const mins = Math.floor(safe / 60);
  const secs = Math.floor(safe % 60);
  const frames = Math.floor((safe - Math.floor(safe)) * 30);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}:${String(frames).padStart(2, "0")}`;
}

const ACTIVE_PIPELINE_STATES = new Set([
  "IDEA_CREATED",
  "RESEARCHING",
  "EDITORIAL_EVALUATION",
  "SCRIPT_DEVELOPMENT",
  "STORYBOARD_GENERATION",
  "MEDIA_GENERATION",
  "AUDIO_PRODUCTION",
  "VIDEO_EDITING",
  "QUALITY_ASSURANCE",
  "YOUTUBE_PROCESSING",
]);

const CAMERA_OPTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up", "static"];
const TRANSITION_OPTIONS = ["cut", "crossfade", "fade", "slide_left", "slide_right", "wipe_left", "fade_black"];
const VISUAL_TYPE_OPTIONS = [
  "ai_video",
  "ai_image",
  "licensed_stock",
  "animated_map",
  "motion_graphic",
  "data_viz",
  "historical_illustration",
];

const SCORECARD_LABELS: Array<{ key: string; label: string; max: number }> = [
  { key: "original_editorial_angle", label: "Original Editorial Angle", max: 20 },
  { key: "research_quality", label: "Research Quality", max: 25 },
  { key: "original_narration_commentary", label: "Original Narration & Commentary", max: 20 },
  { key: "storytelling", label: "Storytelling", max: 15 },
  { key: "visual_audio_treatment", label: "Visual & Audio Treatment", max: 10 },
  { key: "distinction_from_previous", label: "Distinction From Previous Uploads", max: 10 },
];

function tierBadge(tier: string | undefined) {
  switch (tier) {
    case "ai_generated":
      return { label: "AI VISUAL", cls: "bg-purple-500/20 text-purple-300 border-purple-500/40" };
    case "stock_video":
      return { label: "STOCK VIDEO", cls: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40" };
    case "stock_photo":
      return { label: "STOCK PHOTO", cls: "bg-sky-500/20 text-sky-300 border-sky-500/40" };
    case "degraded_fallback_card":
      return { label: "FALLBACK CARD", cls: "bg-amber-500/20 text-amber-300 border-amber-500/50" };
    default:
      return { label: "PENDING", cls: "bg-slate-700/40 text-slate-400 border-slate-600/40" };
  }
}

export default function ProductionDetailPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [musicLibrary, setMusicLibrary] = useState<Array<Record<string, any>>>([]);
  const [leftTab, setLeftTab] = useState<"scenes" | "script" | "audio" | "evidence" | "logs">("scenes");
  const [monitorMode, setMonitorMode] = useState<"scene" | "final">("scene");
  const [showSafeZone, setShowSafeZone] = useState(true);
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);

  // Synced NLE monitor + timeline playhead state
  const monitorVideoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadSec, setPlayheadSec] = useState(0);
  const [mediaDurationSec, setMediaDurationSec] = useState(0);

  // Inline script editor state
  const [scriptHook, setScriptHook] = useState("");
  const [scriptContext, setScriptContext] = useState("");
  const [scriptDevelopment, setScriptDevelopment] = useState("");
  const [scriptFacts, setScriptFacts] = useState("");
  const [scriptConclusion, setScriptConclusion] = useState("");
  const [loadedScriptId, setLoadedScriptId] = useState<string | null>(null);

  // Scene editor form state
  const [editPrompt, setEditPrompt] = useState("");
  const [editOnScreenText, setEditOnScreenText] = useState("");
  const [editCamera, setEditCamera] = useState("zoom_in");
  const [editTransition, setEditTransition] = useState("crossfade");
  const [editVisualType, setEditVisualType] = useState("ai_image");
  const [editDuration, setEditDuration] = useState("5.0");

  // Editorial hold form state
  const [reviseTopic, setReviseTopic] = useState("");
  const [reviseAngle, setReviseAngle] = useState("");
  const [rerunResearch, setRerunResearch] = useState(false);
  const [overrideNotes, setOverrideNotes] = useState("");

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${params.id}`)
      .then((d) => {
        setDetail(d);
        setReviseTopic((prev) => prev || d.production.working_topic || "");
        const scenes: Array<Record<string, any>> = d.storyboard?.scenes || [];
        setSelectedSceneId((prev) => {
          if (prev && scenes.some((s) => s.id === prev)) return prev;
          return scenes[0]?.id ?? null;
        });
        if (!d.storyboard && d.production.final_video_asset_id) {
          setMonitorMode("final");
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load production."));
  }, [params.id]);

  useEffect(() => {
    load();
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library")
      .then(setMusicLibrary)
      .catch(() => null);
  }, [load]);

  // Adaptive live polling: fast 4s while running, 12s idle
  const currentState = detail?.production?.state;
  useEffect(() => {
    const intervalMs = currentState && ACTIVE_PIPELINE_STATES.has(currentState) ? 4000 : 12000;
    const timer = setInterval(load, intervalMs);
    return () => clearInterval(timer);
  }, [currentState, load]);

  const scenes: Array<Record<string, any>> = detail?.storyboard?.scenes || [];
  const selectedScene = scenes.find((s) => s.id === selectedSceneId) || scenes[0] || null;

  useEffect(() => {
    if (!selectedScene) return;
    setEditPrompt(selectedScene.generation_prompt || "");
    setEditOnScreenText(selectedScene.on_screen_text || "");
    setEditCamera(selectedScene.camera_direction || "zoom_in");
    setEditTransition(selectedScene.transition || "crossfade");
    setEditVisualType(selectedScene.visual_type || "ai_image");
    setEditDuration(String(selectedScene.duration_sec ?? 5.0));
  }, [selectedScene?.id]);

  // Populate inline Script Editor whenever active ScriptVersion changes
  const activeScriptForSync = detail?.scripts?.[0];
  useEffect(() => {
    if (!activeScriptForSync || activeScriptForSync.id === loadedScriptId) return;
    setScriptHook(activeScriptForSync.hook || "");
    setScriptContext(activeScriptForSync.context || "");
    setScriptDevelopment(activeScriptForSync.development || "");
    setScriptFacts(activeScriptForSync.supporting_facts || "");
    setScriptConclusion(activeScriptForSync.conclusion || "");
    setLoadedScriptId(activeScriptForSync.id);
  }, [activeScriptForSync?.id, loadedScriptId]);

  // Compute cumulative scene time offsets for timeline scrubbing & playhead sync
  const sceneOffsets = useMemo(() => {
    let cursor = 0;
    return scenes.map((sc) => {
      const dur = Number(sc.duration_sec || 5);
      const start = cursor;
      cursor += dur;
      return { id: sc.id as string, start, end: cursor, duration: dur };
    });
  }, [scenes]);

  const plannedTotalSec = sceneOffsets[sceneOffsets.length - 1]?.end || 1;
  const effectiveDurationSec =
    monitorMode === "final" && mediaDurationSec > 0
      ? mediaDurationSec
      : Number(detail?.production?.actual_duration_sec || plannedTotalSec) || 1;

  const seekTimeline = useCallback(
    (targetSec: number) => {
      const clamped = Math.max(0, Math.min(targetSec, effectiveDurationSec));
      setPlayheadSec(clamped);
      if (monitorVideoRef.current && Number.isFinite(monitorVideoRef.current.duration)) {
        monitorVideoRef.current.currentTime = Math.min(clamped, monitorVideoRef.current.duration);
      }
      const scale = plannedTotalSec / effectiveDurationSec;
      const mappedSec = clamped * scale;
      const hit = sceneOffsets.find((o) => mappedSec >= o.start && mappedSec < o.end) || sceneOffsets[sceneOffsets.length - 1];
      if (hit) setSelectedSceneId(hit.id);
    },
    [effectiveDurationSec, plannedTotalSec, sceneOffsets]
  );

  const togglePlayPause = useCallback(() => {
    const vid = monitorVideoRef.current;
    if (!vid) {
      if (detail?.production?.final_video_asset_id && monitorMode !== "final") {
        setMonitorMode("final");
      }
      return;
    }
    if (vid.paused) {
      vid.play().catch(() => null);
    } else {
      vid.pause();
    }
  }, [detail?.production?.final_video_asset_id, monitorMode]);

  const stepScene = useCallback(
    (delta: -1 | 1) => {
      if (scenes.length === 0) return;
      const idx = Math.max(0, scenes.findIndex((s) => s.id === selectedScene?.id));
      const nextIdx = Math.max(0, Math.min(scenes.length - 1, idx + delta));
      const target = scenes[nextIdx];
      if (!target) return;
      setSelectedSceneId(target.id);
      const offset = sceneOffsets[nextIdx];
      if (offset) {
        const mapped = (offset.start / plannedTotalSec) * effectiveDurationSec;
        setPlayheadSec(mapped);
        if (monitorMode === "final" && monitorVideoRef.current) {
          monitorVideoRef.current.currentTime = mapped;
        }
      }
    },
    [effectiveDurationSec, monitorMode, plannedTotalSec, sceneOffsets, scenes, selectedScene?.id]
  );

  // Space bar play/pause shortcut (ignored inside inputs/textareas)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code !== "Space") return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (e.target as HTMLElement | null)?.isContentEditable) {
        return;
      }
      e.preventDefault();
      togglePlayPause();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [togglePlayPause]);

  const runAction = async (fn: () => Promise<void>, successText: string) => {
    setBusy(true);
    setError(null);
    setMsg(null);
    try {
      await fn();
      setMsg(successText);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  if (error && !detail) {
    return <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/40 text-sm text-red-300">{error}</div>;
  }
  if (!detail) {
    return <div className="text-sm text-slate-400">Loading Production Studio NLE workbench...</div>;
  }

  const prod = detail.production;
  const activeScript = detail.scripts?.[0];
  const storyboard = detail.storyboard;
  const mediaSummary = detail.media_summary || {};
  const tierCounts = mediaSummary.counts || {};
  const fallbackCount = Number(tierCounts.degraded_fallback_card || 0);
  const totalScenes = Number(mediaSummary.total_scenes || scenes.length || 0);
  const totalTimelineSec = scenes.reduce((acc, sc) => acc + Number(sc.duration_sec || 5), 0) || 1;
  const isRunning = ACTIVE_PIPELINE_STATES.has(prod.state);
  const isEditorialHold = prod.state === "AWAITING_OWNER_ACTION" && !storyboard;
  const isStoryboardCheckpoint = prod.state === "AWAITING_OWNER_ACTION" && storyboard && !storyboard.owner_approved;
  const breakdown: Record<string, number> = prod.originality_breakdown || {};

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Studio Top Bar */}
      <div className="rounded-xl border border-studio-border bg-studio-surface p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono border ${
                isRunning
                  ? "bg-sky-500/15 border-sky-500/40 text-sky-300"
                  : prod.state === "FAILED" || prod.state === "BUDGET_EXCEEDED"
                    ? "bg-red-500/15 border-red-500/40 text-red-300"
                    : prod.state === "AWAITING_OWNER_ACTION"
                      ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                      : "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
              }`}
            >
              {isRunning && <span className="h-2 w-2 rounded-full bg-sky-400 animate-pulse" />}
              {prod.state}
            </span>
            <span className="text-xs font-mono text-slate-400">
              Originality: <strong className="text-white">{prod.originality_score ?? "—"}/100</strong>
            </span>
            <span className="text-xs font-mono text-slate-400">
              Est. Cost: <strong className="text-white">${Number(prod.estimated_cost_usd).toFixed(4)}</strong>
            </span>
            {prod.actual_duration_sec && (
              <span className="text-xs font-mono text-slate-400">
                Render: <strong className="text-white">{Number(prod.actual_duration_sec).toFixed(1)}s</strong>
              </span>
            )}
          </div>
          <h1 className="text-xl font-semibold text-white">{prod.title}</h1>
          <p className="text-xs text-slate-400">{prod.working_topic}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isStoryboardCheckpoint && (
            <>
              <button
                disabled={busy}
                onClick={() =>
                  runAction(
                    () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=false`, { method: "POST" }),
                    "Storyboard approved. Media generation, voice narration, captions, and FFmpeg assembly queued."
                  )
                }
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white disabled:opacity-50"
              >
                <CheckCircle2 className="h-4 w-4" />
                Approve Storyboard & Generate
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  runAction(
                    () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=true`, { method: "POST" }),
                    "Storyboard approved in mock dry-run mode."
                  )
                }
                className="px-3 py-2 rounded-lg border border-studio-border bg-studio-elevated text-xs text-slate-200 disabled:opacity-50"
              >
                Dry-Run (Mock)
              </button>
            </>
          )}

          {storyboard && prod.state !== "CANCELLED" && prod.state !== "PUBLISHED" && (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/rebuild-edit`, { method: "POST" }),
                  "Queued FFmpeg Rebuild Final Cut with your current scenes, audio, music, and captions."
                )
              }
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium disabled:opacity-50 ${
                mediaSummary.render_is_stale
                  ? "bg-amber-600 hover:bg-amber-500 text-white"
                  : "border border-studio-border bg-studio-elevated text-sky-300 hover:border-sky-500/50"
              }`}
            >
              <Clapperboard className="h-4 w-4" />
              {mediaSummary.render_is_stale ? "Rebuild Final Cut (Stale)" : "Rebuild Final Cut"}
            </button>
          )}

          {(prod.state === "FAILED" || prod.state === "PAUSED" || prod.state === "BUDGET_EXCEEDED") && (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/retry`, { method: "POST" }),
                  "Recovery retry queued."
                )
              }
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
            >
              <RotateCcw className="h-4 w-4" />
              Retry Stage
            </button>
          )}

          {(prod.state === "AWAITING_PRODUCTION_APPROVAL" ||
            prod.state === "APPROVED_FOR_UPLOAD" ||
            prod.state === "AWAITING_PUBLICATION_APPROVAL") && (
            <Link
              href="/review"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-studio-accent hover:bg-red-500 text-xs font-medium text-white"
            >
              Open in Review Queue
            </Link>
          )}

          {prod.state !== "CANCELLED" && prod.state !== "PUBLISHED" && (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () =>
                    apiRequest(`/api/v1/productions/${params.id}/cancel`, {
                      method: "POST",
                      body: JSON.stringify({ reason: "Cancelled from Production Studio" }),
                    }),
                  "Production cancelled."
                )
              }
              className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-red-500/30 bg-red-500/10 text-xs text-red-300 hover:bg-red-500/20"
            >
              <XCircle className="h-3.5 w-3.5" />
              Cancel
            </button>
          )}

          <button
            onClick={load}
            title="Refresh"
            className="p-2 rounded-lg border border-studio-border bg-studio-bg text-slate-300 hover:text-white"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Feedback & Error Banners */}
      {msg && (
        <div className="p-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-xs text-emerald-300">{msg}</div>
      )}
      {error && (
        <div className="p-3 rounded-lg border border-red-500/40 bg-red-500/10 text-xs text-red-300">{error}</div>
      )}
      {prod.last_error && (
        <div className="p-3 rounded-lg border border-red-500/40 bg-red-500/10 text-xs text-red-300 font-mono">
          Last Error: {prod.last_error}
        </div>
      )}

      {/* Degraded Fallback Transparency Banner */}
      {fallbackCount > 0 && (
        <div className="p-4 rounded-xl border border-amber-500/50 bg-amber-500/10 flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
            <div className="space-y-1 text-xs">
              <div className="font-semibold text-amber-200">
                Degraded Fallback Visuals Detected ({fallbackCount}/{totalScenes} scenes —{" "}
                {Math.round((mediaSummary.fallback_ratio || 0) * 100)}%)
              </div>
              <p className="text-amber-200/80">
                These scenes used static FFmpeg editorial cards rather than stock footage or AI visuals. Click any
                amber-badged scene below to inspect its prompt, refine visual keywords, regenerate it, and click{" "}
                <strong>Rebuild Final Cut</strong>.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-[11px] font-mono">
            <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
              Video: {tierCounts.stock_video || 0}
            </span>
            <span className="px-2 py-0.5 rounded bg-sky-500/20 text-sky-300">
              Photo: {tierCounts.stock_photo || 0}
            </span>
            <span className="px-2 py-0.5 rounded bg-purple-500/20 text-purple-300">
              AI: {tierCounts.ai_generated || 0}
            </span>
            <span className="px-2 py-0.5 rounded bg-amber-500/25 text-amber-200">
              Fallback: {fallbackCount}
            </span>
          </div>
        </div>
      )}

      {/* Editorial Hold Resolution Panel (when score < 80 and no storyboard yet) */}
      {isEditorialHold && (
        <div className="rounded-xl border border-amber-500/40 bg-studio-surface p-5 space-y-4">
          <div className="flex items-start gap-3">
            <ShieldAlert className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-sm font-semibold text-white">
                Editorial Originality Hold ({prod.originality_score ?? "—"}/100 — {prod.editorial_verdict})
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                {prod.paused_reason || "This topic scored below the internal 80/100 threshold. Strengthen the angle or explicitly override."}
              </p>
            </div>
          </div>

          {/* 6-Dimension Scorecard Bars */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {SCORECARD_LABELS.map(({ key, label, max }) => {
              const val = Number(breakdown[key] ?? 0);
              const pct = Math.min(100, Math.round((val / max) * 100));
              return (
                <div key={key} className="rounded-lg border border-studio-border bg-studio-bg p-3 space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-300">{label}</span>
                    <span className="font-mono text-white">
                      {val}/{max}
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${pct >= 80 ? "bg-emerald-500" : pct >= 60 ? "bg-amber-500" : "bg-red-500"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-2">
            <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-3">
              <div className="text-xs font-semibold text-white uppercase">Option A: Strengthen Angle & Re-Evaluate</div>
              <input
                value={reviseTopic}
                onChange={(e) => setReviseTopic(e.target.value)}
                placeholder="Refine working topic..."
                className="w-full rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
              />
              <textarea
                rows={2}
                value={reviseAngle}
                onChange={(e) => setReviseAngle(e.target.value)}
                placeholder="Write a sharper, distinctive investigative editorial angle..."
                className="w-full rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
              />
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={rerunResearch}
                  onChange={(e) => setRerunResearch(e.target.checked)}
                />
                Re-run Research Worker for fresh sources & claims
              </label>
              <button
                disabled={busy}
                onClick={() =>
                  runAction(
                    () =>
                      apiRequest(`/api/v1/productions/${params.id}/revise-editorial`, {
                        method: "POST",
                        body: JSON.stringify({
                          working_topic: reviseTopic,
                          editorial_angle: reviseAngle || undefined,
                          rerun_research: rerunResearch,
                        }),
                      }),
                    "Updated editorial angle and queued re-evaluation."
                  )
                }
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Revise Angle & Re-Evaluate
              </button>
            </div>

            <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-3">
              <div className="text-xs font-semibold text-white uppercase">Option B: Owner Override & Write Script</div>
              <textarea
                rows={3}
                value={overrideNotes}
                onChange={(e) => setOverrideNotes(e.target.value)}
                placeholder="Optional owner direction passed straight to Scriptwriter..."
                className="w-full rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
              />
              <button
                disabled={busy}
                onClick={() =>
                  runAction(
                    () =>
                      apiRequest(`/api/v1/productions/${params.id}/override-editorial`, {
                        method: "POST",
                        body: JSON.stringify({ notes: overrideNotes }),
                      }),
                    "Editorial hold overridden by owner. Script & Storyboard generation queued."
                  )
                }
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Override Hold & Proceed to Script
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MAIN NLE SPLIT WORKBENCH: Left Media/Scene Bin + Right 9:16 Preview Monitor & Inspector */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* LEFT BIN (7 cols) */}
        <div className="xl:col-span-7 rounded-xl border border-studio-border bg-studio-surface flex flex-col overflow-hidden">
          <div className="border-b border-studio-border px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 bg-studio-bg/50">
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { id: "scenes", label: `Scenes (${scenes.length})`, icon: Film },
                  { id: "script", label: `Script${activeScript ? ` v${activeScript.version_number}` : ""}`, icon: FileEdit },
                  { id: "audio", label: "Audio & Music", icon: Volume2 },
                  { id: "evidence", label: `Evidence (${detail.sources?.length || 0})`, icon: FileText },
                  { id: "logs", label: `Logs (${detail.agent_runs?.length || 0})`, icon: Terminal },
                ] as const
              ).map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  onClick={() => setLeftTab(id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                    leftTab === id
                      ? "bg-studio-accent text-white"
                      : "text-slate-400 hover:text-white hover:bg-studio-elevated"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="p-4 flex-1 max-h-[600px] overflow-y-auto">
            {leftTab === "scenes" && (
              <>
                {scenes.length === 0 ? (
                  <div className="py-12 text-center text-xs text-slate-500">
                    Storyboard scenes have not been generated yet.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                    {scenes.map((sc) => {
                      const badge = tierBadge(sc.visual_source_tier);
                      const isSel = selectedScene?.id === sc.id;
                      const isVideo = sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
                      return (
                        <button
                          key={sc.id}
                          type="button"
                          onClick={() => {
                            setSelectedSceneId(sc.id);
                            setMonitorMode("scene");
                          }}
                          className={`text-left rounded-xl border overflow-hidden transition-all flex flex-col ${
                            isSel
                              ? "border-studio-accent ring-2 ring-studio-accent/40 bg-studio-elevated"
                              : "border-studio-border bg-studio-bg hover:border-slate-500"
                          }`}
                        >
                          <div className="relative w-full aspect-[9/12] bg-black overflow-hidden">
                            {sc.selected_asset_id ? (
                              isVideo ? (
                                <AuthorizedVideo
                                  assetId={sc.selected_asset_id}
                                  className="w-full h-full object-cover"
                                />
                              ) : (
                                <AuthorizedImage
                                  assetId={sc.selected_asset_id}
                                  alt={`Scene ${sc.scene_number}`}
                                  className="w-full h-full object-cover"
                                />
                              )
                            ) : (
                              <div className="w-full h-full flex flex-col items-center justify-center p-3 text-center">
                                <Layers className="h-6 w-6 text-slate-600 mb-1.5" />
                                <span className="text-[11px] font-mono text-slate-400">{sc.status}</span>
                              </div>
                            )}
                            <span className="absolute top-2 left-2 px-2 py-0.5 rounded bg-black/75 text-[10px] font-mono text-white">
                              SC {String(sc.scene_number).padStart(2, "0")} • {sc.duration_sec}s
                            </span>
                            <span
                              className={`absolute top-2 right-2 px-1.5 py-0.5 rounded border text-[9px] font-mono ${badge.cls}`}
                            >
                              {badge.label}
                            </span>
                          </div>
                          <div className="p-2.5 space-y-1">
                            <div className="text-[11px] text-slate-200 line-clamp-2">{sc.narration_segment}</div>
                            <div className="text-[10px] font-mono text-slate-500 flex items-center justify-between">
                              <span>{sc.camera_direction}</span>
                              <span>{sc.transition}</span>
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </>
            )}

            {leftTab === "script" && (
              <div className="space-y-3 text-xs">
                {(() => {
                  const combined = [scriptHook, scriptContext, scriptDevelopment, scriptFacts, scriptConclusion]
                    .map((s) => s.trim())
                    .filter(Boolean)
                    .join(" ");
                  const words = combined ? combined.split(/\s+/).length : 0;
                  const estSec = Math.round(Math.max(10, words / 2.4));
                  return (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-studio-border bg-studio-bg px-3 py-2">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-white">
                          {activeScript ? `Active Script v${activeScript.version_number}` : "New Manual Script"}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-studio-elevated font-mono text-[10px] text-slate-300">
                          {words} words • ~{estSec}s spoken
                        </span>
                      </div>
                      <span className="text-[11px] text-slate-400">
                        Saving creates v{(activeScript?.version_number || 0) + 1} (history preserved)
                      </span>
                    </div>
                  );
                })()}

                {(
                  [
                    { label: "1. Opening Hook (0–3s)", value: scriptHook, setter: setScriptHook, rows: 2 },
                    { label: "2. Context", value: scriptContext, setter: setScriptContext, rows: 2 },
                    { label: "3. Core Development", value: scriptDevelopment, setter: setScriptDevelopment, rows: 3 },
                    { label: "4. Supporting Facts & Evidence", value: scriptFacts, setter: setScriptFacts, rows: 3 },
                    { label: "5. Memorable Conclusion", value: scriptConclusion, setter: setScriptConclusion, rows: 2 },
                  ] as const
                ).map((field) => (
                  <div key={field.label}>
                    <label className="text-[10px] font-mono uppercase tracking-wider text-slate-400 block mb-1">
                      {field.label}
                    </label>
                    <textarea
                      rows={field.rows}
                      value={field.value}
                      onChange={(e) => field.setter(e.target.value)}
                      placeholder={`Write ${field.label.toLowerCase()}...`}
                      className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white focus:border-sky-500/60 focus:outline-none"
                    />
                  </div>
                ))}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <button
                    disabled={busy || !scriptHook.trim()}
                    onClick={() =>
                      runAction(async () => {
                        await apiRequest(`/api/v1/productions/${params.id}/script`, {
                          method: "PATCH",
                          body: JSON.stringify({
                            hook: scriptHook,
                            context: scriptContext,
                            development: scriptDevelopment,
                            supporting_facts: scriptFacts,
                            conclusion: scriptConclusion,
                          }),
                        });
                        setLoadedScriptId(null);
                      }, "Saved new active ScriptVersion. Click Rebuild Final Cut to re-synthesize narration & captions with the updated script.")
                    }
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-studio-accent hover:bg-red-500 text-xs font-medium text-white disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save New Script Version
                  </button>
                  <span className="text-[11px] text-slate-500">
                    {detail.scripts?.length || 0} saved version{(detail.scripts?.length || 0) === 1 ? "" : "s"}
                  </span>
                </div>
              </div>
            )}

            {leftTab === "audio" && (
              <div className="space-y-4">
                <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-2">
                  <div className="text-xs font-semibold text-white uppercase flex items-center gap-2">
                    <Volume2 className="h-4 w-4 text-sky-400" />
                    Clean Narration Audio (TTS)
                  </div>
                  {mediaSummary.narration_asset_id ? (
                    <AuthorizedAudio assetId={mediaSummary.narration_asset_id} />
                  ) : (
                    <p className="text-xs text-slate-500">Narration not synthesized yet.</p>
                  )}
                </div>

                <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-2">
                  <div className="text-xs font-semibold text-white uppercase flex items-center gap-2">
                    <Music2 className="h-4 w-4 text-emerald-400" />
                    Mixed Master (Narration + Sidechain-Ducked Music)
                  </div>
                  {mediaSummary.mixed_audio_asset_id ? (
                    <AuthorizedAudio assetId={mediaSummary.mixed_audio_asset_id} />
                  ) : (
                    <p className="text-xs text-slate-500">
                      No mixed master yet (either audio stage has not run or no background music was linked).
                    </p>
                  )}
                </div>

                <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-semibold text-white uppercase">Background Music Track</div>
                    {mediaSummary.music_track && (
                      <span className="text-[11px] font-mono text-emerald-300">
                        {mediaSummary.music_track.license_name} ({mediaSummary.music_track.licensor_name})
                      </span>
                    )}
                  </div>
                  {mediaSummary.music_asset_id && <AuthorizedAudio assetId={mediaSummary.music_asset_id} />}
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={prod.music_asset_id || ""}
                      onChange={(e) => {
                        const val = e.target.value || null;
                        runAction(
                          () =>
                            apiRequest(`/api/v1/productions/${params.id}/music`, {
                              method: "PATCH",
                              body: JSON.stringify({ music_asset_id: val }),
                            }),
                          val
                            ? "Updated production background music track. Click Rebuild Final Cut to re-mix."
                            : "Cleared background music track."
                        );
                      }}
                      className="flex-1 rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
                    >
                      <option value="">— No background music selected —</option>
                      {musicLibrary.map((t: any) => (
                        <option key={t.id} value={t.id}>
                          {t.storage_key?.split("/").pop() || t.id} ({t.rights?.license_name || "licensed"})
                        </option>
                      ))}
                    </select>
                    <Link
                      href="/settings"
                      className="px-3 py-1.5 rounded border border-studio-border text-xs text-sky-300 hover:bg-studio-elevated"
                    >
                      Browse Openverse Music
                    </Link>
                  </div>
                </div>
              </div>
            )}

            {leftTab === "evidence" && (
              <div className="space-y-4 text-xs">
                {/* 6-Dimension Originality Scorecard */}
                {Object.keys(breakdown).length > 0 && (
                  <div className="space-y-2">
                    <div className="font-semibold text-white uppercase">Originality Scorecard ({prod.originality_score}/100)</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {SCORECARD_LABELS.map(({ key, label, max }) => {
                        const val = Number(breakdown[key] ?? 0);
                        return (
                          <div key={key} className="rounded border border-studio-border bg-studio-bg p-2.5 flex justify-between">
                            <span className="text-slate-300">{label}</span>
                            <span className="font-mono text-white">
                              {val}/{max}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Active Script */}
                <div className="rounded-lg border border-studio-border bg-studio-bg p-3 space-y-1.5">
                  <div className="font-semibold text-white uppercase">
                    Active Script {activeScript ? `(v${activeScript.version_number} • ~${activeScript.estimated_duration_sec}s)` : ""}
                  </div>
                  {activeScript ? (
                    <div className="space-y-1 text-slate-300">
                      <p><strong className="text-white">Hook:</strong> {activeScript.hook}</p>
                      <p><strong className="text-white">Context:</strong> {activeScript.context}</p>
                      <p><strong className="text-white">Development:</strong> {activeScript.development}</p>
                      <p><strong className="text-white">Facts:</strong> {activeScript.supporting_facts}</p>
                      <p><strong className="text-white">Conclusion:</strong> {activeScript.conclusion}</p>
                    </div>
                  ) : (
                    <p className="text-slate-500">Not generated yet.</p>
                  )}
                </div>

                {/* Factual Claims */}
                <div className="space-y-2">
                  <div className="font-semibold text-white uppercase">Extracted Factual Claims ({detail.claims?.length || 0})</div>
                  {(detail.claims || []).map((c: any) => (
                    <div key={c.id} className="rounded border border-studio-border bg-studio-bg p-2.5 space-y-1">
                      <div className="flex items-center gap-2">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-mono uppercase ${
                            c.verification_status === "verified"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-amber-500/20 text-amber-300"
                          }`}
                        >
                          {c.verification_status} ({c.confidence}%)
                        </span>
                      </div>
                      <p className="text-slate-200">{c.claim_text}</p>
                    </div>
                  ))}
                </div>

                {/* Research Sources */}
                <div className="space-y-2">
                  <div className="font-semibold text-white uppercase">Research Sources ({detail.sources?.length || 0})</div>
                  {(detail.sources || []).map((s: any) => (
                    <div key={s.id} className="rounded border border-studio-border bg-studio-bg p-2.5 space-y-1">
                      <div className="font-medium text-white">{s.title}</div>
                      <a href={s.url} target="_blank" rel="noreferrer" className="text-studio-sky underline break-all">
                        {s.url}
                      </a>
                      <div className="text-slate-400">Tier: {s.source_tier} • Credibility: {s.credibility_score}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {leftTab === "logs" && (
              <div className="space-y-2">
                {(detail.agent_runs || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No worker runs logged yet.</p>
                ) : (
                  (detail.agent_runs || []).map((r: any) => (
                    <div key={r.id} className="rounded-lg border border-studio-border bg-studio-bg p-3 text-xs space-y-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-white">
                          {r.worker_name} <span className="text-slate-400">({r.stage})</span>
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded font-mono text-[10px] ${
                            r.status === "completed"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : r.status === "failed"
                                ? "bg-red-500/20 text-red-300"
                                : "bg-sky-500/20 text-sky-300"
                          }`}
                        >
                          {r.status}
                        </span>
                      </div>
                      <div className="text-[11px] font-mono text-slate-400">
                        Provider: {r.provider || "—"} • Model: {r.model || "—"} •{" "}
                        {new Date(r.started_at).toLocaleTimeString()}
                      </div>
                      {r.error_message && <div className="text-red-300 font-mono">{r.error_message}</div>}
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        {/* RIGHT 9:16 PREVIEW MONITOR & SCENE INSPECTOR (5 cols) */}
        <div className="xl:col-span-5 rounded-xl border border-studio-border bg-studio-surface flex flex-col overflow-hidden">
          <div className="border-b border-studio-border px-4 py-2.5 flex items-center justify-between bg-studio-bg/50">
            <div className="flex items-center gap-1.5">
              <button
                onClick={() => setMonitorMode("scene")}
                className={`px-3 py-1 rounded-lg text-xs font-medium ${
                  monitorMode === "scene" ? "bg-studio-elevated text-white border border-studio-border" : "text-slate-400"
                }`}
              >
                {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")}` : "Scene Monitor"}
              </button>
              <button
                onClick={() => setMonitorMode("final")}
                className={`px-3 py-1 rounded-lg text-xs font-medium ${
                  monitorMode === "final" ? "bg-studio-elevated text-white border border-studio-border" : "text-slate-400"
                }`}
              >
                Final Cut {mediaSummary.render_is_stale ? "• Stale" : ""}
              </button>
            </div>
            <button
              type="button"
              onClick={() => setShowSafeZone((v) => !v)}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-[11px] font-mono border ${
                showSafeZone
                  ? "border-sky-500/40 bg-sky-500/10 text-sky-300"
                  : "border-studio-border text-slate-400"
              }`}
            >
              <Eye className="h-3 w-3" />
              Shorts Safe Zone
            </button>
          </div>

          <div className="p-4 space-y-3.5">
            {/* 9:16 Vertical Monitor */}
            <div className="flex flex-col items-center gap-2.5">
              <div className="relative w-56 aspect-[9/16] rounded-xl overflow-hidden border border-studio-border bg-black shadow-2xl shadow-black/60">
                {monitorMode === "final" ? (
                  prod.final_video_asset_id ? (
                    <AuthorizedVideo
                      assetId={prod.final_video_asset_id}
                      videoRef={monitorVideoRef}
                      controls={false}
                      onLoadedMetadata={(e) => setMediaDurationSec(e.currentTarget.duration || 0)}
                      onTimeUpdate={(e) => {
                        const t = e.currentTarget.currentTime;
                        setPlayheadSec(t);
                        if (e.currentTarget.duration > 0) {
                          const mapped = (t / e.currentTarget.duration) * plannedTotalSec;
                          const hit = sceneOffsets.find((o) => mapped >= o.start && mapped < o.end);
                          if (hit && hit.id !== selectedSceneId) setSelectedSceneId(hit.id);
                        }
                      }}
                      onPlay={() => setIsPlaying(true)}
                      onPause={() => setIsPlaying(false)}
                      onEnded={() => setIsPlaying(false)}
                      className="w-full h-full object-contain bg-black cursor-pointer"
                    />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center p-4 text-center text-xs text-slate-500">
                      Final 9:16 Short has not been rendered yet.
                    </div>
                  )
                ) : selectedScene?.selected_asset_id ? (
                  selectedScene.asset_type === "scene_video" || selectedScene.asset_type === "stock_video" ? (
                    <AuthorizedVideo
                      assetId={selectedScene.selected_asset_id}
                      videoRef={monitorVideoRef}
                      controls={false}
                      onPlay={() => setIsPlaying(true)}
                      onPause={() => setIsPlaying(false)}
                      onEnded={() => setIsPlaying(false)}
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
                  <div className="w-full h-full flex items-center justify-center p-4 text-center text-xs text-slate-500">
                    {selectedScene
                      ? `Scene ${selectedScene.scene_number} media not generated yet.`
                      : "Select a scene to preview."}
                  </div>
                )}

                {/* Subtle Format Pill */}
                <span className="pointer-events-none absolute top-2 left-2 px-1.5 py-0.5 rounded bg-black/70 border border-white/10 text-[9px] font-mono text-slate-200">
                  9:16 • 1080×1920
                </span>

                {/* Toggleable YouTube Shorts Safe-Zone Guide */}
                {showSafeZone && (
                  <div className="pointer-events-none absolute inset-0">
                    <div className="h-[15%] border-b border-dashed border-sky-400/50 bg-sky-500/5 flex items-end justify-center pb-0.5">
                      <span className="text-[8px] font-mono text-sky-300/80">TOP UI ZONE</span>
                    </div>
                    <div className="absolute right-0 top-[42%] bottom-[22%] w-[16%] border-l border-dashed border-sky-400/50 bg-sky-500/5" />
                    <div className="absolute bottom-0 inset-x-0 h-[20%] border-t border-dashed border-amber-400/60 bg-amber-500/10 flex items-start justify-center pt-0.5">
                      <span className="text-[8px] font-mono text-amber-300/90">SHORTS TITLE / UI OVERLAY</span>
                    </div>
                  </div>
                )}
              </div>

              {/* NLE Transport Bar */}
              <div className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 flex items-center justify-between gap-2">
                <div className="text-[11px] font-mono text-slate-300 tabular-nums">
                  {formatTimecode(playheadSec)} <span className="text-slate-600">/</span>{" "}
                  <span className="text-slate-400">{formatTimecode(effectiveDurationSec)}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => stepScene(-1)}
                    title="Previous Scene"
                    className="p-1.5 rounded-md border border-studio-border bg-studio-surface text-slate-300 hover:text-white"
                  >
                    <SkipBack className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={togglePlayPause}
                    title="Play / Pause (Space)"
                    className="p-1.5 rounded-md bg-studio-accent hover:bg-red-500 text-white"
                  >
                    {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => stepScene(1)}
                    title="Next Scene"
                    className="p-1.5 rounded-md border border-studio-border bg-studio-surface text-slate-300 hover:text-white"
                  >
                    <SkipForward className="h-3.5 w-3.5" />
                  </button>
                </div>
                <span className="text-[10px] font-mono text-slate-500 hidden sm:inline">Space: Play</span>
              </div>
            </div>

            {/* Inline Scene Inspector (wired to PATCH /scenes/{scene_id} + Regenerate) */}
            {selectedScene && (
              <div className="rounded-lg border border-studio-border bg-studio-bg p-3.5 space-y-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div className="font-semibold text-white">
                    Scene {String(selectedScene.scene_number).padStart(2, "0")} Inspector
                  </div>
                  <span className="text-[10px] font-mono text-slate-400">
                    {selectedScene.asset_provider || "ungenerated"} • regens: {selectedScene.regen_count}
                  </span>
                </div>

                <div>
                  <label className="text-[10px] uppercase text-slate-400 block mb-1">Visual Generation / Search Prompt</label>
                  <textarea
                    rows={3}
                    value={editPrompt}
                    onChange={(e) => setEditPrompt(e.target.value)}
                    className="w-full rounded border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-[10px] uppercase text-slate-400 block mb-1">On-Screen Text</label>
                    <input
                      value={editOnScreenText}
                      onChange={(e) => setEditOnScreenText(e.target.value)}
                      placeholder="Optional callout..."
                      className="w-full rounded border border-studio-border bg-studio-surface px-2.5 py-1 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="text-[10px] uppercase text-slate-400 block mb-1">Duration (sec)</label>
                    <input
                      type="number"
                      step="0.5"
                      min="1.5"
                      max="30"
                      value={editDuration}
                      onChange={(e) => setEditDuration(e.target.value)}
                      className="w-full rounded border border-studio-border bg-studio-surface px-2.5 py-1 text-xs text-white"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="text-[10px] uppercase text-slate-400 block mb-1">Camera</label>
                    <select
                      value={editCamera}
                      onChange={(e) => setEditCamera(e.target.value)}
                      className="w-full rounded border border-studio-border bg-studio-surface px-2 py-1 text-xs text-white"
                    >
                      {CAMERA_OPTIONS.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-[10px] uppercase text-slate-400 block mb-1">Transition</label>
                    <select
                      value={editTransition}
                      onChange={(e) => setEditTransition(e.target.value)}
                      className="w-full rounded border border-studio-border bg-studio-surface px-2 py-1 text-xs text-white"
                    >
                      {TRANSITION_OPTIONS.map((t) => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-[10px] uppercase text-slate-400 block mb-1">Visual Type</label>
                    <select
                      value={editVisualType}
                      onChange={(e) => setEditVisualType(e.target.value)}
                      className="w-full rounded border border-studio-border bg-studio-surface px-2 py-1 text-xs text-white"
                    >
                      {VISUAL_TYPE_OPTIONS.map((v) => (
                        <option key={v} value={v}>{v}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    disabled={busy}
                    onClick={() =>
                      runAction(
                        () =>
                          apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}`, {
                            method: "PATCH",
                            body: JSON.stringify({
                              generation_prompt: editPrompt,
                              on_screen_text: editOnScreenText || null,
                              camera_direction: editCamera,
                              transition: editTransition,
                              visual_type: editVisualType,
                              duration_sec: Number(editDuration) || 5.0,
                            }),
                          }),
                        `Saved Scene ${selectedScene.scene_number} specification.`
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-elevated border border-studio-border hover:border-slate-500 text-xs text-white"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save Scene
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      runAction(
                        () =>
                          apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/regenerate`, {
                            method: "POST",
                          }),
                        `Queued regeneration for Scene ${selectedScene.scene_number}. Once ready, click Rebuild Final Cut.`
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Regenerate Scene
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* BOTTOM MULTI-TRACK INTERACTIVE TIMELINE */}
      {scenes.length > 0 && (
        <div className="rounded-xl border border-studio-border bg-studio-surface p-4 space-y-3 shadow-lg shadow-black/30">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="text-xs font-semibold text-white uppercase tracking-wider">
                Multi-Track Production Timeline
              </span>
              <span className="px-2 py-0.5 rounded bg-studio-bg border border-studio-border text-[10px] font-mono text-slate-300">
                {effectiveDurationSec.toFixed(1)}s • {scenes.length} clips
              </span>
            </div>
            <div className="text-[11px] font-mono text-slate-400">
              Click ruler to scrub playhead • Click clip to inspect scene • Amber = Fallback Card
            </div>
          </div>

          {/* Interactive Timecode Ruler */}
          <div className="grid grid-cols-12 items-center gap-2">
            <div className="col-span-2 text-[10px] font-mono text-slate-500 uppercase">TIMECODE</div>
            <div
              role="slider"
              aria-label="Timeline scrub bar"
              aria-valuemin={0}
              aria-valuemax={Math.round(effectiveDurationSec)}
              aria-valuenow={Math.round(playheadSec)}
              tabIndex={0}
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                seekTimeline(ratio * effectiveDurationSec);
              }}
              className="col-span-10 relative h-6 rounded bg-studio-bg border border-studio-border cursor-ew-resize select-none overflow-hidden"
            >
              <div className="absolute inset-0 flex items-center justify-between px-2 text-[9px] font-mono text-slate-500 pointer-events-none">
                {[0, 0.25, 0.5, 0.75, 1].map((frac) => (
                  <span key={frac}>{formatTimecode(frac * effectiveDurationSec).slice(0, 5)}</span>
                ))}
              </div>
              <div
                className="absolute top-0 bottom-0 w-0.5 bg-studio-accent shadow-[0_0_8px_rgba(239,68,68,0.9)] pointer-events-none"
                style={{ left: `${Math.min(100, (playheadSec / effectiveDurationSec) * 100)}%` }}
              />
            </div>
          </div>

          {/* Multi-track lanes with synced vertical playhead overlay */}
          <div className="relative space-y-2">
            {/* Track 1: Captions */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 text-[11px] font-mono text-slate-400">T1 CAPTIONS</div>
              <div className="col-span-10 relative h-8 rounded-md bg-indigo-500/15 border border-indigo-500/35 px-3 flex items-center justify-between text-[11px] text-indigo-200 overflow-hidden">
                <span className="truncate">
                  {prod.captions_asset_id ? "Synchronized Shorts Karaoke Captions (.ASS)" : "Pending caption alignment"}
                </span>
                <Link href="/review" className="shrink-0 px-2 py-0.5 rounded bg-indigo-950/70 border border-indigo-500/35 text-[10px] text-indigo-200 hover:text-white">
                  Edit Beats
                </Link>
                <div
                  className="pointer-events-none absolute top-0 bottom-0 w-px bg-studio-accent/80"
                  style={{ left: `${Math.min(100, (playheadSec / effectiveDurationSec) * 100)}%` }}
                />
              </div>
            </div>

            {/* Track 2: Video / Scene Clips with transition markers */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 text-[11px] font-mono text-slate-400">V1 VIDEO CLIPS</div>
              <div className="col-span-10 relative flex items-center gap-1 overflow-x-auto pb-1">
                {scenes.map((sc, idx) => {
                  const widthPct = Math.max(10, Math.round((Number(sc.duration_sec || 5) / totalTimelineSec) * 100));
                  const isSel = selectedScene?.id === sc.id;
                  const tierBorder =
                    sc.visual_source_tier === "degraded_fallback_card"
                      ? "border-amber-500/70 bg-amber-500/15"
                      : sc.visual_source_tier === "stock_video" || sc.visual_source_tier === "stock_photo"
                        ? "border-emerald-500/50 bg-emerald-500/10"
                        : sc.visual_source_tier === "ai_generated"
                          ? "border-purple-500/50 bg-purple-500/15"
                          : "border-studio-border bg-studio-bg";
                  return (
                    <React.Fragment key={sc.id}>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedSceneId(sc.id);
                          setMonitorMode("scene");
                          const off = sceneOffsets[idx];
                          if (off) setPlayheadSec((off.start / plannedTotalSec) * effectiveDurationSec);
                        }}
                        style={{ width: `${widthPct}%`, minWidth: "88px" }}
                        className={`h-14 rounded-md border px-2 py-1 text-left transition-all shrink-0 flex flex-col justify-between ${tierBorder} ${
                          isSel ? "ring-2 ring-studio-accent shadow-md shadow-red-500/15" : "opacity-85 hover:opacity-100"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[10px] font-mono text-white font-semibold">
                            SC {String(sc.scene_number).padStart(2, "0")}
                          </span>
                          <span className="text-[9px] font-mono text-slate-300">{sc.duration_sec}s</span>
                        </div>
                        <div className="text-[9px] text-slate-300 truncate">
                          {sc.on_screen_text || sc.narration_segment}
                        </div>
                      </button>
                      {idx < scenes.length - 1 && (
                        <span
                          title={`Transition: ${sc.transition}`}
                          className="shrink-0 px-1 py-0.5 rounded bg-studio-elevated border border-studio-border text-[8px] font-mono text-slate-400"
                        >
                          {sc.transition === "cut" ? "|" : "⋈"}
                        </span>
                      )}
                    </React.Fragment>
                  );
                })}
                <div
                  className="pointer-events-none absolute top-0 bottom-1 w-0.5 bg-studio-accent/90 shadow-[0_0_6px_rgba(239,68,68,0.85)]"
                  style={{ left: `${Math.min(100, (playheadSec / effectiveDurationSec) * 100)}%` }}
                />
              </div>
            </div>

            {/* Track 3: Narration Audio Waveform */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 text-[11px] font-mono text-slate-400">A1 NARRATION</div>
              <div className="col-span-10 relative">
                <TimelineWaveform
                  seed={String(mediaSummary.narration_asset_id || prod.id || "voice")}
                  active={Boolean(mediaSummary.narration_asset_id)}
                  tone="emerald"
                  label={
                    mediaSummary.narration_asset_id
                      ? "Narration Voice Track Ready (Edge / Google TTS)"
                      : "Pending TTS voice synthesis"
                  }
                  actionLabel="Listen"
                  onAction={() => setLeftTab("audio")}
                />
                <div
                  className="pointer-events-none absolute top-0 bottom-0 w-px bg-studio-accent/80 z-20"
                  style={{ left: `${Math.min(100, (playheadSec / effectiveDurationSec) * 100)}%` }}
                />
              </div>
            </div>

            {/* Track 4: Background Music Waveform */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 text-[11px] font-mono text-slate-400">A2 MUSIC BED</div>
              <div className="col-span-10 relative">
                <TimelineWaveform
                  seed={String(mediaSummary.music_asset_id || "music-bed")}
                  active={Boolean(mediaSummary.music_asset_id)}
                  tone="sky"
                  label={
                    mediaSummary.music_track
                      ? `${mediaSummary.music_track.license_name} • ${mediaSummary.music_track.licensor_name}`
                      : "No licensed background music track linked"
                  }
                  actionLabel="Change Track"
                  onAction={() => setLeftTab("audio")}
                />
                <div
                  className="pointer-events-none absolute top-0 bottom-0 w-px bg-studio-accent/80 z-20"
                  style={{ left: `${Math.min(100, (playheadSec / effectiveDurationSec) * 100)}%` }}
                />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
