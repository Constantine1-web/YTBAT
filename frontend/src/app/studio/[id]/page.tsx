"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  Clapperboard,
  Eye,
  EyeOff,
  FileEdit,
  Film,
  Layers,
  Mic,
  Minus,
  Music2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  ShieldAlert,
  ShieldCheck,
  SkipBack,
  SkipForward,
  SlidersHorizontal,
  Sparkles,
  Terminal,
  Type,
  Upload,
  Volume2,
  XCircle,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { TimelineWaveform } from "@/components/studio/TimelineWaveform";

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

type ToolRailId = "media" | "ai_tools" | "script" | "text" | "motion" | "audio" | "evidence";
type MediaFilter = "all" | "video" | "images" | "audio" | "fallback";

function formatTimecode(sec: number): string {
  const safe = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const mins = Math.floor(safe / 60);
  const secs = Math.floor(safe % 60);
  const frames = Math.floor((safe - Math.floor(safe)) * 30);
  return `00:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}:${String(frames).padStart(2, "0")}`;
}

function formatShortDur(sec: number): string {
  const safe = Math.max(0, Math.round(Number(sec) || 0));
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function tierBadge(tier: string | undefined) {
  switch (tier) {
    case "ai_generated":
      return { label: "AI", cls: "bg-violet-500/25 text-violet-200 border-violet-400/40" };
    case "stock_video":
      return { label: "VIDEO", cls: "bg-emerald-500/25 text-emerald-200 border-emerald-400/40" };
    case "stock_photo":
      return { label: "PHOTO", cls: "bg-sky-500/25 text-sky-200 border-sky-400/40" };
    case "degraded_fallback_card":
      return { label: "FALLBACK", cls: "bg-amber-500/30 text-amber-200 border-amber-400/55" };
    default:
      return { label: "PENDING", cls: "bg-slate-700/50 text-slate-300 border-slate-600/50" };
  }
}

export default function ProductionDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();

  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [allProductions, setAllProductions] = useState<Array<Record<string, any>>>([]);
  const [musicLibrary, setMusicLibrary] = useState<Array<Record<string, any>>>([]);

  // NovaCut-style tool rail & media bin filter state
  const [activeTool, setActiveTool] = useState<ToolRailId>("media");
  const [mediaFilter, setMediaFilter] = useState<MediaFilter>("all");
  const [mediaSearch, setMediaSearch] = useState("");
  const [monitorMode, setMonitorMode] = useState<"scene" | "final">("scene");
  const [showSafeZone, setShowSafeZone] = useState(true);
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);
  const [timelineZoom, setTimelineZoom] = useState(100);
  const [showTextTrack, setShowTextTrack] = useState(true);
  const [showVideoTrack, setShowVideoTrack] = useState(true);

  // Synced NLE monitor + timeline playhead state
  const monitorVideoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadSec, setPlayheadSec] = useState(0);
  const [mediaDurationSec, setMediaDurationSec] = useState(0);

  // Scene editor state (shared by Text + Motion tools)
  const [editPrompt, setEditPrompt] = useState("");
  const [editOnScreenText, setEditOnScreenText] = useState("");
  const [editCamera, setEditCamera] = useState("zoom_in");
  const [editTransition, setEditTransition] = useState("crossfade");
  const [editVisualType, setEditVisualType] = useState("ai_image");
  const [editDuration, setEditDuration] = useState("5.0");

  // Inline script editor state
  const [scriptHook, setScriptHook] = useState("");
  const [scriptContext, setScriptContext] = useState("");
  const [scriptDevelopment, setScriptDevelopment] = useState("");
  const [scriptFacts, setScriptFacts] = useState("");
  const [scriptConclusion, setScriptConclusion] = useState("");
  const [loadedScriptId, setLoadedScriptId] = useState<string | null>(null);

  // Editorial hold form state
  const [reviseTopic, setReviseTopic] = useState("");
  const [reviseAngle, setReviseAngle] = useState("");
  const [rerunResearch, setRerunResearch] = useState(false);
  const [overrideNotes, setOverrideNotes] = useState("");

  // Wave A: Scene Visual Swapper & Custom Upload state
  const [candQuery, setCandQuery] = useState("");
  const [sceneCandidates, setSceneCandidates] = useState<Array<Record<string, any>>>([]);
  const [searchingCands, setSearchingCands] = useState(false);
  const [uploadingCustomScene, setUploadingCustomScene] = useState(false);

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${params.id}`)
      .then((d) => {
        setDetail(d);
        setReviseTopic((prev) => prev || d.production.working_topic || "");
        const loadedScenes: Array<Record<string, any>> = d.storyboard?.scenes || [];
        setSelectedSceneId((prev) => {
          if (prev && loadedScenes.some((s) => s.id === prev)) return prev;
          return loadedScenes[0]?.id ?? null;
        });
        if (!d.storyboard && d.production.final_video_asset_id) {
          setMonitorMode("final");
        }
        if (d.production.state === "AWAITING_OWNER_ACTION" && !d.storyboard) {
          setActiveTool((cur) => (cur === "media" ? "ai_tools" : cur));
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load production."));
  }, [params.id]);

  useEffect(() => {
    load();
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library")
      .then(setMusicLibrary)
      .catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/productions")
      .then(setAllProductions)
      .catch(() => null);
  }, [load]);

  // Adaptive live polling: 4s while running, 12s idle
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

  const playheadPct = Math.min(100, Math.max(0, (playheadSec / effectiveDurationSec) * 100));

  const seekTimeline = useCallback(
    (targetSec: number) => {
      const clamped = Math.max(0, Math.min(targetSec, effectiveDurationSec));
      setPlayheadSec(clamped);
      if (monitorVideoRef.current && Number.isFinite(monitorVideoRef.current.duration)) {
        monitorVideoRef.current.currentTime = Math.min(clamped, monitorVideoRef.current.duration);
      }
      const scale = plannedTotalSec / effectiveDurationSec;
      const mappedSec = clamped * scale;
      const hit =
        sceneOffsets.find((o) => mappedSec >= o.start && mappedSec < o.end) || sceneOffsets[sceneOffsets.length - 1];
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

  // Space bar play/pause shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code !== "Space") return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        (e.target as HTMLElement | null)?.isContentEditable
      ) {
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
    return (
      <div className="min-h-screen bg-studio-bg p-6 flex items-center justify-center">
        <div className="max-w-md w-full p-5 rounded-xl bg-red-500/10 border border-red-500/40 text-sm text-red-200 space-y-3">
          <div>{error}</div>
          <Link href="/studio" className="inline-flex items-center gap-1.5 text-xs text-violet-300 underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Production Studio
          </Link>
        </div>
      </div>
    );
  }
  if (!detail) {
    return (
      <div className="min-h-screen bg-studio-bg flex items-center justify-center text-sm text-slate-400">
        Loading YouTube Automation NLE Studio...
      </div>
    );
  }

  const prod = detail.production;
  const activeScript = detail.scripts?.[0];
  const storyboard = detail.storyboard;
  const mediaSummary = detail.media_summary || {};
  const tierCounts = mediaSummary.counts || {};
  const fallbackCount = Number(tierCounts.degraded_fallback_card || 0);
  const totalScenes = Number(mediaSummary.total_scenes || scenes.length || 0);
  const isRunning = ACTIVE_PIPELINE_STATES.has(prod.state);
  const isEditorialHold = prod.state === "AWAITING_OWNER_ACTION" && !storyboard;
  const isStoryboardCheckpoint = prod.state === "AWAITING_OWNER_ACTION" && storyboard && !storyboard.owner_approved;
  const breakdown: Record<string, number> = prod.originality_breakdown || {};

  // Filter scenes for Project Media bin
  const filteredScenes = scenes.filter((sc) => {
    const q = mediaSearch.trim().toLowerCase();
    if (q) {
      const hay = `${sc.scene_number} ${sc.narration_segment || ""} ${sc.generation_prompt || ""} ${sc.on_screen_text || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    if (mediaFilter === "audio") return false;
    if (mediaFilter === "video") return sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
    if (mediaFilter === "images") return sc.asset_type !== "scene_video" && sc.asset_type !== "stock_video";
    if (mediaFilter === "fallback") return sc.visual_source_tier === "degraded_fallback_card";
    return true;
  });

  const showAudioCards = mediaFilter === "all" || mediaFilter === "audio";

  const saveSelectedScene = () => {
    if (!selectedScene) return;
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
      `Saved Scene ${selectedScene.scene_number}. Click Rebuild Final Cut to apply changes to the render.`
    );
  };

  const regenerateSelectedScene = () => {
    if (!selectedScene) return;
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/regenerate`, {
          method: "POST",
        }),
      `Queued regeneration for Scene ${selectedScene.scene_number}. Once ready, click Rebuild Final Cut.`
    );
  };

  const handleSearchSceneCandidates = async () => {
    if (!selectedScene) return;
    setSearchingCands(true);
    setError(null);
    try {
      const qParam = candQuery.trim() ? `?q=${encodeURIComponent(candQuery.trim())}&limit=6` : "?limit=6";
      const res = await apiRequest<Array<Record<string, any>>>(
        `/api/v1/productions/${params.id}/scenes/${selectedScene.id}/candidates${qParam}`
      );
      setSceneCandidates(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to fetch visual candidates.");
    } finally {
      setSearchingCands(false);
    }
  };

  const handleSelectCandidate = (candidate: Record<string, any>) => {
    if (!selectedScene) return;
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/select-candidate`, {
          method: "POST",
          body: JSON.stringify({ candidate, use_mock: false }),
        }),
      `Swapped visual on Scene ${selectedScene.scene_number}. Click Re-Render Final Short to apply it to your video.`
    );
    setSceneCandidates([]);
  };

  const handleUploadCustomScene = async (file: File) => {
    if (!selectedScene) return;
    setUploadingCustomScene(true);
    setError(null);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/upload`, {
        method: "POST",
        body: fd,
      });
      setMsg(`Uploaded custom clip "${file.name}" onto Scene ${selectedScene.scene_number}. Click Re-Render Final Short to apply.`);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Custom scene upload failed.");
    } finally {
      setUploadingCustomScene(false);
    }
  };

  const RAIL_ITEMS: Array<{ id: ToolRailId; label: string; icon: React.ComponentType<{ className?: string }>; alert?: boolean }> = [
    { id: "media", label: "Media", icon: Film },
    { id: "ai_tools", label: "AI Tools", icon: Sparkles, alert: isEditorialHold || fallbackCount > 0 },
    { id: "script", label: "Script", icon: FileEdit },
    { id: "text", label: "Text", icon: Type },
    { id: "motion", label: "Motion", icon: SlidersHorizontal },
    { id: "audio", label: "Audio", icon: Music2 },
    { id: "evidence", label: "Sources", icon: ShieldCheck },
  ];

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden bg-studio-bg text-slate-100 flex flex-col">
      {/* 1. NOVACUT-STYLE TOP STUDIO MENUBAR */}
      <header className="h-12 shrink-0 bg-studio-surface border-b border-studio-border px-3 flex items-center justify-between gap-3">
        {/* Left: Brand + Quick Workspace Links + Live Sync */}
        <div className="flex items-center gap-3 min-w-0">
          <Link
            href="/studio"
            title="Back to Productions"
            className="flex items-center gap-2 group shrink-0"
          >
            <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-violet-500/30">
              <Clapperboard className="h-4 w-4" />
            </div>
            <span className="text-xs font-semibold tracking-tight text-white group-hover:text-violet-300 transition-colors hidden sm:inline">
              YTBAT Studio
            </span>
          </Link>

          <nav className="hidden md:flex items-center gap-1 text-[11px] text-slate-400">
            <Link href="/" className="px-2 py-1 rounded hover:bg-studio-elevated hover:text-white transition-colors">
              Overview
            </Link>
            <Link href="/planner" className="px-2 py-1 rounded hover:bg-studio-elevated hover:text-white transition-colors">
              Planner
            </Link>
            <Link href="/review" className="px-2 py-1 rounded hover:bg-studio-elevated hover:text-white transition-colors">
              Review
            </Link>
            <Link href="/settings" className="px-2 py-1 rounded hover:bg-studio-elevated hover:text-white transition-colors">
              Settings
            </Link>
          </nav>

          <span
            className={`hidden xl:inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-mono border ${
              isRunning
                ? "bg-sky-500/15 border-sky-500/35 text-sky-300"
                : prod.state === "FAILED" || prod.state === "BUDGET_EXCEEDED"
                  ? "bg-red-500/15 border-red-500/40 text-red-300"
                  : prod.state === "AWAITING_OWNER_ACTION"
                    ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                    : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                isRunning ? "bg-sky-400 animate-pulse" : prod.state === "FAILED" ? "bg-red-400" : "bg-emerald-400"
              }`}
            />
            {prod.state}
          </span>
        </div>

        {/* Center: Production Project Switcher (like "Cinematic Journey v") */}
        <div className="flex items-center gap-1.5 max-w-[260px] sm:max-w-[340px] min-w-0">
          {allProductions.length > 1 ? (
            <div className="relative w-full">
              <select
                aria-label="Switch production project"
                value={prod.id}
                onChange={(e) => router.push(`/studio/${e.target.value}`)}
                className="w-full appearance-none bg-studio-elevated/70 hover:bg-studio-elevated border border-studio-border/80 rounded-lg pl-3 pr-7 py-1 text-xs font-medium text-white truncate cursor-pointer focus:outline-none focus:border-studio-accent"
              >
                {allProductions.map((p) => (
                  <option key={p.id} value={p.id} className="bg-studio-surface text-white">
                    {p.title}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none h-3.5 w-3.5 text-slate-400 absolute right-2 top-1/2 -translate-y-1/2" />
            </div>
          ) : (
            <span className="text-xs font-medium text-white truncate">{prod.title}</span>
          )}
        </div>

        {/* Right: Cost/Score + Rebuild + Primary Purple Export / Approve CTA */}
        <div className="flex items-center gap-2 shrink-0">
          <span className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-studio-elevated border border-studio-border text-[11px] font-mono text-slate-300">
            <span className="text-violet-300">{prod.originality_score ?? "—"}/100</span>
            <span className="text-slate-600">•</span>
            <span>${Number(prod.estimated_cost_usd).toFixed(2)}</span>
          </span>

          {(prod.state === "FAILED" || prod.state === "PAUSED" || prod.state === "BUDGET_EXCEEDED") && (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/retry`, { method: "POST" }),
                  "Recovery retry queued."
                )
              }
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Retry
            </button>
          )}

          {storyboard && prod.state !== "CANCELLED" && prod.state !== "PUBLISHED" && (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/rebuild-edit`, { method: "POST" }),
                  "Queued FFmpeg Rebuild Final Cut."
                )
              }
              className={`hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors disabled:opacity-50 ${
                mediaSummary.render_is_stale
                  ? "bg-amber-600 hover:bg-amber-500 text-white"
                  : "border border-studio-border bg-studio-elevated hover:border-violet-400/50 text-slate-200"
              }`}
            >
              <Clapperboard className="h-3.5 w-3.5" />
              {mediaSummary.render_is_stale ? "Rebuild (Stale)" : "Rebuild"}
            </button>
          )}

          {isStoryboardCheckpoint ? (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=false`, { method: "POST" }),
                  "Storyboard approved. Media generation, voice narration, captions & FFmpeg render queued."
                )
              }
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Generate Short
            </button>
          ) : (
            <Link
              href="/review"
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25 transition-colors"
            >
              Export
            </Link>
          )}

          <button
            onClick={load}
            title="Refresh production state"
            className="p-1.5 rounded-lg border border-studio-border bg-studio-bg text-slate-400 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      {/* Slim Inline Notification Strip (only when feedback/error/editorial hold exists) */}
      {(msg || error || prod.last_error) && (
        <div className="shrink-0 px-3 py-1.5 border-b border-studio-border bg-[#151324] flex flex-wrap items-center justify-between gap-2 text-xs">
          {msg && <span className="text-emerald-300">{msg}</span>}
          {error && <span className="text-red-300">{error}</span>}
          {prod.last_error && <span className="text-red-300 font-mono truncate">Last Error: {prod.last_error}</span>}
          <button onClick={() => { setMsg(null); setError(null); }} className="text-[11px] text-slate-400 hover:text-white ml-auto">
            Dismiss
          </button>
        </div>
      )}

      {/* 2. MIDDLE STUDIO CANVAS: Slim Icon Rail + Left Media/Tool Panel + Right Preview Monitor */}
      <div className="flex-1 min-h-0 flex flex-col lg:flex-row overflow-hidden">
        {/* SLIM LEFT ICON TOOL RAIL (matches NovaCut 68px vertical bar) */}
        <aside className="w-full lg:w-[68px] shrink-0 bg-studio-surface border-b lg:border-b-0 lg:border-r border-studio-border flex lg:flex-col items-center gap-1 p-1.5 overflow-x-auto">
          {RAIL_ITEMS.map(({ id, label, icon: Icon, alert }) => {
            const active = activeTool === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTool(id)}
                className={`relative w-14 lg:w-full py-2 px-1 rounded-xl flex flex-col items-center justify-center gap-1 transition-all shrink-0 ${
                  active
                    ? "bg-studio-accent/20 text-violet-200 border border-studio-accent/45 shadow-inner shadow-violet-500/20"
                    : "text-slate-400 hover:text-slate-200 hover:bg-studio-elevated/60 border border-transparent"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-violet-300" : ""}`} />
                <span className="text-[10px] font-medium leading-none">{label}</span>
                {alert && (
                  <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-amber-400 ring-2 ring-studio-surface" />
                )}
              </button>
            );
          })}
        </aside>

        {/* CENTER-LEFT TOOL / PROJECT MEDIA BIN */}
        <section className="w-full lg:w-[44%] xl:w-[42%] shrink-0 bg-[#100F1B] border-b lg:border-b-0 lg:border-r border-studio-border flex flex-col min-h-0 max-h-[500px] lg:max-h-none">
          {/* TOOL 1: PROJECT MEDIA BIN (NovaCut default view) */}
          {activeTool === "media" && (
            <>
              <div className="p-3.5 border-b border-studio-border/80 space-y-3 shrink-0">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-white">Project Media</h2>
                  <span className="text-[11px] font-mono text-slate-400">
                    {totalScenes} scenes {fallbackCount > 0 ? `• ${fallbackCount} fallback` : ""}
                  </span>
                </div>

                {/* Search + Purple Upload/Action button (NovaCut signature row) */}
                <div className="flex items-center gap-2">
                  <div className="relative flex-1">
                    <Search className="h-3.5 w-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      value={mediaSearch}
                      onChange={(e) => setMediaSearch(e.target.value)}
                      placeholder="Search scenes, prompts, text..."
                      className="w-full rounded-lg border border-studio-border bg-studio-bg pl-8 pr-3 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-studio-accent focus:outline-none"
                    />
                  </div>
                  <Link
                    href="/settings"
                    title="Upload royalty-free music in Settings"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-medium text-white shadow-md shadow-violet-500/20 shrink-0"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Upload
                  </Link>
                </div>

                {/* Filter Tabs: All | Video | Audio | Images | Fallback */}
                <div className="flex items-center gap-3 text-xs border-b border-studio-border/50 pb-1">
                  {(
                    [
                      { id: "all", label: "All" },
                      { id: "video", label: "Video" },
                      { id: "audio", label: "Audio" },
                      { id: "images", label: "Images" },
                      ...(fallbackCount > 0 ? [{ id: "fallback" as const, label: `Fallback (${fallbackCount})` }] : []),
                    ] as Array<{ id: MediaFilter; label: string }>
                  ).map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setMediaFilter(f.id)}
                      className={`pb-1.5 -mb-[5px] border-b-2 transition-colors ${
                        mediaFilter === f.id
                          ? "border-studio-accent text-violet-300 font-medium"
                          : "border-transparent text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* 3-Column Visual Media Grid */}
              <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
                {fallbackCount > 0 && (
                  <div className="p-2.5 rounded-lg border border-amber-500/45 bg-amber-500/10 flex items-center justify-between gap-2 text-[11px] text-amber-200">
                    <span className="flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                      {fallbackCount}/{totalScenes} scenes used fallback editorial cards.
                    </span>
                    <button
                      onClick={() => setActiveTool("motion")}
                      className="underline text-amber-100 shrink-0"
                    >
                      Refine & Regen
                    </button>
                  </div>
                )}

                {scenes.length === 0 && !mediaSummary.narration_asset_id ? (
                  <div className="py-16 text-center space-y-2">
                    <Layers className="h-7 w-7 text-slate-600 mx-auto" />
                    <p className="text-xs text-slate-400">
                      {isEditorialHold
                        ? "Paused on Editorial Hold — open AI Tools on the left rail to revise or override."
                        : "Storyboard scenes will appear here once generated."}
                    </p>
                  </div>
                ) : (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                    {filteredScenes.map((sc, idx) => {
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
                            const off = sceneOffsets[idx];
                            if (off) setPlayheadSec((off.start / plannedTotalSec) * effectiveDurationSec);
                          }}
                          className={`group text-left rounded-xl border overflow-hidden transition-all bg-studio-surface ${
                            isSel
                              ? "border-studio-accent ring-2 ring-studio-accent/45 shadow-lg shadow-violet-500/15"
                              : "border-studio-border/80 hover:border-violet-400/50"
                          }`}
                        >
                          <div className="relative w-full aspect-[4/3] bg-black overflow-hidden">
                            {sc.selected_asset_id ? (
                              isVideo ? (
                                <AuthorizedVideo
                                  assetId={sc.selected_asset_id}
                                  controls={false}
                                  className="w-full h-full object-cover"
                                />
                              ) : (
                                <AuthorizedImage
                                  assetId={sc.selected_asset_id}
                                  alt={`Scene ${sc.scene_number}`}
                                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                                />
                              )
                            ) : (
                              <div className="w-full h-full flex flex-col items-center justify-center p-2 text-center bg-studio-bg">
                                <Layers className="h-5 w-5 text-slate-600 mb-1" />
                                <span className="text-[10px] font-mono text-slate-500">{sc.status}</span>
                              </div>
                            )}
                            <span
                              className={`absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded border text-[9px] font-mono backdrop-blur-sm ${badge.cls}`}
                            >
                              {badge.label}
                            </span>
                            {sc.visual_alignment && (
                              <span
                                title={sc.visual_alignment.reason || ""}
                                className={`absolute top-1.5 right-1.5 px-1.5 py-0.5 rounded border text-[9px] font-mono backdrop-blur-sm ${
                                  sc.visual_alignment.aligned
                                    ? "bg-emerald-500/20 text-emerald-200 border-emerald-400/40"
                                    : "bg-red-500/30 text-red-200 border-red-400/50"
                                }`}
                              >
                                {sc.visual_alignment.match_score}%
                              </span>
                            )}
                            <span className="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/75 text-[10px] font-mono text-white">
                              {formatShortDur(sc.duration_sec)}
                            </span>
                          </div>
                          <div className="px-2 py-1.5 flex items-center justify-between gap-1">
                            <span className="text-[11px] font-medium text-slate-200 truncate">
                              Scene_{String(sc.scene_number).padStart(2, "0")}.{isVideo ? "mp4" : "jpg"}
                            </span>
                          </div>
                        </button>
                      );
                    })}

                    {/* Signature Purple Audio Cards in Media Grid (like Inspiring Ambient.mp3) */}
                    {showAudioCards && mediaSummary.narration_asset_id && (
                      <button
                        type="button"
                        onClick={() => setActiveTool("audio")}
                        className="text-left rounded-xl border border-studio-border/80 hover:border-violet-400/60 overflow-hidden bg-studio-surface transition-all"
                      >
                        <div className="relative w-full aspect-[4/3] bg-gradient-to-br from-emerald-900/60 via-teal-900/40 to-studio-elevated flex items-center justify-center">
                          <Mic className="h-7 w-7 text-emerald-300" />
                          <span className="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/70 text-[10px] font-mono text-white">
                            {formatShortDur(effectiveDurationSec)}
                          </span>
                        </div>
                        <div className="px-2 py-1.5 text-[11px] font-medium text-slate-200 truncate">
                          Narration_Voice.mp3
                        </div>
                      </button>
                    )}

                    {showAudioCards && (
                      <button
                        type="button"
                        onClick={() => setActiveTool("audio")}
                        className="text-left rounded-xl border border-studio-border/80 hover:border-violet-400/60 overflow-hidden bg-studio-surface transition-all"
                      >
                        <div className="relative w-full aspect-[4/3] bg-gradient-to-br from-violet-800/60 via-indigo-900/50 to-studio-elevated flex items-center justify-center">
                          <Music2 className="h-7 w-7 text-violet-300" />
                          <span className="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/70 text-[10px] font-mono text-white">
                            {mediaSummary.music_track ? "LIC" : "NONE"}
                          </span>
                        </div>
                        <div className="px-2 py-1.5 text-[11px] font-medium text-slate-200 truncate">
                          {mediaSummary.music_track?.licensor_name || "Select_Music.mp3"}
                        </div>
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* Compact Selected Scene Footer Strip */}
              {selectedScene && (
                <div className="shrink-0 px-3.5 py-2 border-t border-studio-border/80 bg-studio-surface/90 flex items-center justify-between gap-2 text-[11px]">
                  <span className="text-slate-300 truncate">
                    <strong className="text-white">SC {String(selectedScene.scene_number).padStart(2, "0")}:</strong>{" "}
                    {selectedScene.narration_segment}
                  </span>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      onClick={() => setActiveTool("motion")}
                      className="px-2 py-1 rounded-md border border-studio-border bg-studio-elevated hover:border-violet-400/50 text-slate-200"
                    >
                      Edit
                    </button>
                    <button
                      disabled={busy}
                      onClick={regenerateSelectedScene}
                      className="px-2 py-1 rounded-md bg-studio-accent/25 border border-studio-accent/50 hover:bg-studio-accent/40 text-violet-200"
                    >
                      Regen
                    </button>
                  </div>
                </div>
              )}
            </>
          )}

          {/* TOOL 2: AI TOOLS (Editorial Hold, 6-Dimension Scorecard, Storyboard Dry-Run, Worker Logs) */}
          {activeTool === "ai_tools" && (
            <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-white flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-violet-400" /> AI Editorial & Edit Director
                </h2>
                <div className="flex items-center gap-2">
                  {storyboard && (
                    <button
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () =>
                            apiRequest(`/api/v1/productions/${params.id}/ai-optimize-edit`, {
                              method: "POST",
                              body: JSON.stringify({ re_render: true, use_mock: false }),
                            }),
                          "Smart AI Edit Director optimized clips, safe-zone captions, audio & YouTube policy; re-render queued if audio exists."
                        )
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-studio-accent hover:bg-violet-500 text-[11px] font-semibold text-white disabled:opacity-50"
                    >
                      <Sparkles className="h-3 w-3" />
                      AI Optimize & Re-Edit
                    </button>
                  )}
                  {isStoryboardCheckpoint && (
                    <button
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=true`, { method: "POST" }),
                          "Storyboard approved in mock dry-run mode."
                        )
                      }
                      className="px-2.5 py-1 rounded-md border border-studio-border bg-studio-elevated text-[11px] text-slate-200"
                    >
                      Dry-Run (Mock)
                    </button>
                  )}
                </div>
              </div>

              {/* Smart AI Editing Director Telemetry */}
              {detail.latest_ai_edit_report && (
                <div className="rounded-xl border border-violet-500/35 bg-studio-surface p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-white">
                      Smart AI Edit Critic ({detail.latest_ai_edit_report.overall_score ?? "—"}/100)
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-mono ${
                        detail.latest_ai_edit_report.youtube_policy_clear
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-red-500/20 text-red-300"
                      }`}
                    >
                      {detail.latest_ai_edit_report.youtube_policy_clear ? "YOUTUBE POLICY CLEAR" : "POLICY REVIEW NEEDED"}
                    </span>
                  </div>
                  <div className="grid grid-cols-5 gap-1.5">
                    {(
                      [
                        { key: "hook", label: "Hook" },
                        { key: "pacing", label: "Pacing" },
                        { key: "captions", label: "Captions" },
                        { key: "audio", label: "Audio" },
                        { key: "policy_safety", label: "Policy" },
                      ] as const
                    ).map((m) => (
                      <div key={m.key} className="rounded border border-studio-border bg-studio-bg p-1.5 text-center">
                        <div className="text-[10px] text-slate-400">{m.label}</div>
                        <div className="text-xs font-mono font-semibold text-white">
                          {detail.latest_ai_edit_report.scores?.[m.key] ?? "—"}
                        </div>
                      </div>
                    ))}
                  </div>
                  {detail.latest_ai_edit_report.caption_style?.placement_note && (
                    <div className="text-[11px] font-mono text-violet-200 bg-studio-bg border border-studio-border rounded px-2.5 py-1.5">
                      {detail.latest_ai_edit_report.caption_style.placement_note}
                    </div>
                  )}
                  {detail.latest_ai_edit_report.director_notes && (
                    <p className="text-[11px] text-slate-300">{detail.latest_ai_edit_report.director_notes}</p>
                  )}
                  {Array.isArray(detail.latest_ai_edit_report.changes_applied) &&
                    detail.latest_ai_edit_report.changes_applied.length > 0 && (
                      <ul className="space-y-1 text-[11px] text-emerald-300 font-mono">
                        {detail.latest_ai_edit_report.changes_applied.map((chg: string, idx: number) => (
                          <li key={idx}>• {chg}</li>
                        ))}
                      </ul>
                    )}
                </div>
              )}

              {/* Editorial Originality Scorecard */}
              {Object.keys(breakdown).length > 0 && (
                <div className="rounded-xl border border-studio-border bg-studio-surface p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">
                      Originality Scorecard ({prod.originality_score ?? "—"}/100)
                    </span>
                    <span className="text-[10px] font-mono uppercase text-violet-300">{prod.editorial_verdict || "—"}</span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {SCORECARD_LABELS.map(({ key, label, max }) => {
                      const val = Number(breakdown[key] ?? 0);
                      const pct = Math.min(100, Math.round((val / max) * 100));
                      return (
                        <div key={key} className="rounded-lg border border-studio-border bg-studio-bg p-2 space-y-1">
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="text-slate-300 truncate">{label}</span>
                            <span className="font-mono text-white">{val}/{max}</span>
                          </div>
                          <div className="h-1.5 rounded-full bg-studio-elevated overflow-hidden">
                            <div
                              className={`h-full rounded-full ${pct >= 80 ? "bg-emerald-500" : pct >= 60 ? "bg-amber-500" : "bg-red-500"}`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Editorial Hold Resolution Controls */}
              {isEditorialHold && (
                <div className="rounded-xl border border-amber-500/45 bg-amber-500/5 p-3.5 space-y-3">
                  <div className="flex items-start gap-2">
                    <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                    <div>
                      <div className="font-semibold text-amber-200">Editorial Hold — Action Required</div>
                      <p className="text-slate-400 mt-0.5">{prod.paused_reason}</p>
                    </div>
                  </div>
                  <input
                    value={reviseTopic}
                    onChange={(e) => setReviseTopic(e.target.value)}
                    placeholder="Refine working topic..."
                    className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-1.5 text-xs text-white"
                  />
                  <textarea
                    rows={2}
                    value={reviseAngle}
                    onChange={(e) => setReviseAngle(e.target.value)}
                    placeholder="Sharper investigative editorial angle..."
                    className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-1.5 text-xs text-white"
                  />
                  <label className="flex items-center gap-2 text-slate-300">
                    <input type="checkbox" checked={rerunResearch} onChange={(e) => setRerunResearch(e.target.checked)} />
                    Re-run Research Worker for fresh sources
                  </label>
                  <div className="flex flex-wrap gap-2">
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
                      className="px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-white font-medium"
                    >
                      Revise & Re-Evaluate
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () =>
                            apiRequest(`/api/v1/productions/${params.id}/override-editorial`, {
                              method: "POST",
                              body: JSON.stringify({ notes: overrideNotes }),
                            }),
                          "Editorial hold overridden. Script & Storyboard queued."
                        )
                      }
                      className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white font-medium"
                    >
                      Owner Override → Script
                    </button>
                  </div>
                </div>
              )}

              {/* Worker Execution Logs */}
              <div className="space-y-2">
                <div className="text-[11px] font-mono uppercase text-slate-400 flex items-center gap-1.5">
                  <Terminal className="h-3.5 w-3.5" /> Worker Execution Logs ({detail.agent_runs?.length || 0})
                </div>
                {(detail.agent_runs || []).map((r: any) => (
                  <div key={r.id} className="rounded-lg border border-studio-border bg-studio-surface p-2.5 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-medium text-white">
                        {r.worker_name} <span className="text-slate-500">({r.stage})</span>
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded font-mono text-[10px] ${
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
                    <div className="text-[10px] font-mono text-slate-400">
                      {r.provider || "—"} • {r.model || "—"} • {new Date(r.started_at).toLocaleTimeString()}
                    </div>
                    {r.error_message && <div className="text-red-300 font-mono text-[11px]">{r.error_message}</div>}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TOOL 3: INLINE SCRIPT EDITOR (PATCH /productions/{id}/script) */}
          {activeTool === "script" && (
            <div className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
              {(() => {
                const combined = [scriptHook, scriptContext, scriptDevelopment, scriptFacts, scriptConclusion]
                  .map((s) => s.trim())
                  .filter(Boolean)
                  .join(" ");
                const words = combined ? combined.split(/\s+/).length : 0;
                const estSec = Math.round(Math.max(10, words / 2.4));
                return (
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-white">
                      Script Editor {activeScript ? `(v${activeScript.version_number})` : ""}
                    </h2>
                    <span className="px-2 py-0.5 rounded bg-studio-elevated border border-studio-border font-mono text-[10px] text-violet-300">
                      {words} words • ~{estSec}s
                    </span>
                  </div>
                );
              })()}

              {(
                [
                  { label: "1. Opening Hook (0–3s)", value: scriptHook, setter: setScriptHook, rows: 2 },
                  { label: "2. Context", value: scriptContext, setter: setScriptContext, rows: 2 },
                  { label: "3. Core Development", value: scriptDevelopment, setter: setScriptDevelopment, rows: 3 },
                  { label: "4. Supporting Facts", value: scriptFacts, setter: setScriptFacts, rows: 3 },
                  { label: "5. Conclusion", value: scriptConclusion, setter: setScriptConclusion, rows: 2 },
                ] as const
              ).map((field) => (
                <div key={field.label}>
                  <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">{field.label}</label>
                  <textarea
                    rows={field.rows}
                    value={field.value}
                    onChange={(e) => field.setter(e.target.value)}
                    className="w-full rounded-lg border border-studio-border bg-studio-surface px-3 py-2 text-xs text-white focus:border-studio-accent focus:outline-none"
                  />
                </div>
              ))}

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
                  }, "Saved new active ScriptVersion. Click Rebuild to re-synthesize narration & captions.")
                }
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                Save Script v{(activeScript?.version_number || 0) + 1}
              </button>
            </div>
          )}

          {/* TOOL 4: TEXT & CAPTIONS CALLOUTS */}
          {activeTool === "text" && (
            <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">Text & Captions</h2>
                <Link href="/review" className="text-violet-300 hover:text-white underline text-[11px]">
                  Full Caption Beat Editor →
                </Link>
              </div>

              {selectedScene ? (
                <div className="rounded-xl border border-studio-border bg-studio-surface p-3.5 space-y-3">
                  <div className="font-semibold text-white">
                    Scene {String(selectedScene.scene_number).padStart(2, "0")} On-Screen Documentary Callout
                  </div>
                  <div>
                    <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
                      Upper-Third Callout Banner
                    </label>
                    <input
                      value={editOnScreenText}
                      onChange={(e) => setEditOnScreenText(e.target.value)}
                      placeholder="e.g. 1934 SECRET TESTIMONY"
                      className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white focus:border-studio-accent focus:outline-none"
                    />
                  </div>
                  <div className="rounded-lg bg-studio-bg border border-studio-border p-2.5 text-slate-300">
                    <div className="text-[10px] font-mono uppercase text-slate-500 mb-1">Scene Narration Segment</div>
                    {selectedScene.narration_segment}
                  </div>
                  <button
                    disabled={busy}
                    onClick={saveSelectedScene}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-white font-medium"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save Callout Text
                  </button>
                </div>
              ) : (
                <p className="text-slate-500">Select a scene to edit its on-screen callout text.</p>
              )}

              <div className="rounded-xl border border-indigo-500/35 bg-indigo-500/10 p-3.5 space-y-1.5">
                <div className="font-semibold text-indigo-200">Shorts Karaoke Captions (.ASS)</div>
                <p className="text-indigo-200/80">
                  {prod.captions_asset_id
                    ? "Word-level Faster-Whisper timestamps are aligned and positioned in the Shorts UI safe zone."
                    : "Captions will auto-generate after voice narration is synthesized."}
                </p>
              </div>
            </div>
          )}

          {/* TOOL 5: MOTION, PROMPT & TRANSITIONS INSPECTOR */}
          {activeTool === "motion" && (
            <div className="flex-1 overflow-y-auto p-4 space-y-3.5 text-xs">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">
                  {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")} Inspector` : "Scene Inspector"}
                </h2>
                {selectedScene && (
                  <span className="text-[10px] font-mono text-slate-400">
                    {selectedScene.asset_provider || "ungenerated"} • regens: {selectedScene.regen_count}
                  </span>
                )}
              </div>

              {selectedScene ? (
                <div className="space-y-3">
                  <div>
                    <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
                      Visual Generation / Archival Search Prompt
                    </label>
                    <textarea
                      rows={4}
                      value={editPrompt}
                      onChange={(e) => setEditPrompt(e.target.value)}
                      className="w-full rounded-lg border border-studio-border bg-studio-surface px-3 py-2 text-xs text-white focus:border-studio-accent focus:outline-none"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Camera Motion</label>
                      <select
                        value={editCamera}
                        onChange={(e) => setEditCamera(e.target.value)}
                        className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                      >
                        {CAMERA_OPTIONS.map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Cut Transition</label>
                      <select
                        value={editTransition}
                        onChange={(e) => setEditTransition(e.target.value)}
                        className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                      >
                        {TRANSITION_OPTIONS.map((t) => (
                          <option key={t} value={t}>{t}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Visual Type</label>
                      <select
                        value={editVisualType}
                        onChange={(e) => setEditVisualType(e.target.value)}
                        className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                      >
                        {VISUAL_TYPE_OPTIONS.map((v) => (
                          <option key={v} value={v}>{v}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Duration (sec)</label>
                      <input
                        type="number"
                        step="0.5"
                        min="1.5"
                        max="30"
                        value={editDuration}
                        onChange={(e) => setEditDuration(e.target.value)}
                        className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      disabled={busy}
                      onClick={saveSelectedScene}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-medium text-white"
                    >
                      <Save className="h-3.5 w-3.5" />
                      Save Scene Spec
                    </button>
                    <button
                      disabled={busy}
                      onClick={regenerateSelectedScene}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Regenerate Visual
                    </button>
                  </div>

                  {/* Visual-Narration AI Vision Alignment Status */}
                  {selectedScene.visual_alignment && (
                    <div
                      className={`rounded-lg border p-2.5 space-y-1 ${
                        selectedScene.visual_alignment.aligned
                          ? "border-emerald-500/35 bg-emerald-500/5 text-emerald-200"
                          : "border-red-500/45 bg-red-500/10 text-red-200"
                      }`}
                    >
                      <div className="flex items-center justify-between font-mono text-[11px]">
                        <span>Narration-Visual Alignment</span>
                        <span className="font-semibold">
                          {selectedScene.visual_alignment.match_score}/100{" "}
                          {selectedScene.visual_alignment.aligned ? "• MATCHED" : "• MISMATCH"}
                        </span>
                      </div>
                      <p className="text-[11px] opacity-90">{selectedScene.visual_alignment.reason}</p>
                    </div>
                  )}

                  {/* Custom Clip Upload + Visual Candidate Swapper */}
                  <div className="rounded-xl border border-studio-border bg-studio-surface p-3 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">Swap Visual or Upload Custom Clip</span>
                      <label className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-studio-elevated hover:border-violet-400 border border-studio-border text-[11px] text-violet-200 cursor-pointer">
                        <Upload className="h-3 w-3" />
                        {uploadingCustomScene ? "Uploading..." : "Upload Clip/Image"}
                        <input
                          type="file"
                          accept="image/*,video/*"
                          disabled={uploadingCustomScene}
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) handleUploadCustomScene(f);
                            e.currentTarget.value = "";
                          }}
                          className="hidden"
                        />
                      </label>
                    </div>

                    <div className="flex gap-1.5">
                      <input
                        value={candQuery}
                        onChange={(e) => setCandQuery(e.target.value)}
                        placeholder="Keywords (optional, uses scene prompt by default)..."
                        className="flex-1 rounded border border-studio-border bg-studio-bg px-2.5 py-1.5 text-[11px] text-white"
                      />
                      <button
                        type="button"
                        disabled={searchingCands}
                        onClick={handleSearchSceneCandidates}
                        className="px-2.5 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-[11px] font-medium text-white disabled:opacity-50"
                      >
                        {searchingCands ? "Searching..." : "Find Visuals"}
                      </button>
                    </div>

                    {sceneCandidates.length > 0 && (
                      <div className="grid grid-cols-2 gap-2 max-h-60 overflow-y-auto pt-1">
                        {sceneCandidates.map((c) => (
                          <div key={c.id} className="rounded-lg border border-studio-border bg-studio-bg overflow-hidden flex flex-col">
                            {c.preview_url ? (
                              <img src={c.preview_url} alt={c.title} className="w-full h-24 object-cover bg-black" />
                            ) : (
                              <div className="w-full h-24 bg-studio-elevated flex items-center justify-center text-[10px] text-slate-400">
                                {c.provider}
                              </div>
                            )}
                            <div className="p-2 flex-1 flex flex-col justify-between gap-1.5">
                              <div className="text-[10px] text-slate-200 line-clamp-2">{c.title}</div>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => handleSelectCandidate(c)}
                                className="w-full px-2 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-[10px] font-semibold text-white"
                              >
                                Use This Clip
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <p className="text-slate-500">Select a scene clip on the timeline to inspect motion and prompt settings.</p>
              )}
            </div>
          )}

          {/* TOOL 6: AUDIO & MUSIC MIXER */}
          {activeTool === "audio" && (
            <div className="flex-1 overflow-y-auto p-4 space-y-3.5 text-xs">
              <h2 className="text-sm font-semibold text-white">Audio & Licensed Music</h2>

              <div className="rounded-xl border border-emerald-500/30 bg-studio-surface p-3 space-y-2">
                <div className="font-semibold text-emerald-300 flex items-center gap-1.5">
                  <Mic className="h-3.5 w-3.5" /> Track A1 — Clean Narration (TTS)
                </div>
                {mediaSummary.narration_asset_id ? (
                  <AuthorizedAudio assetId={mediaSummary.narration_asset_id} />
                ) : (
                  <p className="text-slate-500">Narration not synthesized yet.</p>
                )}
              </div>

              <div className="rounded-xl border border-studio-border bg-studio-surface p-3 space-y-2">
                <div className="font-semibold text-white flex items-center gap-1.5">
                  <Volume2 className="h-3.5 w-3.5 text-violet-400" /> Mixed Master (Sidechain-Ducked)
                </div>
                {mediaSummary.mixed_audio_asset_id ? (
                  <AuthorizedAudio assetId={mediaSummary.mixed_audio_asset_id} />
                ) : (
                  <p className="text-slate-500">No mixed master rendered yet.</p>
                )}
              </div>

              <div className="rounded-xl border border-sky-500/30 bg-studio-surface p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sky-300 flex items-center gap-1.5">
                    <Music2 className="h-3.5 w-3.5" /> Track A2 — Background Music
                  </span>
                  {mediaSummary.music_track && (
                    <span className="text-[10px] font-mono text-emerald-300 truncate">
                      {mediaSummary.music_track.license_name}
                    </span>
                  )}
                </div>
                {mediaSummary.music_asset_id && <AuthorizedAudio assetId={mediaSummary.music_asset_id} />}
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
                      val ? "Linked background music track. Click Rebuild to re-mix." : "Cleared background music."
                    );
                  }}
                  className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-1.5 text-xs text-white"
                >
                  <option value="">— No background music linked —</option>
                  {musicLibrary.map((t: any) => (
                    <option key={t.id} value={t.id}>
                      {t.storage_key?.split("/").pop() || t.id} ({t.rights?.license_name || "licensed"})
                    </option>
                  ))}
                </select>
                <Link
                  href="/settings"
                  className="inline-block text-[11px] text-violet-300 hover:text-white underline"
                >
                  Upload YouTube Audio Library Track / Browse Openverse →
                </Link>
              </div>
            </div>
          )}

          {/* TOOL 7: VERIFIED RESEARCH SOURCES & FACTUAL CLAIMS */}
          {activeTool === "evidence" && (
            <div className="flex-1 overflow-y-auto p-4 space-y-3.5 text-xs">
              <h2 className="text-sm font-semibold text-white">
                Research Evidence ({detail.sources?.length || 0} sources • {detail.claims?.length || 0} claims)
              </h2>

              <div className="space-y-2">
                {(detail.claims || []).map((c: any) => (
                  <div key={c.id} className="rounded-lg border border-studio-border bg-studio-surface p-2.5 space-y-1">
                    <span
                      className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-mono uppercase ${
                        c.verification_status === "verified"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-amber-500/20 text-amber-300"
                      }`}
                    >
                      {c.verification_status} ({c.confidence}%)
                    </span>
                    <p className="text-slate-200">{c.claim_text}</p>
                  </div>
                ))}
              </div>

              <div className="space-y-2">
                <div className="text-[10px] font-mono uppercase text-slate-400">Primary & Credible Sources</div>
                {(detail.sources || []).map((s: any) => (
                  <div key={s.id} className="rounded-lg border border-studio-border bg-studio-surface p-2.5 space-y-1">
                    <div className="font-medium text-white">{s.title}</div>
                    <a href={s.url} target="_blank" rel="noreferrer" className="text-violet-300 underline break-all">
                      {s.url}
                    </a>
                    <div className="text-[10px] text-slate-400">
                      Tier: {s.source_tier} • Credibility: {s.credibility_score}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        {/* CENTER-RIGHT EXPANSIVE PREVIEW STAGE (matches NovaCut Preview Canvas) */}
        <section className="flex-1 min-w-0 bg-[#08070E] flex flex-col min-h-0">
          {/* Floating Stage Top Controls */}
          <div className="h-10 shrink-0 px-4 border-b border-studio-border/50 flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setMonitorMode("scene")}
                className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors ${
                  monitorMode === "scene"
                    ? "bg-studio-elevated text-white border border-studio-border"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")}` : "Scene"}
              </button>
              <button
                type="button"
                onClick={() => setMonitorMode("final")}
                className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors ${
                  monitorMode === "final"
                    ? "bg-studio-elevated text-white border border-studio-border"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Final Cut {mediaSummary.render_is_stale ? "• Stale" : ""}
              </button>
              {selectedScene && (
                <button
                  disabled={busy}
                  onClick={regenerateSelectedScene}
                  className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] text-violet-300 hover:bg-studio-elevated transition-colors"
                >
                  <Sparkles className="h-3 w-3" />
                  AI Regen
                </button>
              )}
            </div>

            <div className="flex items-center gap-2 text-[11px] font-mono text-slate-400">
              <span className="hidden sm:inline px-2 py-0.5 rounded bg-studio-surface border border-studio-border/70">
                1080×1920
              </span>
              <button
                type="button"
                onClick={() => setShowSafeZone((v) => !v)}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border transition-colors ${
                  showSafeZone
                    ? "border-violet-500/50 bg-violet-500/15 text-violet-200"
                    : "border-studio-border text-slate-400 hover:text-white"
                }`}
              >
                <Eye className="h-3 w-3" />
                9:16 Safe
              </button>
              {prod.state !== "CANCELLED" && prod.state !== "PUBLISHED" && (
                <button
                  disabled={busy}
                  title="Cancel production"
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
                  className="p-1 rounded text-slate-500 hover:text-red-400 transition-colors"
                >
                  <XCircle className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Centered 9:16 Preview Stage */}
          <div className="flex-1 min-h-0 flex items-center justify-center p-3 overflow-hidden">
            <div
              onClick={togglePlayPause}
              className="relative h-full max-h-[370px] aspect-[9/16] rounded-xl overflow-hidden border border-studio-border bg-black shadow-[0_20px_60px_-15px_rgba(124,92,255,0.25)] cursor-pointer"
            >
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
                    className="w-full h-full object-contain bg-black"
                  />
                ) : (
                  <div className="w-full h-full flex flex-col items-center justify-center p-4 text-center text-xs text-slate-500 gap-2">
                    <Clapperboard className="h-6 w-6 text-slate-600" />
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
                  {selectedScene ? `Scene ${selectedScene.scene_number} media not generated yet.` : "Select a scene."}
                </div>
              )}

              {/* Shorts UI Safe-Zone Guide */}
              {showSafeZone && (
                <div className="pointer-events-none absolute inset-0">
                  <div className="h-[15%] border-b border-dashed border-violet-400/45 bg-violet-500/5 flex items-end justify-center pb-0.5">
                    <span className="text-[8px] font-mono text-violet-200/80">TOP UI ZONE</span>
                  </div>
                  <div className="absolute right-0 top-[42%] bottom-[22%] w-[16%] border-l border-dashed border-violet-400/45 bg-violet-500/5" />
                  <div className="absolute bottom-0 inset-x-0 h-[20%] border-t border-dashed border-amber-400/60 bg-amber-500/10 flex items-start justify-center pt-0.5">
                    <span className="text-[8px] font-mono text-amber-200/90">SHORTS TITLE OVERLAY</span>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Full-Width Purple Scrubber Bar + Clean NovaCut Transport Controls */}
          <div className="shrink-0 px-5 pb-3 pt-1 space-y-2">
            <div
              role="slider"
              aria-label="Preview scrubber"
              aria-valuemin={0}
              aria-valuemax={Math.round(effectiveDurationSec)}
              aria-valuenow={Math.round(playheadSec)}
              tabIndex={0}
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                seekTimeline(ratio * effectiveDurationSec);
              }}
              className="relative h-1.5 rounded-full bg-studio-elevated cursor-pointer group"
            >
              <div
                className="h-full rounded-full bg-gradient-to-r from-violet-500 to-indigo-400"
                style={{ width: `${playheadPct}%` }}
              />
              <div
                className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-3 w-3 rounded-full bg-violet-400 ring-2 ring-white/80 shadow-md shadow-violet-500/60"
                style={{ left: `${playheadPct}%` }}
              />
            </div>

            <div className="flex items-center justify-between gap-2">
              <div className="text-[11px] font-mono text-slate-300 tabular-nums">
                {formatTimecode(playheadSec)} <span className="text-slate-600">/</span>{" "}
                <span className="text-slate-500">{formatTimecode(effectiveDurationSec)}</span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => stepScene(-1)}
                  title="Previous Scene"
                  className="p-1.5 rounded-md text-slate-300 hover:text-white hover:bg-studio-elevated"
                >
                  <SkipBack className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={togglePlayPause}
                  title="Play / Pause (Space)"
                  className="h-8 w-8 rounded-full bg-white text-studio-bg hover:bg-violet-200 flex items-center justify-center shadow-md transition-colors"
                >
                  {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 ml-0.5" />}
                </button>
                <button
                  type="button"
                  onClick={() => stepScene(1)}
                  title="Next Scene"
                  className="p-1.5 rounded-md text-slate-300 hover:text-white hover:bg-studio-elevated"
                >
                  <SkipForward className="h-4 w-4" />
                </button>
              </div>

              <div className="flex items-center gap-2 text-[11px] text-slate-400">
                <button
                  type="button"
                  onClick={() => setActiveTool("audio")}
                  title="Audio mixer"
                  className="p-1 rounded hover:text-white hover:bg-studio-elevated"
                >
                  <Volume2 className="h-4 w-4" />
                </button>
                <span className="hidden md:inline font-mono text-[10px] text-slate-500">Space: Play</span>
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* 3. BOTTOM FULL-WIDTH PRECISION TIMELINE (NovaCut Filmstrip + Floating Caption Pills + SVG Waveforms) */}
      <footer className="h-[255px] shrink-0 bg-studio-surface border-t border-studio-border flex flex-col">
        {/* Timeline Action & Zoom Toolbar */}
        <div className="h-9 shrink-0 px-3 border-b border-studio-border/80 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTool("motion")}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-300 hover:text-white hover:bg-studio-elevated"
            >
              <SlidersHorizontal className="h-3 w-3" />
              Inspect Clip
            </button>
            <button
              type="button"
              onClick={() => setActiveTool("script")}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-300 hover:text-white hover:bg-studio-elevated"
            >
              <FileEdit className="h-3 w-3" />
              Edit Script
            </button>
            <button
              type="button"
              onClick={() => setActiveTool("ai_tools")}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-studio-accent/15 border border-studio-accent/35 text-[11px] text-violet-200 hover:bg-studio-accent/25"
            >
              <Sparkles className="h-3 w-3" />
              AI Tools
            </button>
          </div>

          {/* Horizontal Timeline Zoom Controls (- slider +) */}
          <div className="flex items-center gap-2 text-slate-400">
            <button
              type="button"
              onClick={() => setTimelineZoom((z) => Math.max(100, z - 25))}
              className="p-1 hover:text-white"
              aria-label="Zoom out timeline"
            >
              <Minus className="h-3.5 w-3.5" />
            </button>
            <input
              type="range"
              min={100}
              max={240}
              step={10}
              value={timelineZoom}
              onChange={(e) => setTimelineZoom(Number(e.target.value))}
              className="w-24 accent-violet-500 cursor-pointer"
              aria-label="Timeline zoom"
            />
            <button
              type="button"
              onClick={() => setTimelineZoom((z) => Math.min(240, z + 25))}
              className="p-1 hover:text-white"
              aria-label="Zoom in timeline"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Multi-Track Scrollable Timeline Canvas */}
        <div className="flex-1 overflow-x-auto overflow-y-auto px-3 py-2">
          <div style={{ width: `${timelineZoom}%`, minWidth: "760px" }} className="space-y-1.5 relative">
            {/* Timecode Ruler */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-1 text-[10px] font-mono text-slate-500">TIME</div>
              <div
                onClick={(e) => {
                  const rect = e.currentTarget.getBoundingClientRect();
                  const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                  seekTimeline(ratio * effectiveDurationSec);
                }}
                className="col-span-11 relative h-5 flex items-center justify-between px-1 text-[10px] font-mono text-slate-500 cursor-ew-resize select-none border-b border-studio-border/60"
              >
                {[0, 0.16, 0.33, 0.5, 0.66, 0.83, 1].map((frac) => (
                  <span key={frac}>{formatTimecode(frac * effectiveDurationSec).slice(0, 8)}</span>
                ))}
                {/* Glowing Purple Playhead Diamond */}
                <div
                  className="pointer-events-none absolute -bottom-1.5 -translate-x-1/2 z-30 flex flex-col items-center"
                  style={{ left: `${playheadPct}%` }}
                >
                  <div className="h-2.5 w-2.5 rotate-45 bg-violet-400 border border-white shadow-[0_0_10px_rgba(139,92,246,0.95)]" />
                </div>
              </div>
            </div>

            {/* Track Area with Single Continuous Vertical Purple Playhead */}
            <div className="relative space-y-1.5">
              {/* VIDEO 2: Floating Purple Caption & Callout Pills */}
              <div className="grid grid-cols-12 items-center gap-2">
                <div className="col-span-1 flex items-center gap-1.5 text-[10px] font-mono text-slate-400">
                  <button type="button" onClick={() => setShowTextTrack((v) => !v)} className="hover:text-white">
                    {showTextTrack ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-slate-600" />}
                  </button>
                  <span className="truncate">Video 2</span>
                </div>
                <div className="col-span-11 relative h-7 flex items-center gap-1.5">
                  {showTextTrack && scenes.length > 0 ? (
                    scenes.map((sc, idx) => {
                      const widthPct = Math.max(10, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                      const pillText =
                        sc.on_screen_text ||
                        (idx === 0 && prod.captions_asset_id ? "AI Subtitle" : sc.narration_segment?.slice(0, 22) || `Beat ${sc.scene_number}`);
                      return (
                        <button
                          key={sc.id}
                          type="button"
                          onClick={() => {
                            setSelectedSceneId(sc.id);
                            setActiveTool("text");
                          }}
                          style={{ width: `${widthPct}%` }}
                          className="h-6 rounded-md bg-violet-950/90 hover:bg-violet-900/90 border border-violet-500/45 px-2 flex items-center gap-1.5 text-[10px] text-violet-100 truncate transition-colors"
                        >
                          <span className="font-mono text-violet-300 font-semibold">T|</span>
                          <span className="truncate">{pillText}</span>
                        </button>
                      );
                    })
                  ) : (
                    <div className="h-6 w-full rounded bg-studio-bg/60 border border-dashed border-studio-border/50 px-2.5 flex items-center text-[10px] text-slate-500">
                      {showTextTrack ? "Captions & callout pills appear once storyboard scenes exist" : "Track hidden"}
                    </div>
                  )}
                  <div
                    className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-violet-400/90 shadow-[0_0_8px_rgba(139,92,246,0.9)] z-20"
                    style={{ left: `${playheadPct}%` }}
                  />
                </div>
              </div>

              {/* VIDEO 1: Real Filmstrip Scene Clips + Seam Transition Handles (⋈) */}
              <div className="grid grid-cols-12 items-center gap-2">
                <div className="col-span-1 flex items-center gap-1.5 text-[10px] font-mono text-slate-400">
                  <button type="button" onClick={() => setShowVideoTrack((v) => !v)} className="hover:text-white">
                    {showVideoTrack ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-slate-600" />}
                  </button>
                  <span className="truncate">Video 1</span>
                </div>
                <div className="col-span-11 relative h-12 flex items-center gap-0.5">
                  {showVideoTrack && scenes.length > 0 ? (
                    scenes.map((sc, idx) => {
                      const widthPct = Math.max(10, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                      const isSel = selectedScene?.id === sc.id;
                      const isVideo = sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
                      const tierRing =
                        sc.visual_source_tier === "degraded_fallback_card"
                          ? "border-amber-400/80"
                          : isSel
                            ? "border-violet-400 ring-2 ring-violet-500/50"
                            : "border-studio-border hover:border-violet-400/60";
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
                            style={{ width: `${widthPct}%` }}
                            className={`relative h-12 rounded-md border overflow-hidden bg-studio-bg text-left transition-all ${tierRing}`}
                          >
                            {/* Actual Filmstrip Visual Preview Inside Clip */}
                            {sc.selected_asset_id && !isVideo && (
                              <AuthorizedImage
                                assetId={sc.selected_asset_id}
                                alt={`SC ${sc.scene_number}`}
                                className="absolute inset-0 w-full h-full object-cover opacity-80"
                              />
                            )}
                            <div className="relative z-10 h-full w-full bg-gradient-to-r from-black/75 via-black/30 to-black/60 px-2 py-1 flex flex-col justify-between">
                              <div className="flex items-center justify-between gap-1 text-[10px] font-mono text-white">
                                <span className="font-semibold">SC {String(sc.scene_number).padStart(2, "0")}</span>
                                <span className="text-slate-200">{sc.duration_sec}s</span>
                              </div>
                              <div className="text-[9px] text-slate-200 truncate">{sc.camera_direction}</div>
                            </div>
                          </button>
                          {idx < scenes.length - 1 && (
                            <button
                              type="button"
                              title={`Transition: ${sc.transition} (click to edit)`}
                              onClick={() => {
                                setSelectedSceneId(sc.id);
                                setActiveTool("motion");
                              }}
                              className="z-10 -mx-1.5 shrink-0 h-5 w-5 rounded bg-studio-elevated border border-studio-border hover:border-violet-400 flex items-center justify-center text-[10px] text-slate-200 shadow"
                            >
                              {sc.transition === "cut" ? "|" : "⋈"}
                            </button>
                          )}
                        </React.Fragment>
                      );
                    })
                  ) : (
                    <div className="h-12 w-full rounded bg-studio-bg/60 border border-dashed border-studio-border/50 px-3 flex items-center text-[11px] text-slate-500">
                      {showVideoTrack ? "Generate storyboard to populate visual filmstrip track" : "Video track hidden"}
                    </div>
                  )}
                  <div
                    className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-violet-400/95 shadow-[0_0_8px_rgba(139,92,246,0.95)] z-20"
                    style={{ left: `${playheadPct}%` }}
                  />
                </div>
              </div>

              {/* AUDIO 1: Smooth Continuous Emerald SVG Waveform (Narration) */}
              <div className="grid grid-cols-12 items-center gap-2">
                <div className="col-span-1 flex items-center gap-1.5 text-[10px] font-mono text-slate-400">
                  <Volume2 className="h-3 w-3 text-emerald-400" />
                  <span className="truncate">Audio 1</span>
                </div>
                <div className="col-span-11 relative">
                  <TimelineWaveform
                    seed={String(mediaSummary.narration_asset_id || prod.id || "voice")}
                    active={Boolean(mediaSummary.narration_asset_id)}
                    tone="emerald"
                    label={
                      mediaSummary.narration_asset_id
                        ? "Narration_Voice.mp3 • TTS Synthesized"
                        : "Pending voice narration synthesis"
                    }
                    actionLabel="Mix"
                    onAction={() => setActiveTool("audio")}
                  />
                  <div
                    className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-violet-400/90 z-20"
                    style={{ left: `${playheadPct}%` }}
                  />
                </div>
              </div>

              {/* AUDIO 2: Smooth Continuous Ocean-Blue SVG Waveform (Background Music) */}
              <div className="grid grid-cols-12 items-center gap-2">
                <div className="col-span-1 flex items-center gap-1.5 text-[10px] font-mono text-slate-400">
                  <Volume2 className="h-3 w-3 text-sky-400" />
                  <span className="truncate">Audio 2</span>
                </div>
                <div className="col-span-11 relative">
                  <TimelineWaveform
                    seed={String(mediaSummary.music_asset_id || "music-bed")}
                    active={Boolean(mediaSummary.music_asset_id)}
                    tone="sky"
                    label={
                      mediaSummary.music_track
                        ? `${mediaSummary.music_track.licensor_name} • ${mediaSummary.music_track.license_name}`
                        : "No licensed background music linked"
                    }
                    actionLabel="Music"
                    onAction={() => setActiveTool("audio")}
                  />
                  <div
                    className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-violet-400/90 z-20"
                    style={{ left: `${playheadPct}%` }}
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
