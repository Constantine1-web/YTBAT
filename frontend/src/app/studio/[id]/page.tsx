"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Clapperboard,
  Eye,
  EyeOff,
  FileEdit,
  Film,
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
  Sparkles,
  Terminal,
  Upload,
  Volume2,
  XCircle,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { TimelineWaveform } from "@/components/studio/TimelineWaveform";
import { useToast } from "@/components/ui/ToastProvider";
import { formatShortTime, getBadgeClasses, getMediaOriginPlain, getPlainStatus } from "@/lib/status";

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

const SCORECARD_LABELS: Array<{ key: string; label: string; max: number }> = [
  { key: "original_editorial_angle", label: "Original editorial angle", max: 20 },
  { key: "research_quality", label: "Research quality", max: 25 },
  { key: "original_narration_commentary", label: "Original narration", max: 20 },
  { key: "storytelling", label: "Storytelling", max: 15 },
  { key: "visual_audio_treatment", label: "Visual & audio fit", max: 10 },
  { key: "distinction_from_previous", label: "Distinct from past Shorts", max: 10 },
];

type LeftMode = "media" | "script" | "captions" | "audio" | "director";
type RightTab = "scene" | "advanced" | "history";
type MediaFilter = "all" | "video" | "images" | "fallback";

export default function ProductionDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { showToast } = useToast();

  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [allProductions, setAllProductions] = useState<Array<Record<string, any>>>([]);
  const [musicLibrary, setMusicLibrary] = useState<Array<Record<string, any>>>([]);
  const [captions, setCaptions] = useState<Array<{ start: number; end: number; text: string }>>([]);

  // 3-column workbench modes matching Handoff Screen 3
  const [leftMode, setLeftMode] = useState<LeftMode>("media");
  const [rightTab, setRightTab] = useState<RightTab>("scene");
  const [mediaFilter, setMediaFilter] = useState<MediaFilter>("all");
  const [mediaSearch, setMediaSearch] = useState("");
  const [monitorMode, setMonitorMode] = useState<"scene" | "final">("final");
  const [showSafeZone, setShowSafeZone] = useState(false);
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);
  const [timelineZoom, setTimelineZoom] = useState(100);
  const [showTextTrack, setShowTextTrack] = useState(true);
  const [showVideoTrack, setShowVideoTrack] = useState(true);

  // Playback monitor state synced to timeline
  const monitorVideoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadSec, setPlayheadSec] = useState(0);
  const [mediaDurationSec, setMediaDurationSec] = useState(0);

  // Scene editor state
  const [editPrompt, setEditPrompt] = useState("");
  const [editOnScreenText, setEditOnScreenText] = useState("");
  const [editCamera, setEditCamera] = useState("zoom_in");
  const [editTransition, setEditTransition] = useState("crossfade");
  const [editVisualType, setEditVisualType] = useState("ai_image");
  const [editDuration, setEditDuration] = useState("5.0");

  // Script editor state
  const [scriptHook, setScriptHook] = useState("");
  const [scriptContext, setScriptContext] = useState("");
  const [scriptDevelopment, setScriptDevelopment] = useState("");
  const [scriptFacts, setScriptFacts] = useState("");
  const [scriptConclusion, setScriptConclusion] = useState("");
  const [loadedScriptId, setLoadedScriptId] = useState<string | null>(null);

  // Editorial hold resolution
  const [reviseTopic, setReviseTopic] = useState("");
  const [reviseAngle, setReviseAngle] = useState("");
  const [rerunResearch, setRerunResearch] = useState(false);
  const [overrideNotes, setOverrideNotes] = useState("");

  // Scene visual alternatives & custom upload
  const [candQuery, setCandQuery] = useState("");
  const [sceneCandidates, setSceneCandidates] = useState<Array<Record<string, any>>>([]);
  const [searchingCands, setSearchingCands] = useState(false);
  const [uploadingCustomScene, setUploadingCustomScene] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${params.id}`)
      .then((d) => {
        setDetail(d);
        setError(null);
        setReviseTopic((prev) => prev || d.production.working_topic || "");
        const loadedScenes: Array<Record<string, any>> = d.storyboard?.scenes || [];
        setSelectedSceneId((prev) => {
          if (prev && loadedScenes.some((s) => s.id === prev)) return prev;
          return loadedScenes[0]?.id ?? null;
        });
        if (!d.production.final_video_asset_id && loadedScenes.length > 0) {
          setMonitorMode("scene");
        }
        if (d.production.state === "AWAITING_OWNER_ACTION" && !d.storyboard) {
          setLeftMode((cur) => (cur === "media" ? "script" : cur));
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load production."));

    apiRequest<{ segments: Array<{ start: number; end: number; text: string }> }>(`/api/v1/productions/${params.id}/captions`)
      .then((c) => setCaptions(c.segments || []))
      .catch(() => null);
  }, [params.id]);

  useEffect(() => {
    load();
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library").then(setMusicLibrary).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/productions").then(setAllProductions).catch(() => null);
  }, [load]);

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
    setSceneCandidates([]);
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

  const selectSceneSynced = (scId: string, switchMonitorToScene = false) => {
    setSelectedSceneId(scId);
    if (switchMonitorToScene) setMonitorMode("scene");
    const idx = scenes.findIndex((s) => s.id === scId);
    const offset = sceneOffsets[idx];
    if (offset) {
      const mapped = (offset.start / plannedTotalSec) * effectiveDurationSec;
      setPlayheadSec(mapped);
      if (monitorMode === "final" && monitorVideoRef.current) {
        monitorVideoRef.current.currentTime = mapped;
      }
    }
  };

  const stepScene = useCallback(
    (delta: -1 | 1) => {
      if (scenes.length === 0) return;
      const idx = Math.max(0, scenes.findIndex((s) => s.id === selectedScene?.id));
      const nextIdx = Math.max(0, Math.min(scenes.length - 1, idx + delta));
      const target = scenes[nextIdx];
      if (!target) return;
      selectSceneSynced(target.id);
    },
    [scenes, selectedScene?.id, sceneOffsets, plannedTotalSec, effectiveDurationSec, monitorMode]
  );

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
    try {
      await fn();
      showToast(successText, "success");
      load();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Action failed.";
      setError(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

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
      `Saved Scene ${selectedScene.scene_number}. Re-render when ready to apply.`
    );
  };

  const regenerateSelectedScene = () => {
    if (!selectedScene) return;
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/regenerate`, {
          method: "POST",
        }),
      `Refreshing Scene ${selectedScene.scene_number}. It will update automatically.`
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
      if (res.length === 0) showToast("No close visual matches returned. Try a broader keyword.");
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not find visual alternatives.", "error");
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
      `Updated visual for Scene ${selectedScene.scene_number}. Render when ready to apply.`
    );
    setSceneCandidates([]);
  };

  const handleUploadCustomScene = async (file: File) => {
    if (!selectedScene) return;
    setUploadingCustomScene(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/upload`, {
        method: "POST",
        body: fd,
      });
      showToast(`Uploaded "${file.name}" to Scene ${selectedScene.scene_number}.`, "success");
      load();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Upload failed.", "error");
    } finally {
      setUploadingCustomScene(false);
    }
  };

  if (error && !detail) {
    return (
      <div className="max-w-md mx-auto my-12 studio-card p-6 space-y-3 text-center">
        <p className="text-[13px] text-[#FF9AA8]">{error}</p>
        <Link href="/studio" className="studio-btn">
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Production Studio</span>
        </Link>
      </div>
    );
  }

  if (!detail) {
    return <div className="text-[13px] text-studio-muted p-6">Loading Production Studio...</div>;
  }

  const prod = detail.production;
  const activeScript = detail.scripts?.[0];
  const storyboard = detail.storyboard;
  const mediaSummary = detail.media_summary || {};
  const fallbackCount = Number(mediaSummary.counts?.degraded_fallback_card || 0);
  const plainStatus = getPlainStatus(prod.state, { pausedReason: prod.paused_reason });
  const isRunning = ACTIVE_PIPELINE_STATES.has(prod.state);
  const isEditorialHold = prod.state === "AWAITING_OWNER_ACTION" && !storyboard;
  const isStoryboardCheckpoint = prod.state === "AWAITING_OWNER_ACTION" && storyboard && !storyboard.owner_approved;
  const breakdown: Record<string, number> = prod.originality_breakdown || {};

  const filteredScenes = scenes.filter((sc) => {
    const q = mediaSearch.trim().toLowerCase();
    if (q) {
      const hay = `${sc.scene_number} ${sc.narration_segment || ""} ${sc.generation_prompt || ""} ${sc.on_screen_text || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    if (mediaFilter === "video") return sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
    if (mediaFilter === "images") return sc.asset_type !== "scene_video" && sc.asset_type !== "stock_video";
    if (mediaFilter === "fallback") return sc.visual_source_tier === "degraded_fallback_card";
    return true;
  });

  const selectedSceneOffset = sceneOffsets.find((o) => o.id === selectedScene?.id);

  return (
    <div className="max-w-[1520px] mx-auto space-y-4">
      {/* Studio Project Header */}
      <section className="studio-card px-4 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <Link href="/studio" className="studio-btn py-1.5 px-2.5 text-[11px] shrink-0">
            <ArrowLeft className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">All Shorts</span>
          </Link>

          <div className="h-9 w-9 rounded-[11px] bg-gradient-to-br from-[#6C4FF0] to-[#987BFF] flex items-center justify-center text-[13px] font-bold text-white shrink-0">
            {(prod.title || "S").slice(0, 1).toUpperCase()}
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              {allProductions.length > 1 ? (
                <select
                  aria-label="Switch Short project"
                  value={prod.id}
                  onChange={(e) => router.push(`/studio/${e.target.value}`)}
                  className="bg-transparent text-[15px] font-semibold text-studio-text focus:outline-none max-w-[320px] truncate cursor-pointer"
                >
                  {allProductions.map((p) => (
                    <option key={p.id} value={p.id} className="bg-studio-surface text-white">
                      {p.title}
                    </option>
                  ))}
                </select>
              ) : (
                <h1 className="text-[15px] font-semibold text-studio-text truncate">{prod.title}</h1>
              )}
              <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses(plainStatus.tone)}`}>
                {plainStatus.label}
              </span>
              {mediaSummary.render_is_stale && (
                <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("yellow")}`}>
                  Changes need re-render
                </span>
              )}
            </div>
            <p className="text-[11px] text-studio-muted mt-0.5">
              9:16 Short · {formatShortTime(effectiveDurationSec)} · {scenes.length} scenes · {detail.sources?.length || 0} sources attached
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {storyboard && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                runAction(
                  () =>
                    apiRequest(`/api/v1/productions/${params.id}/ai-optimize-edit`, {
                      method: "POST",
                      body: JSON.stringify({ re_render: true, use_mock: false }),
                    }),
                  "AI Director polished pacing, captions, audio balance, and policy safety."
                )
              }
              className="studio-btn text-[12px]"
            >
              <Sparkles className="h-3.5 w-3.5 text-[#C7B8FF]" />
              <span>AI Smart Optimize</span>
            </button>
          )}

          {isStoryboardCheckpoint ? (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=false`, { method: "POST" }),
                  "Storyboard confirmed. Building scenes, audio, and final cut."
                )
              }
              className="studio-btn-primary text-[12px]"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Generate Short</span>
            </button>
          ) : (
            <button
              type="button"
              disabled={busy || isRunning}
              onClick={() =>
                runAction(
                  () => apiRequest(`/api/v1/productions/${params.id}/rebuild-edit`, { method: "POST" }),
                  "Final Short render queued with your latest scenes, captions, and mix."
                )
              }
              className="studio-btn-primary text-[12px]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isRunning ? "animate-spin" : ""}`} />
              <span>{mediaSummary.render_is_stale ? "Re-render Final Short" : "Render Final Short"}</span>
            </button>
          )}

          <Link href="/review" className="studio-btn text-[12px]">
            <span>Review &amp; Publish</span>
          </Link>
        </div>
      </section>

      {error && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2 text-[12px] text-[#FF9AA8]">
          {error}
        </div>
      )}

      {/* 3-Column Synchronized Studio Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch">
        {/* LEFT COLUMN: Inspector Modes (Media | Script | Captions | Audio | AI Director) */}
        <section className="xl:col-span-4 studio-card flex flex-col overflow-hidden min-h-[540px] max-h-[660px]">
          <div className="p-2 border-b border-studio-border flex flex-wrap gap-1 bg-studio-panel2/50 shrink-0">
            {(
              [
                { id: "media", label: "Media" },
                { id: "script", label: "Script" },
                { id: "captions", label: "Captions" },
                { id: "audio", label: "Audio" },
                { id: "director", label: "AI Director" },
              ] as const
            ).map((tab) => {
              const active = leftMode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setLeftMode(tab.id)}
                  className={`rounded-[9px] px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
                    active ? "bg-[#211B3A] text-white border border-[#8A6CFF]/45" : "text-studio-muted hover:text-white"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
            {leftMode === "media" && (
              <>
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h2 className="text-[14px] font-semibold text-studio-text">Scenes &amp; media</h2>
                    <p className="text-[11px] text-studio-muted">Click a scene to inspect or swap footage.</p>
                  </div>
                  <span className="text-[11px] text-studio-subtle">{scenes.length} scenes</span>
                </div>

                <div className="relative">
                  <Search className="h-3.5 w-3.5 text-studio-subtle absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    value={mediaSearch}
                    onChange={(e) => setMediaSearch(e.target.value)}
                    placeholder="Filter scenes..."
                    className="studio-input pl-8 py-1.5 text-[12px]"
                  />
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      { id: "all", label: "All" },
                      { id: "video", label: "Video" },
                      { id: "images", label: "Images" },
                      { id: "fallback", label: `Editorial cards${fallbackCount ? ` (${fallbackCount})` : ""}` },
                    ] as const
                  ).map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setMediaFilter(f.id)}
                      className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition-colors ${
                        mediaFilter === f.id
                          ? "bg-[#211B3A] border-[#8A6CFF]/50 text-white"
                          : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-white"
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                {filteredScenes.length === 0 ? (
                  <p className="text-[12px] text-studio-subtle py-8 text-center">No matching scenes yet.</p>
                ) : (
                  <div className="grid grid-cols-2 gap-2.5">
                    {filteredScenes.map((sc) => {
                      const active = selectedScene?.id === sc.id;
                      const origin = getMediaOriginPlain(sc.visual_source_tier);
                      const isVid = sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
                      const off = sceneOffsets.find((o) => o.id === sc.id);
                      return (
                        <button
                          key={sc.id}
                          type="button"
                          onClick={() => selectSceneSynced(sc.id, true)}
                          className={`text-left studio-subcard p-2 space-y-1.5 transition-all ${
                            active ? "border-[#8A6CFF] ring-2 ring-[#8A6CFF]/25 bg-[#1B182E]" : "hover:border-[#49426A]"
                          }`}
                        >
                          <div className="relative h-20 rounded-[9px] overflow-hidden bg-[#0E0D17] border border-studio-border">
                            {sc.selected_asset_id && !isVid ? (
                              <AuthorizedImage assetId={sc.selected_asset_id} alt={`Scene ${sc.scene_number}`} className="w-full h-full object-cover" />
                            ) : sc.selected_asset_id && isVid ? (
                              <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-[#162C34] to-[#12111D] text-[10px] text-[#83EDC3]">
                                <Film className="h-4 w-4 mr-1" /> Clip
                              </div>
                            ) : (
                              <div className="w-full h-full flex items-center justify-center text-[10px] text-studio-subtle">
                                Pending
                              </div>
                            )}
                            <span className="absolute top-1 left-1 rounded bg-black/75 px-1.5 py-0.5 text-[9px] font-semibold text-white">
                              Scene {String(sc.scene_number).padStart(2, "0")}
                            </span>
                            <span className={`absolute bottom-1 right-1 rounded-full border px-1.5 py-0.2 text-[8px] font-medium ${getBadgeClasses(origin.tone)}`}>
                              {origin.label}
                            </span>
                          </div>
                          <div className="text-[11px] font-semibold text-studio-text truncate">
                            {sc.narrative_purpose || `Scene ${sc.scene_number}`}
                          </div>
                          <div className="text-[10px] text-studio-subtle">
                            {off ? `${formatShortTime(off.start)}–${formatShortTime(off.end)}` : `${sc.duration_sec}s`}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Compact Audio Summary Cards */}
                <div className="space-y-2 pt-2 border-t border-studio-border">
                  <button
                    type="button"
                    onClick={() => setLeftMode("audio")}
                    className="w-full text-left studio-subcard p-3 flex items-center justify-between gap-2 hover:border-[#49426A]"
                  >
                    <div>
                      <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                        <Mic className="h-3.5 w-3.5 text-[#83EDC3]" />
                        <span>Voice narration</span>
                      </div>
                      <div className="text-[11px] text-studio-muted">
                        {mediaSummary.narration_asset_id ? "Clean speech · Silence trimmed" : "Generates after script"}
                      </div>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses(mediaSummary.narration_asset_id ? "green" : "neutral")}`}>
                      {mediaSummary.narration_asset_id ? "Clean" : "Queued"}
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setLeftMode("audio")}
                    className="w-full text-left studio-subcard p-3 flex items-center justify-between gap-2 hover:border-[#49426A]"
                  >
                    <div>
                      <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                        <Music2 className="h-3.5 w-3.5 text-[#92C6FF]" />
                        <span>Background music</span>
                      </div>
                      <div className="text-[11px] text-studio-muted truncate max-w-[200px]">
                        {mediaSummary.music_track ? `${mediaSummary.music_track.license_name} · Auto-ducked` : "Choose or auto-select track"}
                      </div>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses(mediaSummary.music_asset_id ? "blue" : "neutral")}`}>
                      {mediaSummary.music_asset_id ? "Licensed" : "Select"}
                    </span>
                  </button>
                </div>
              </>
            )}

            {leftMode === "script" && (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-[14px] font-semibold text-studio-text">
                    Spoken script {activeScript ? `· v${activeScript.version_number}` : ""}
                  </h2>
                  <span className="text-[11px] text-studio-muted">
                    ~{Math.round(Math.max(10, ([scriptHook, scriptContext, scriptDevelopment, scriptFacts, scriptConclusion].join(" ").split(/\s+/).filter(Boolean).length || 0) / 2.4))}s
                  </span>
                </div>

                {isEditorialHold && (
                  <div className="rounded-[12px] border border-[#4B3C1F] bg-[#2C2416]/70 p-3.5 space-y-2.5">
                    <div className="flex items-center gap-2 text-[12px] font-semibold text-[#F2CA77]">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      <span>Editorial angle needs your adjustment</span>
                    </div>
                    <input
                      value={reviseTopic}
                      onChange={(e) => setReviseTopic(e.target.value)}
                      placeholder="Refine working topic..."
                      className="studio-input text-[12px]"
                    />
                    <textarea
                      rows={2}
                      value={reviseAngle}
                      onChange={(e) => setReviseAngle(e.target.value)}
                      placeholder="Suggest a sharper angle..."
                      className="studio-input text-[12px]"
                    />
                    <label className="flex items-center gap-2 text-[11px] text-studio-muted">
                      <input type="checkbox" checked={rerunResearch} onChange={(e) => setRerunResearch(e.target.checked)} />
                      <span>Gather fresh research sources</span>
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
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
                            "Updated editorial angle and queued re-check."
                          )
                        }
                        className="studio-btn-primary text-[11px] py-1.5"
                      >
                        Revise &amp; re-check
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          runAction(
                            () =>
                              apiRequest(`/api/v1/productions/${params.id}/override-editorial`, {
                                method: "POST",
                                body: JSON.stringify({ notes: overrideNotes }),
                              }),
                            "Editorial hold overridden. Drafting script."
                          )
                        }
                        className="studio-btn text-[11px] py-1.5"
                      >
                        Continue to script
                      </button>
                    </div>
                  </div>
                )}

                {(
                  [
                    { label: "Hook (first 3 seconds)", val: scriptHook, set: setScriptHook, rows: 2 },
                    { label: "Context", val: scriptContext, set: setScriptContext, rows: 2 },
                    { label: "Main story", val: scriptDevelopment, set: setScriptDevelopment, rows: 3 },
                    { label: "Supporting facts", val: scriptFacts, set: setScriptFacts, rows: 2 },
                    { label: "Conclusion", val: scriptConclusion, set: setScriptConclusion, rows: 2 },
                  ] as const
                ).map((f) => (
                  <div key={f.label}>
                    <label className="block text-[11px] font-medium text-studio-subtle mb-1">{f.label}</label>
                    <textarea
                      rows={f.rows}
                      value={f.val}
                      onChange={(e) => f.set(e.target.value)}
                      className="studio-input text-[12px]"
                    />
                  </div>
                ))}

                <button
                  type="button"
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
                    }, "Saved updated script. Re-render when ready to apply voice changes.")
                  }
                  className="studio-btn-primary w-full"
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>Save script changes</span>
                </button>
              </div>
            )}

            {leftMode === "captions" && (
              <div className="space-y-3">
                <div>
                  <h2 className="text-[14px] font-semibold text-studio-text">Timed word captions</h2>
                  <p className="text-[11px] text-studio-muted">Words stay synchronized and clear of YouTube controls.</p>
                </div>

                <div className="studio-subcard divide-y divide-studio-border text-[12px]">
                  <div className="px-3.5 py-2.5 flex items-center justify-between">
                    <span className="text-studio-muted">Word-synced highlighting</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("green")}`}>Active</span>
                  </div>
                  <div className="px-3.5 py-2.5 flex items-center justify-between">
                    <span className="text-studio-muted">Shorts safe placement</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("green")}`}>Passed</span>
                  </div>
                </div>

                {captions.length === 0 ? (
                  <p className="text-[12px] text-studio-subtle py-4 text-center">
                    Word-level captions appear automatically once narration is synthesized.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {captions.map((seg, idx) => (
                      <div key={idx} className="flex items-center gap-2">
                        <span className="text-[10px] text-studio-subtle w-12 shrink-0 font-mono">
                          {seg.start.toFixed(1)}s
                        </span>
                        <input
                          value={seg.text}
                          onChange={(e) => {
                            const next = [...captions];
                            next[idx] = { ...seg, text: e.target.value };
                            setCaptions(next);
                          }}
                          className="studio-input py-1.5 text-[12px]"
                        />
                      </div>
                    ))}
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () =>
                            apiRequest(`/api/v1/productions/${params.id}/captions`, {
                              method: "PUT",
                              body: JSON.stringify({ segments: captions }),
                            }),
                          "Captions updated. Click Render Final Short to burn updates into video."
                        )
                      }
                      className="studio-btn-primary w-full mt-2"
                    >
                      <Save className="h-3.5 w-3.5" />
                      <span>Save caption edits</span>
                    </button>
                  </div>
                )}
              </div>
            )}

            {leftMode === "audio" && (
              <div className="space-y-3.5">
                <div>
                  <h2 className="text-[14px] font-semibold text-studio-text">Narration &amp; music mix</h2>
                  <p className="text-[11px] text-studio-muted">Music automatically ducks smoothly under your narrator.</p>
                </div>

                <div className="studio-subcard p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-[12px]">
                    <span className="font-semibold text-studio-text flex items-center gap-1.5">
                      <Mic className="h-3.5 w-3.5 text-[#83EDC3]" /> Voice narration
                    </span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses(mediaSummary.narration_asset_id ? "green" : "neutral")}`}>
                      {mediaSummary.narration_asset_id ? "Clean" : "Pending"}
                    </span>
                  </div>
                  {mediaSummary.narration_asset_id ? (
                    <AuthorizedAudio assetId={mediaSummary.narration_asset_id} />
                  ) : (
                    <p className="text-[11px] text-studio-subtle">Narration will be generated automatically.</p>
                  )}
                </div>

                {mediaSummary.mixed_audio_asset_id && (
                  <div className="studio-subcard p-3.5 space-y-2">
                    <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                      <Volume2 className="h-3.5 w-3.5 text-[#C7B8FF]" /> Balanced final audio mix
                    </div>
                    <AuthorizedAudio assetId={mediaSummary.mixed_audio_asset_id} />
                  </div>
                )}

                <div className="studio-subcard p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2 text-[12px]">
                    <span className="font-semibold text-studio-text flex items-center gap-1.5">
                      <Music2 className="h-3.5 w-3.5 text-[#92C6FF]" /> Background music
                    </span>
                    {mediaSummary.music_track && (
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("blue")}`}>
                        {mediaSummary.music_track.license_name}
                      </span>
                    )}
                  </div>
                  {mediaSummary.music_asset_id && <AuthorizedAudio assetId={mediaSummary.music_asset_id} />}
                  <select
                    aria-label="Choose background music"
                    value={prod.music_asset_id || ""}
                    onChange={(e) => {
                      const val = e.target.value || null;
                      runAction(
                        () =>
                          apiRequest(`/api/v1/productions/${params.id}/music`, {
                            method: "PATCH",
                            body: JSON.stringify({ music_asset_id: val }),
                          }),
                        val ? "Updated soundtrack. Re-render when ready to apply." : "Cleared background music."
                      );
                    }}
                    className="studio-input text-[12px]"
                  >
                    <option value="">— No background music linked —</option>
                    {musicLibrary.map((t: any) => (
                      <option key={t.id} value={t.id}>
                        {t.storage_key?.split("/").pop() || t.id} ({t.rights?.license_name || "Licensed"})
                      </option>
                    ))}
                  </select>
                  <Link href="/settings" className="block text-[11px] text-[#C7B8FF] hover:underline">
                    Browse or upload more cleared music in Channel Settings →
                  </Link>
                </div>
              </div>
            )}

            {leftMode === "director" && (
              <div className="space-y-3.5">
                <div>
                  <h2 className="text-[14px] font-semibold text-studio-text">AI Director &amp; evidence</h2>
                  <p className="text-[11px] text-studio-muted">
                    Checks your opening hook, pacing, caption legibility, audio mix, and YouTube policy fit.
                  </p>
                </div>

                {detail.latest_ai_edit_report && (
                  <div className="studio-subcard p-3.5 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[12px] font-semibold text-studio-text">Creative health</span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(
                          detail.latest_ai_edit_report.youtube_policy_clear ? "green" : "yellow"
                        )}`}
                      >
                        {detail.latest_ai_edit_report.youtube_policy_clear ? "Policy clear" : "Check notes"}
                      </span>
                    </div>

                    {(
                      [
                        { key: "hook", label: "Hook" },
                        { key: "pacing", label: "Pacing" },
                        { key: "captions", label: "Captions" },
                        { key: "audio", label: "Audio balance" },
                        { key: "policy_safety", label: "YouTube policy" },
                      ] as const
                    ).map((m) => {
                      const val = Number(detail.latest_ai_edit_report.scores?.[m.key] ?? 0);
                      return (
                        <div key={m.key} className="space-y-1 text-[11px]">
                          <div className="flex justify-between">
                            <span className="text-studio-muted">{m.label}</span>
                            <span className="font-semibold text-studio-text">{val || "—"}</span>
                          </div>
                          <div className="h-1.5 rounded-full bg-studio-bg overflow-hidden">
                            <div className="h-full rounded-full bg-gradient-to-r from-[#6C4FF0] to-[#42D6A0]" style={{ width: `${Math.min(100, val)}%` }} />
                          </div>
                        </div>
                      );
                    })}
                    {detail.latest_ai_edit_report.director_notes && (
                      <p className="text-[11px] text-studio-muted pt-1">{detail.latest_ai_edit_report.director_notes}</p>
                    )}
                  </div>
                )}

                {storyboard && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      runAction(
                        () =>
                          apiRequest(`/api/v1/productions/${params.id}/ai-optimize-edit`, {
                            method: "POST",
                            body: JSON.stringify({ re_render: true, use_mock: false }),
                          }),
                        "AI Smart Optimize applied safe pacing and mix adjustments."
                      )
                    }
                    className="studio-btn-primary w-full"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>AI Smart Optimize &amp; Re-edit</span>
                  </button>
                )}

                {Object.keys(breakdown).length > 0 && (
                  <div className="studio-subcard p-3.5 space-y-2">
                    <div className="flex items-center justify-between text-[12px]">
                      <span className="font-semibold text-studio-text">Originality review</span>
                      <span className="text-[#83EDC3] font-semibold">{prod.originality_score ?? "—"}/100</span>
                    </div>
                    <div className="space-y-1.5 text-[11px]">
                      {SCORECARD_LABELS.map(({ key, label, max }) => (
                        <div key={key} className="flex items-center justify-between text-studio-muted">
                          <span>{label}</span>
                          <span className="text-studio-text font-medium">{Number(breakdown[key] ?? 0)}/{max}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="studio-subcard p-3.5 space-y-2">
                  <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#42D6A0]" />
                    <span>Verified research sources ({detail.sources?.length || 0})</span>
                  </div>
                  {(detail.sources || []).length === 0 ? (
                    <p className="text-[11px] text-studio-subtle">No external sources saved yet.</p>
                  ) : (
                    (detail.sources || []).map((s: any) => (
                      <div key={s.id} className="text-[11px] flex items-center justify-between gap-2">
                        <span className="text-studio-muted truncate">{s.title}</span>
                        {s.url && (
                          <a href={s.url} target="_blank" rel="noreferrer" className="text-[#C7B8FF] hover:underline shrink-0">
                            Open ↗
                          </a>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </section>

        {/* CENTER COLUMN: 9:16 Phone Monitor + Scrubbing Controls */}
        <section className="xl:col-span-4 studio-card flex flex-col justify-between p-4 min-h-[540px]">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1 rounded-[10px] border border-studio-border bg-studio-panel2 p-1">
              <button
                type="button"
                onClick={() => setMonitorMode("scene")}
                className={`rounded-[7px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  monitorMode === "scene" ? "bg-[#211B3A] text-white" : "text-studio-muted hover:text-white"
                }`}
              >
                {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")}` : "Scene"}
              </button>
              <button
                type="button"
                onClick={() => setMonitorMode("final")}
                className={`rounded-[7px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  monitorMode === "final" ? "bg-[#211B3A] text-white" : "text-studio-muted hover:text-white"
                }`}
              >
                Final cut
              </button>
            </div>

            <span className="text-[11px] text-studio-muted">
              {selectedScene ? `Scene ${String(selectedScene.scene_number).padStart(2, "0")} of ${String(scenes.length).padStart(2, "0")}` : "Preview monitor"}
            </span>
          </div>

          <div className="flex-1 flex items-center justify-center py-4">
            <div
              onClick={togglePlayPause}
              className="relative w-[220px] sm:w-[235px] aspect-[9/16] rounded-[24px] overflow-hidden border-[5px] border-[#29263A] bg-black shadow-[0_24px_60px_rgba(0,0,0,0.55)] cursor-pointer"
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
                  <div className="w-full h-full flex flex-col items-center justify-center p-5 text-center text-[12px] text-studio-subtle gap-2">
                    <Clapperboard className="h-6 w-6" />
                    <span>Final Short will appear here once rendered.</span>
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
                <div className="w-full h-full flex items-center justify-center p-4 text-center text-[12px] text-studio-subtle">
                  {selectedScene ? `Scene ${selectedScene.scene_number} visual is waiting.` : "Select a scene."}
                </div>
              )}

              {/* Toggleable YouTube Shorts UI Safe Zone */}
              {showSafeZone && (
                <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-2.5 text-[8px] font-medium text-white/80">
                  <div className="rounded bg-black/50 px-2 py-0.5 self-center border border-white/15">
                    Top Safe Area
                  </div>
                  <div className="space-y-1">
                    <div className="ml-auto w-7 text-center rounded bg-black/55 py-1 border border-white/15">
                      ♡<br />Share
                    </div>
                    <div className="rounded bg-[#FF7589]/20 border border-dashed border-[#FF7589]/70 px-2 py-1 text-center text-[#FF9AA8]">
                      Shorts Title / Channel Overlay Zone
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Scrubber + Controls */}
          <div className="space-y-2.5 pt-2 border-t border-studio-border/60">
            <div
              role="slider"
              aria-label="Timeline scrubber"
              aria-valuemin={0}
              aria-valuemax={Math.round(effectiveDurationSec)}
              aria-valuenow={Math.round(playheadSec)}
              tabIndex={0}
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                seekTimeline(ratio * effectiveDurationSec);
              }}
              className="relative h-1.5 rounded-full bg-studio-panel2 cursor-pointer"
            >
              <div
                className="h-full rounded-full bg-gradient-to-r from-[#8A6CFF] to-[#42D6A0]"
                style={{ width: `${playheadPct}%` }}
              />
              <div
                className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-3 w-3 rounded-full bg-white shadow"
                style={{ left: `${playheadPct}%` }}
              />
            </div>

            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => stepScene(-1)}
                  aria-label="Previous scene"
                  className="p-1.5 rounded-lg text-studio-muted hover:text-white hover:bg-studio-panel2"
                >
                  <SkipBack className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={togglePlayPause}
                  aria-label="Play or pause preview"
                  className="h-8 w-8 rounded-full bg-white text-studio-bg hover:brightness-95 flex items-center justify-center shadow"
                >
                  {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 ml-0.5" />}
                </button>
                <button
                  type="button"
                  onClick={() => stepScene(1)}
                  aria-label="Next scene"
                  className="p-1.5 rounded-lg text-studio-muted hover:text-white hover:bg-studio-panel2"
                >
                  <SkipForward className="h-4 w-4" />
                </button>
              </div>

              <span className="text-[11px] text-studio-muted tabular-nums">
                {formatShortTime(playheadSec)} / {formatShortTime(effectiveDurationSec)}
              </span>
            </div>

            <div className="flex items-center justify-between text-[11px] text-studio-muted">
              <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={showSafeZone}
                  onChange={(e) => setShowSafeZone(e.target.checked)}
                  className="accent-[#8A6CFF]"
                />
                <span>Show YouTube safe zone</span>
              </label>
              <span>1080 × 1920</span>
            </div>
          </div>
        </section>

        {/* RIGHT COLUMN: Scene Inspector (Selected scene | Advanced | History) */}
        <section className="xl:col-span-4 studio-card flex flex-col overflow-hidden min-h-[540px] max-h-[660px]">
          <div className="p-2 border-b border-studio-border flex gap-1 bg-studio-panel2/50 shrink-0">
            {(
              [
                { id: "scene", label: "Selected scene" },
                { id: "advanced", label: "Advanced" },
                { id: "history", label: "History" },
              ] as const
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setRightTab(t.id)}
                className={`rounded-[9px] px-3 py-1.5 text-[11px] font-medium transition-colors ${
                  rightTab === t.id ? "bg-[#211B3A] text-white border border-[#8A6CFF]/45" : "text-studio-muted hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {rightTab === "scene" && (
              <>
                {!selectedScene ? (
                  <p className="text-[12px] text-studio-subtle py-8 text-center">
                    Select any scene on the timeline or media grid to customize visuals, motion, or callouts.
                  </p>
                ) : (
                  <>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h2 className="text-[14px] font-semibold text-studio-text">
                          Scene {String(selectedScene.scene_number).padStart(2, "0")} · {selectedScene.narrative_purpose || "Visual beat"}
                        </h2>
                        <p className="text-[11px] text-studio-muted mt-0.5">
                          {selectedSceneOffset
                            ? `${formatShortTime(selectedSceneOffset.start)}–${formatShortTime(selectedSceneOffset.end)} · `
                            : ""}
                          {selectedScene.duration_sec} seconds
                        </p>
                      </div>
                      {selectedScene.visual_alignment && (
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses(
                            selectedScene.visual_alignment.aligned ? "green" : "yellow"
                          )}`}
                        >
                          {selectedScene.visual_alignment.match_score}% fit
                        </span>
                      )}
                    </div>

                    {selectedScene.narration_segment && (
                      <div className="studio-subcard p-3 text-[12px] text-studio-muted leading-relaxed">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-studio-subtle block mb-1">
                          Spoken line
                        </span>
                        {selectedScene.narration_segment}
                      </div>
                    )}

                    <div>
                      <label className="block text-[11px] font-medium text-studio-subtle mb-1">On-screen caption</label>
                      <textarea
                        rows={2}
                        value={editOnScreenText}
                        onChange={(e) => setEditOnScreenText(e.target.value)}
                        placeholder="Short headline callout for this moment..."
                        className="studio-input text-[12px]"
                      />
                    </div>

                    <div className="grid grid-cols-3 gap-2">
                      <div>
                        <label className="block text-[10px] font-medium text-studio-subtle mb-1">Camera motion</label>
                        <select value={editCamera} onChange={(e) => setEditCamera(e.target.value)} className="studio-input text-[11px] px-2">
                          {CAMERA_CHOICES.map((c) => (
                            <option key={c.value} value={c.value}>
                              {c.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-[10px] font-medium text-studio-subtle mb-1">Transition</label>
                        <select value={editTransition} onChange={(e) => setEditTransition(e.target.value)} className="studio-input text-[11px] px-2">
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
                          value={editDuration}
                          onChange={(e) => setEditDuration(e.target.value)}
                          className="studio-input text-[11px] px-2 font-mono"
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button type="button" disabled={busy} onClick={saveSelectedScene} className="studio-btn-primary text-[11px] py-1.5">
                        <Save className="h-3.5 w-3.5" />
                        <span>Save scene</span>
                      </button>
                      <button type="button" disabled={busy} onClick={regenerateSelectedScene} className="studio-btn text-[11px] py-1.5">
                        <RotateCcw className="h-3.5 w-3.5" />
                        <span>Regenerate</span>
                      </button>
                    </div>

                    {/* Swap Visual / Alternative Visuals */}
                    <div className="pt-3 border-t border-studio-border space-y-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <h3 className="text-[12px] font-semibold text-studio-text">Alternative visuals</h3>
                          <p className="text-[10px] text-studio-muted">Swap stock/archive matches or upload your own clip.</p>
                        </div>
                        <label className="studio-btn text-[10px] py-1 px-2.5 cursor-pointer">
                          <Upload className="h-3 w-3" />
                          <span>{uploadingCustomScene ? "Uploading..." : "Upload clip"}</span>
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

                      <div className="flex gap-2">
                        <input
                          value={candQuery}
                          onChange={(e) => setCandQuery(e.target.value)}
                          placeholder="Search visuals (optional)..."
                          className="studio-input text-[11px] py-1.5 flex-1"
                        />
                        <button type="button" disabled={searchingCands} onClick={handleSearchSceneCandidates} className="studio-btn text-[11px] py-1.5 shrink-0">
                          {searchingCands ? "Searching..." : "Find alternatives"}
                        </button>
                      </div>

                      {sceneCandidates.length > 0 && (
                        <div className="space-y-2">
                          {sceneCandidates.map((cand, idx) => (
                            <div key={idx} className="studio-subcard p-2 flex items-center gap-2.5">
                              <div className="h-10 w-10 rounded-lg overflow-hidden bg-black shrink-0 border border-studio-border">
                                {cand.preview_url || cand.thumb_url ? (
                                  // eslint-disable-next-line @next/next/no-img-element
                                  <img
                                    src={cand.preview_url || cand.thumb_url}
                                    alt={cand.title || `Option ${idx + 1}`}
                                    className="w-full h-full object-cover"
                                  />
                                ) : null}
                              </div>
                              <div className="min-w-0 flex-1">
                                <div className="text-[11px] font-medium text-studio-text truncate">
                                  {cand.title || `Alternative ${idx + 1}`}
                                </div>
                                <div className="text-[10px] text-studio-muted truncate">
                                  {cand.provider || "Archive"} {cand.license ? `· ${cand.license}` : ""}
                                </div>
                              </div>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => handleSelectCandidate(cand)}
                                className="studio-btn text-[10px] py-1 px-2 border-[#8A6CFF]/50 text-[#C7B8FF] shrink-0"
                              >
                                Use this
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </>
                )}
              </>
            )}

            {rightTab === "advanced" && (
              <div className="space-y-3.5 text-[12px]">
                <div>
                  <h2 className="text-[13px] font-semibold text-studio-text">Advanced &amp; technical diagnostics</h2>
                  <p className="text-[11px] text-studio-muted">
                    Detailed scene prompts, internal state, worker logs, and recovery tools.
                  </p>
                </div>

                {selectedScene && (
                  <div className="studio-subcard p-3 space-y-2.5">
                    <div>
                      <label className="block text-[10px] font-medium text-studio-subtle mb-1">Generation prompt</label>
                      <textarea
                        rows={3}
                        value={editPrompt}
                        onChange={(e) => setEditPrompt(e.target.value)}
                        className="studio-input text-[11px] font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-medium text-studio-subtle mb-1">Visual treatment type</label>
                      <select value={editVisualType} onChange={(e) => setEditVisualType(e.target.value)} className="studio-input text-[11px]">
                        {VISUAL_TYPE_OPTIONS.map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </div>
                    <button type="button" disabled={busy} onClick={saveSelectedScene} className="studio-btn text-[11px]">
                      Save technical scene spec
                    </button>
                  </div>
                )}

                <div className="studio-subcard p-3 space-y-1.5 font-mono text-[11px]">
                  <div className="flex justify-between">
                    <span className="text-studio-subtle">Internal state:</span>
                    <span className="text-studio-text">{prod.state}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-studio-subtle">Est. cost:</span>
                    <span className="text-[#83EDC3]">${Number(prod.estimated_cost_usd || 0).toFixed(4)}</span>
                  </div>
                  {prod.last_error && (
                    <div className="pt-1 text-[#FF9AA8] break-words">Last error: {prod.last_error}</div>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => runAction(() => apiRequest(`/api/v1/productions/${params.id}/retry`, { method: "POST" }), "Retry queued.")}
                    className="studio-btn text-[11px]"
                  >
                    <RotateCcw className="h-3 w-3" />
                    <span>Retry step</span>
                  </button>
                  {isStoryboardCheckpoint && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=true`, { method: "POST" }),
                          "Storyboard dry-run completed."
                        )
                      }
                      className="studio-btn text-[11px]"
                    >
                      Dry-run (Mock)
                    </button>
                  )}
                  {prod.state !== "CANCELLED" && prod.state !== "PUBLISHED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () =>
                            apiRequest(`/api/v1/productions/${params.id}/cancel`, {
                              method: "POST",
                              body: JSON.stringify({ reason: "Archived from Studio Advanced drawer" }),
                            }),
                          "Production archived."
                        )
                      }
                      className="studio-btn-quiet text-[#FF9AA8] text-[11px]"
                    >
                      <XCircle className="h-3 w-3" />
                      <span>Archive Short</span>
                    </button>
                  )}
                </div>

                <div className="space-y-2 pt-1">
                  <div className="text-[11px] font-semibold text-studio-subtle flex items-center gap-1.5">
                    <Terminal className="h-3.5 w-3.5" />
                    <span>Worker logs ({detail.agent_runs?.length || 0})</span>
                  </div>
                  <div className="space-y-1.5 max-h-48 overflow-y-auto">
                    {(detail.agent_runs || []).map((r: any) => (
                      <div key={r.id} className="studio-subcard px-2.5 py-2 text-[10px] font-mono">
                        <div className="flex justify-between">
                          <span className="text-studio-text">{r.worker_name}</span>
                          <span className={r.status === "completed" ? "text-[#83EDC3]" : "text-[#F2CA77]"}>{r.status}</span>
                        </div>
                        <div className="text-studio-subtle">
                          {r.provider || "—"} · {r.model || "—"}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {rightTab === "history" && (
              <div className="space-y-3 text-[12px]">
                <h2 className="text-[13px] font-semibold text-studio-text">Revisions &amp; decision log</h2>
                {(detail.scripts || []).map((sv: any) => (
                  <div key={sv.id} className="studio-subcard p-3 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-studio-text">Script version {sv.version_number}</span>
                      {sv.is_active && (
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("green")}`}>
                          Active
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-studio-muted line-clamp-2">{sv.hook}</p>
                  </div>
                ))}
                {(detail.approvals || []).map((ap: any) => (
                  <div key={ap.id} className="studio-subcard p-3 flex items-center justify-between text-[11px]">
                    <span className="text-studio-text">
                      <Check className="inline h-3 w-3 text-[#42D6A0] mr-1" />
                      {ap.stage} · {ap.decision}
                    </span>
                    <span className="text-studio-subtle">
                      {ap.created_at ? new Date(ap.created_at).toLocaleDateString() : ""}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>

      {/* BOTTOM FULL-WIDTH SYNCED PRODUCTION TIMELINE */}
      <section className="studio-card overflow-hidden">
        <div className="px-4 py-2.5 border-b border-studio-border flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <span className="text-[13px] font-semibold text-studio-text">Production timeline</span>
            <span className="text-[11px] text-studio-muted">
              Click any moment to inspect or swap visuals · {formatShortTime(effectiveDurationSec)} total
            </span>
          </div>

          <div className="flex items-center gap-2 text-studio-muted">
            <button
              type="button"
              onClick={() => setTimelineZoom((z) => Math.max(100, z - 25))}
              aria-label="Zoom out timeline"
              className="p-1 hover:text-white"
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
              aria-label="Timeline zoom"
              className="w-20 accent-[#8A6CFF]"
            />
            <button
              type="button"
              onClick={() => setTimelineZoom((z) => Math.min(240, z + 25))}
              aria-label="Zoom in timeline"
              className="p-1 hover:text-white"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="p-4 overflow-x-auto">
          <div className="space-y-2.5" style={{ minWidth: `${timelineZoom}%` }}>
            {/* Ruler */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 sm:col-span-1" />
              <div className="col-span-10 sm:col-span-11 flex justify-between text-[10px] font-mono text-studio-subtle">
                <span>00:00</span>
                <span>{formatShortTime(effectiveDurationSec * 0.25)}</span>
                <span>{formatShortTime(effectiveDurationSec * 0.5)}</span>
                <span>{formatShortTime(effectiveDurationSec * 0.75)}</span>
                <span>{formatShortTime(effectiveDurationSec)}</span>
              </div>
            </div>

            {/* Word Captions Track */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 sm:col-span-1 flex items-center gap-1.5 text-[11px] text-studio-muted">
                <button type="button" onClick={() => setShowTextTrack((v) => !v)} className="hover:text-white">
                  {showTextTrack ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-studio-subtle" />}
                </button>
                <span className="truncate">Captions</span>
              </div>
              <div className="col-span-10 sm:col-span-11 relative h-7 flex items-center gap-1">
                {showTextTrack && scenes.length > 0 ? (
                  scenes.map((sc) => {
                    const widthPct = Math.max(10, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                    return (
                      <button
                        key={sc.id}
                        type="button"
                        onClick={() => {
                          selectSceneSynced(sc.id);
                          setLeftMode("captions");
                        }}
                        style={{ width: `${widthPct}%` }}
                        className="h-6 rounded-md bg-[#241E42] hover:bg-[#2F2757] border border-[#8A6CFF]/35 px-2 text-left text-[10px] text-[#D7CEFF] truncate"
                      >
                        {sc.on_screen_text || sc.narration_segment || `Beat ${sc.scene_number}`}
                      </button>
                    );
                  })
                ) : (
                  <div className="h-6 w-full rounded bg-studio-panel2 border border-dashed border-studio-border px-2.5 flex items-center text-[10px] text-studio-subtle">
                    Timed caption beats appear here
                  </div>
                )}
                <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/80 z-20" style={{ left: `${playheadPct}%` }} />
              </div>
            </div>

            {/* Video Scenes Track */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 sm:col-span-1 flex items-center gap-1.5 text-[11px] text-studio-muted">
                <button type="button" onClick={() => setShowVideoTrack((v) => !v)} className="hover:text-white">
                  {showVideoTrack ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-studio-subtle" />}
                </button>
                <span className="truncate">Scenes</span>
              </div>
              <div className="col-span-10 sm:col-span-11 relative h-12 flex items-center gap-1">
                {showVideoTrack && scenes.length > 0 ? (
                  scenes.map((sc, idx) => {
                    const widthPct = Math.max(10, (Number(sc.duration_sec || 5) / plannedTotalSec) * 100);
                    const isSel = selectedScene?.id === sc.id;
                    const isVid = sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
                    return (
                      <React.Fragment key={sc.id}>
                        <button
                          type="button"
                          onClick={() => selectSceneSynced(sc.id, true)}
                          style={{ width: `${widthPct}%` }}
                          className={`relative h-11 rounded-[9px] border overflow-hidden text-left transition-all ${
                            isSel
                              ? "border-[#8A6CFF] ring-2 ring-[#8A6CFF]/35"
                              : "border-studio-border hover:border-[#49426A]"
                          } bg-studio-panel2`}
                        >
                          {sc.selected_asset_id && !isVid && (
                            <AuthorizedImage
                              assetId={sc.selected_asset_id}
                              alt={`Scene ${sc.scene_number}`}
                              className="absolute inset-0 w-full h-full object-cover opacity-70"
                            />
                          )}
                          <div className="relative z-10 h-full w-full bg-gradient-to-r from-black/75 via-black/35 to-black/60 px-2 py-1 flex flex-col justify-between">
                            <span className="text-[10px] font-semibold text-white">
                              Scene {String(sc.scene_number).padStart(2, "0")}
                            </span>
                            <span className="text-[9px] text-slate-300 truncate">{sc.duration_sec}s</span>
                          </div>
                        </button>
                        {idx < scenes.length - 1 && (
                          <button
                            type="button"
                            onClick={() => {
                              selectSceneSynced(sc.id);
                              setRightTab("scene");
                            }}
                            title="Edit transition"
                            className="z-10 -mx-2 shrink-0 h-5 w-5 rounded bg-studio-surface border border-studio-border flex items-center justify-center text-[10px] text-studio-muted hover:text-white"
                          >
                            {sc.transition === "cut" ? "|" : "⋈"}
                          </button>
                        )}
                      </React.Fragment>
                    );
                  })
                ) : (
                  <div className="h-11 w-full rounded bg-studio-panel2 border border-dashed border-studio-border px-3 flex items-center text-[11px] text-studio-subtle">
                    Scene clips appear here once the storyboard is generated
                  </div>
                )}
                <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/80 z-20" style={{ left: `${playheadPct}%` }} />
              </div>
            </div>

            {/* Narration Waveform Track */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 sm:col-span-1 flex items-center gap-1.5 text-[11px] text-studio-muted">
                <Mic className="h-3 w-3 text-[#42D6A0]" />
                <span className="truncate">Narration</span>
              </div>
              <div className="col-span-10 sm:col-span-11 relative">
                <TimelineWaveform
                  seed={String(mediaSummary.narration_asset_id || prod.id || "voice")}
                  active={Boolean(mediaSummary.narration_asset_id)}
                  tone="emerald"
                  label={mediaSummary.narration_asset_id ? "Clean voiceover narration" : "Narration pending"}
                  actionLabel="Mix"
                  onAction={() => setLeftMode("audio")}
                />
                <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/80 z-20" style={{ left: `${playheadPct}%` }} />
              </div>
            </div>

            {/* Music Waveform Track */}
            <div className="grid grid-cols-12 items-center gap-2">
              <div className="col-span-2 sm:col-span-1 flex items-center gap-1.5 text-[11px] text-studio-muted">
                <Music2 className="h-3 w-3 text-[#6BB5FF]" />
                <span className="truncate">Music</span>
              </div>
              <div className="col-span-10 sm:col-span-11 relative">
                <TimelineWaveform
                  seed={String(mediaSummary.music_asset_id || "music-bed")}
                  active={Boolean(mediaSummary.music_asset_id)}
                  tone="sky"
                  label={
                    mediaSummary.music_track
                      ? `${mediaSummary.music_track.licensor_name} · ${mediaSummary.music_track.license_name}`
                      : "Select a licensed track"
                  }
                  actionLabel="Choose"
                  onAction={() => setLeftMode("audio")}
                />
                <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/80 z-20" style={{ left: `${playheadPct}%` }} />
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
