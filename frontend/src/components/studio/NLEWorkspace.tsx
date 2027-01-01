"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { StudioSkeleton } from "@/components/ui/Skeleton";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { StudioHeader } from "@/components/studio/StudioHeader";
import { StudioLeftPanel, type StudioLeftTab } from "@/components/studio/StudioLeftPanel";
import { PreviewMonitor } from "@/components/studio/PreviewMonitor";
import { ContextInspector, type InspectorContext } from "@/components/studio/ContextInspector";
import { MultiTrackTimeline } from "@/components/studio/MultiTrackTimeline";
import { InlineReviewDrawer } from "@/components/studio/InlineReviewDrawer";
import { ProductionProgressBar } from "@/components/studio/ProductionProgressBar";
import { useToast } from "@/components/ui/ToastProvider";
import { analyzeProductionConsistency } from "@/lib/consistency";
import type { ChannelProfile, MusicTrackItem } from "@/lib/types";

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

interface EditSnapshot {
  script: {
    hook: string;
    context: string;
    development: string;
    facts: string;
    conclusion: string;
  };
  captions: Array<{ start: number; end: number; text: string }>;
  scene: {
    prompt: string;
    onScreenText: string;
    camera: string;
    transition: string;
    visualType: string;
    duration: string;
  };
}

export function NLEWorkspace({ productionId }: { productionId: string }) {
  const params = { id: productionId };
  const router = useRouter();
  const { showToast } = useToast();
  const [reviewOpen, setReviewOpen] = useState(false);

  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [allProductions, setAllProductions] = useState<Array<Record<string, any>>>([]);
  const [musicLibrary, setMusicLibrary] = useState<MusicTrackItem[]>([]);
  const [captions, setCaptions] = useState<Array<{ start: number; end: number; text: string }>>([]);

  const [leftTab, setLeftTab] = useState<StudioLeftTab>("media");
  const [rightContext, setRightContext] = useState<InspectorContext>("scene");
  const [mobileTab, setMobileTab] = useState<"scenes" | "script" | "audio" | "director">("scenes");
  const [monitorMode, setMonitorMode] = useState<"scene" | "final">("final");
  const [showSafeZone, setShowSafeZone] = useState(false);
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);

  const monitorVideoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadSec, setPlayheadSec] = useState(0);
  const [mediaDurationSec, setMediaDurationSec] = useState(0);

  // Editable states
  const [scriptFields, setScriptFields] = useState({
    hook: "",
    context: "",
    development: "",
    facts: "",
    conclusion: "",
  });
  const [sceneEdits, setSceneEdits] = useState({
    prompt: "",
    onScreenText: "",
    camera: "zoom_in",
    transition: "crossfade",
    visualType: "ai_image",
    duration: "5.0",
  });
  const [loadedScriptId, setLoadedScriptId] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  // Real local Undo / Redo history for unsaved edits
  const [undoStack, setUndoStack] = useState<EditSnapshot[]>([]);
  const [redoStack, setRedoStack] = useState<EditSnapshot[]>([]);

  const [candQuery, setCandQuery] = useState("");
  const [sceneCandidates, setSceneCandidates] = useState<Array<Record<string, any>>>([]);
  const [searchingCands, setSearchingCands] = useState(false);
  const [uploadingCustom, setUploadingCustom] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pushUndo = useCallback(() => {
    setUndoStack((prev) => [
      ...prev.slice(-19),
      {
        script: { ...scriptFields },
        captions: captions.map((c) => ({ ...c })),
        scene: { ...sceneEdits },
      },
    ]);
    setRedoStack([]);
    setDirty(true);
  }, [scriptFields, captions, sceneEdits]);

  const handleUndo = () => {
    if (undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setRedoStack((r) => [
      ...r,
      {
        script: { ...scriptFields },
        captions: captions.map((c) => ({ ...c })),
        scene: { ...sceneEdits },
      },
    ]);
    setUndoStack((u) => u.slice(0, -1));
    setScriptFields(prev.script);
    setCaptions(prev.captions);
    setSceneEdits(prev.scene);
    setDirty(true);
  };

  const handleRedo = () => {
    if (redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setUndoStack((u) => [
      ...u,
      {
        script: { ...scriptFields },
        captions: captions.map((c) => ({ ...c })),
        scene: { ...sceneEdits },
      },
    ]);
    setRedoStack((r) => r.slice(0, -1));
    setScriptFields(next.script);
    setCaptions(next.captions);
    setSceneEdits(next.scene);
    setDirty(true);
  };

  const load = useCallback(() => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${params.id}`)
      .then((d) => {
        setDetail(d);
        setError(null);
        const loadedScenes: Array<Record<string, any>> = d.storyboard?.scenes || [];
        setSelectedSceneId((prev) => {
          if (prev && loadedScenes.some((s) => s.id === prev)) return prev;
          return loadedScenes[0]?.id ?? null;
        });
        if (!d.production.final_video_asset_id && loadedScenes.length > 0) {
          setMonitorMode("scene");
        }
        if (d.production.state === "AWAITING_OWNER_ACTION" && !d.storyboard) {
          setLeftTab((cur) => (cur === "media" ? "script" : cur));
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load production."));

    apiRequest<{ segments: Array<{ start: number; end: number; text: string }> }>(
      `/api/v1/productions/${params.id}/captions`
    )
      .then((c) => setCaptions(c.segments || []))
      .catch(() => null);
  }, [params.id]);

  useEffect(() => {
    load();
    apiRequest<ChannelProfile | null>("/api/v1/channel").then(setChannel).catch(() => null);
    apiRequest<MusicTrackItem[]>("/api/v1/assets/music-library").then(setMusicLibrary).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/productions").then(setAllProductions).catch(() => null);
  }, [load]);

  const currentState = detail?.production?.state;
  useEffect(() => {
    const ms = currentState && ACTIVE_PIPELINE_STATES.has(currentState) ? 4500 : 20000;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, ms);
    return () => clearInterval(timer);
  }, [currentState, load]);

  const scenes: Array<Record<string, any>> = detail?.storyboard?.scenes || [];
  const selectedScene = scenes.find((s) => s.id === selectedSceneId) || scenes[0] || null;
  const consistencyReport = useMemo(
    () => analyzeProductionConsistency(scenes, channel, detail?.production?.working_topic || ""),
    [scenes, channel, detail?.production?.working_topic]
  );
  const selectedSceneConsistency =
    consistencyReport.scenes.find((c) => c.sceneId === selectedScene?.id) || null;

  useEffect(() => {
    if (!selectedScene) return;
    setSceneEdits({
      prompt: selectedScene.generation_prompt || "",
      onScreenText: selectedScene.on_screen_text || "",
      camera: selectedScene.camera_direction || "zoom_in",
      transition: selectedScene.transition || "crossfade",
      visualType: selectedScene.visual_type || "ai_image",
      duration: String(selectedScene.duration_sec ?? 5.0),
    });
    setSceneCandidates([]);
  }, [selectedScene?.id]);

  const activeScript = detail?.scripts?.[0];
  useEffect(() => {
    if (!activeScript || activeScript.id === loadedScriptId) return;
    setScriptFields({
      hook: activeScript.hook || "",
      context: activeScript.context || "",
      development: activeScript.development || "",
      facts: activeScript.supporting_facts || "",
      conclusion: activeScript.conclusion || "",
    });
    setLoadedScriptId(activeScript.id);
    setDirty(false);
  }, [activeScript?.id, loadedScriptId]);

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
    monitorMode === "scene"
      ? Number(selectedScene?.duration_sec || mediaDurationSec || 4.5)
      : mediaDurationSec > 0
        ? mediaDurationSec
        : Number(detail?.production?.actual_duration_sec || plannedTotalSec) || 1;

  const seekTimeline = useCallback(
    (targetSec: number) => {
      const clamped = Math.max(0, Math.min(targetSec, effectiveDurationSec));
      setPlayheadSec(clamped);
      if (monitorVideoRef.current && Number.isFinite(monitorVideoRef.current.duration)) {
        monitorVideoRef.current.currentTime = Math.min(clamped, monitorVideoRef.current.duration);
      }
      if (monitorMode === "final") {
        const mapped = (clamped / effectiveDurationSec) * plannedTotalSec;
        const hit =
          sceneOffsets.find((o) => mapped >= o.start && mapped < o.end) || sceneOffsets[sceneOffsets.length - 1];
        if (hit) setSelectedSceneId(hit.id);
      }
    },
    [effectiveDurationSec, monitorMode, plannedTotalSec, sceneOffsets]
  );

  const togglePlayPause = useCallback(() => {
    const vid = monitorVideoRef.current;
    if (!vid) {
      if (detail?.production?.final_video_asset_id && monitorMode !== "final") {
        setMonitorMode("final");
      }
      return;
    }
    if (vid.paused) vid.play().catch(() => null);
    else vid.pause();
  }, [detail?.production?.final_video_asset_id, monitorMode]);

  const selectSceneSynced = useCallback(
    (scId: string, switchMonitor = false) => {
      setSelectedSceneId(scId);
      if (switchMonitor) {
        setMonitorMode("scene");
        setPlayheadSec(0);
        return;
      }
      if (monitorMode === "scene") {
        setPlayheadSec(0);
        return;
      }
      const offset = sceneOffsets.find((o) => o.id === scId);
      if (offset) {
        const mapped = (offset.start / plannedTotalSec) * effectiveDurationSec;
        setPlayheadSec(mapped);
        if (monitorVideoRef.current) {
          monitorVideoRef.current.currentTime = mapped;
        }
      }
    },
    [sceneOffsets, plannedTotalSec, effectiveDurationSec, monitorMode]
  );

  const stepScene = useCallback(
    (delta: -1 | 1) => {
      if (scenes.length === 0) return;
      const idx = Math.max(0, scenes.findIndex((s) => s.id === selectedScene?.id));
      const next = scenes[Math.max(0, Math.min(scenes.length - 1, idx + delta))];
      if (next) selectSceneSynced(next.id);
    },
    [scenes, selectedScene?.id, selectSceneSynced]
  );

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

  const runAction = async (fn: () => Promise<void>, successText: string, clearDirty = false) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      if (clearDirty) setDirty(false);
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

  if (error && !detail) {
    return (
      <div className="max-w-md mx-auto my-12 studio-card p-6 space-y-3 text-center">
        <ErrorBanner message={error} onRetry={load} />
        <Link href="/studio" className="studio-btn">
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Production Studio</span>
        </Link>
      </div>
    );
  }

  if (!detail) {
    return <StudioSkeleton />;
  }

  const prod = detail.production;
  const storyboard = detail.storyboard;
  const mediaSummary = detail.media_summary || {};
  const isRunning = ACTIVE_PIPELINE_STATES.has(prod.state);
  const isEditorialHold = prod.state === "AWAITING_OWNER_ACTION" && !storyboard;
  const isStoryboardCheckpoint = prod.state === "AWAITING_OWNER_ACTION" && storyboard && !storyboard.owner_approved;
  const selectedOffset = sceneOffsets.find((o) => o.id === selectedScene?.id);

  const activeCaptionText =
    captions.find((c) => playheadSec >= c.start && playheadSec <= c.end)?.text ||
    selectedScene?.on_screen_text ||
    null;

  const handleSaveScene = () => {
    if (!selectedScene) return;
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            generation_prompt: sceneEdits.prompt,
            on_screen_text: sceneEdits.onScreenText || null,
            camera_direction: sceneEdits.camera,
            transition: sceneEdits.transition,
            visual_type: sceneEdits.visualType,
            duration_sec: Number(sceneEdits.duration) || 5.0,
          }),
        }),
      `Saved Scene ${selectedScene.scene_number}. Re-render when ready.`,
      true
    );
  };

  const handleRegenerateSceneById = (sceneId: string) => {
    const target = scenes.find((s) => s.id === sceneId);
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/scenes/${sceneId}/regenerate`, {
          method: "POST",
        }),
      `Regenerating Scene ${target?.scene_number ?? ""}.`
    );
  };

  const handleRegenerateScene = () => {
    if (!selectedScene) return;
    handleRegenerateSceneById(selectedScene.id);
  };

  const handleSearchCandidates = async () => {
    if (!selectedScene) return;
    setSearchingCands(true);
    try {
      const qParam = candQuery.trim() ? `?q=${encodeURIComponent(candQuery.trim())}&limit=6` : "?limit=6";
      const res = await apiRequest<Array<Record<string, any>>>(
        `/api/v1/productions/${params.id}/scenes/${selectedScene.id}/candidates${qParam}`
      );
      setSceneCandidates(res);
      if (res.length === 0) showToast("No close matches found. Try a broader keyword.");
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not load alternatives.", "error");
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
      `Swapped visual for Scene ${selectedScene.scene_number}. Re-render to apply.`
    );
    setSceneCandidates([]);
  };

  const handleUploadCustom = async (file: File) => {
    if (!selectedScene) return;
    setUploadingCustom(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiRequest(`/api/v1/productions/${params.id}/scenes/${selectedScene.id}/upload`, {
        method: "POST",
        body: fd,
      });
      showToast(`Uploaded "${file.name}" onto Scene ${selectedScene.scene_number}.`, "success");
      load();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Upload failed.", "error");
    } finally {
      setUploadingCustom(false);
    }
  };

  const handleSaveScript = () => {
    runAction(async () => {
      await apiRequest(`/api/v1/productions/${params.id}/script`, {
        method: "PATCH",
        body: JSON.stringify({
          hook: scriptFields.hook,
          context: scriptFields.context,
          development: scriptFields.development,
          supporting_facts: scriptFields.facts,
          conclusion: scriptFields.conclusion,
        }),
      });
      setLoadedScriptId(null);
    }, "Saved script version. Re-render to regenerate voiceover.", true);
  };

  const handleSaveCaptions = () => {
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/captions`, {
          method: "PUT",
          body: JSON.stringify({ segments: captions }),
        }),
      "Captions saved. Click AI Render Final Short to burn changes into video.",
      true
    );
  };

  const handleSelectMusic = (musicAssetId: string | null) => {
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/music`, {
          method: "PATCH",
          body: JSON.stringify({ music_asset_id: musicAssetId }),
        }),
      musicAssetId ? "Updated background music. Re-render to apply." : "Removed background music."
    );
  };

  const handleAiOptimize = () => {
    runAction(
      () =>
        apiRequest(`/api/v1/productions/${params.id}/ai-optimize-edit`, {
          method: "POST",
          body: JSON.stringify({ re_render: true, use_mock: false }),
        }),
      "AI Director optimized pacing, captions, audio balance, and policy safety."
    );
  };

  const handleRenderOrApprove = () => {
    if (isStoryboardCheckpoint) {
      runAction(
        () => apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=false`, { method: "POST" }),
        "Storyboard approved. Building scenes, audio, and final cut."
      );
      return;
    }
    runAction(
      () => apiRequest(`/api/v1/productions/${params.id}/rebuild-edit`, { method: "POST" }),
      "Render started with your latest scenes, captions, and mix."
    );
  };

  return (
    <div className="h-full flex flex-col lg:overflow-hidden bg-studio-bg">
      <StudioHeader
        production={prod}
        allProductions={allProductions}
        channelName={channel?.channel_name}
        effectiveDurationSec={effectiveDurationSec}
        scenesCount={scenes.length}
        consistencyScore={consistencyReport.overallScore}
        renderIsStale={Boolean(mediaSummary.render_is_stale)}
        isRunning={isRunning}
        isStoryboardCheckpoint={Boolean(isStoryboardCheckpoint)}
        isScriptCheckpoint={Boolean(isEditorialHold && activeScript)}
        dirtyLabel={dirty ? "Unsaved edits" : "All saved"}
        canUndo={undoStack.length > 0}
        canRedo={redoStack.length > 0}
        busy={busy}
        onUndo={handleUndo}
        onRedo={handleRedo}
        onSwitchProduction={(id) => router.push(`/studio/${id}`)}
        onAiOptimize={handleAiOptimize}
        onRenderOrApproveStoryboard={handleRenderOrApprove}
        onOpenReview={() => setReviewOpen(true)}
      />

      {(detail.pipeline_progress?.is_active || isRunning) && (
        <ProductionProgressBar variant="banner" progress={detail.pipeline_progress} />
      )}

      {error && (
        <div className="px-3 py-1.5 border-b border-[#242429] bg-[#141417] shrink-0">
          <ErrorBanner message={error} onDismiss={() => setError(null)} />
        </div>
      )}

      {isEditorialHold && activeScript && (
        <div className="px-3 py-2 border-b border-[#242429] bg-[#18181D] flex flex-wrap items-center justify-between gap-2 shrink-0">
          <span className="text-[12px] text-[#F5F5F7]">
            Script draft is ready. Tweak it on the left or click approve to auto-produce visuals, voiceover &amp; captions.
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              runAction(
                () =>
                  apiRequest(`/api/v1/productions/${params.id}/approve-script`, {
                    method: "POST",
                    body: JSON.stringify({
                      title: prod.title,
                      proposed_youtube_title: prod.title,
                      hook: scriptFields.hook,
                      context: scriptFields.context,
                      development: scriptFields.development,
                      supporting_facts: scriptFields.facts,
                      conclusion: scriptFields.conclusion,
                      use_mock: false,
                    }),
                  }),
                "Script approved! Auto-producing Short."
              )
            }
            className="studio-btn-primary !py-1 !px-3 text-[11px]"
          >
            Approve Script &amp; Auto-Produce
          </button>
        </div>
      )}

      {/* DESKTOP EDGE-TO-EDGE 3-PANEL CAPCUT/DESCRIPT NLE + BOTTOM MULTI-TRACK TIMELINE */}
      <div className="hidden lg:flex flex-1 min-h-0 flex-col overflow-hidden">
        <div className="flex-1 min-h-0 grid grid-cols-[310px_minmax(0,1fr)_296px] divide-x divide-[#242429] overflow-hidden">
          <div className="min-w-0 min-h-0 overflow-hidden">
            <StudioLeftPanel
              tab={leftTab}
              onTabChange={setLeftTab}
              production={prod}
              detail={detail}
              scenes={scenes}
              sceneOffsets={sceneOffsets}
              selectedSceneId={selectedScene?.id || null}
              musicLibrary={musicLibrary}
              captions={captions}
              onCaptionsChange={(next) => {
                pushUndo();
                setCaptions(next);
              }}
              onSaveCaptions={handleSaveCaptions}
              scriptFields={scriptFields}
              onScriptChange={(field, val) => {
                pushUndo();
                setScriptFields((prev) => ({ ...prev, [field]: val }));
              }}
              onSaveScript={handleSaveScript}
              onSelectScene={(id, switchMon) => {
                selectSceneSynced(id, switchMon);
                setRightContext("scene");
              }}
              onSelectMusic={handleSelectMusic}
              onAiOptimize={handleAiOptimize}
              onReviseEditorial={(topic, angle, rerun) =>
                runAction(
                  () =>
                    apiRequest(`/api/v1/productions/${params.id}/revise-editorial`, {
                      method: "POST",
                      body: JSON.stringify({
                        working_topic: topic,
                        editorial_angle: angle || undefined,
                        rerun_research: rerun,
                      }),
                    }),
                  "Editorial angle updated."
                )
              }
              onOverrideEditorial={() =>
                runAction(
                  () =>
                    apiRequest(`/api/v1/productions/${params.id}/override-editorial`, {
                      method: "POST",
                      body: JSON.stringify({ notes: "" }),
                    }),
                  "Continuing to script development."
                )
              }
              onRegenerateSceneById={handleRegenerateSceneById}
              consistencyReport={consistencyReport}
              isEditorialHold={isEditorialHold}
              busy={busy}
            />
          </div>

          <div className="min-w-0 min-h-0 overflow-hidden">
            <PreviewMonitor
              production={prod}
              pipelineProgress={detail.pipeline_progress}
              selectedScene={selectedScene}
              scenesCount={scenes.length}
              monitorMode={monitorMode}
              onMonitorModeChange={setMonitorMode}
              showSafeZone={showSafeZone}
              onToggleSafeZone={() => setShowSafeZone((v) => !v)}
              isPlaying={isPlaying}
              playheadSec={playheadSec}
              effectiveDurationSec={effectiveDurationSec}
              activeCaptionText={activeCaptionText}
              videoRef={monitorVideoRef}
              onLoadedMetadata={setMediaDurationSec}
              onTimeUpdate={(cur, dur) => {
                setPlayheadSec(cur);
                if (dur > 0) {
                  const mapped = (cur / dur) * plannedTotalSec;
                  const hit = sceneOffsets.find((o) => mapped >= o.start && mapped < o.end);
                  if (hit && hit.id !== selectedSceneId) setSelectedSceneId(hit.id);
                }
              }}
              onPlayStateChange={setIsPlaying}
              onTogglePlay={togglePlayPause}
              onSeek={seekTimeline}
              onStepScene={stepScene}
            />
          </div>

          <div className="min-w-0 min-h-0 overflow-hidden">
            <ContextInspector
              context={rightContext}
              onContextChange={setRightContext}
              production={prod}
              detail={detail}
              selectedScene={selectedScene}
              selectedOffset={selectedOffset}
              sceneConsistency={selectedSceneConsistency}
              rubricLabel={consistencyReport.rubric.label}
              sceneEdits={sceneEdits}
              onSceneEditChange={(field, val) => {
                pushUndo();
                setSceneEdits((prev) => ({ ...prev, [field]: val }));
              }}
              onSaveScene={handleSaveScene}
              onRegenerateScene={handleRegenerateScene}
              sceneCandidates={sceneCandidates}
              candQuery={candQuery}
              onCandQueryChange={setCandQuery}
              searchingCands={searchingCands}
              onSearchCandidates={handleSearchCandidates}
              onSelectCandidate={handleSelectCandidate}
              uploadingCustom={uploadingCustom}
              onUploadCustom={handleUploadCustom}
              captions={captions}
              onCaptionsChange={(next) => {
                pushUndo();
                setCaptions(next);
              }}
              onSaveCaptions={handleSaveCaptions}
              musicLibrary={musicLibrary}
              onSelectMusic={handleSelectMusic}
              onRetryStep={() =>
                runAction(() => apiRequest(`/api/v1/productions/${params.id}/retry`, { method: "POST" }), "Retry queued.")
              }
              onArchive={() =>
                runAction(
                  () =>
                    apiRequest(`/api/v1/productions/${params.id}/cancel`, {
                      method: "POST",
                      body: JSON.stringify({ reason: "Archived from Studio" }),
                    }),
                  "Short archived."
                )
              }
              busy={busy}
            />
          </div>
        </div>

        <MultiTrackTimeline
          production={prod}
          scenes={scenes}
          sceneOffsets={sceneOffsets}
          plannedTotalSec={plannedTotalSec}
          effectiveDurationSec={effectiveDurationSec}
          playheadSec={playheadSec}
          selectedSceneId={selectedScene?.id || null}
          mediaSummary={mediaSummary}
          onSelectScene={(id, switchMon) => selectSceneSynced(id, switchMon)}
          onSelectContext={(ctx) => {
            setRightContext(ctx);
            if (ctx === "captions") setLeftTab("script");
            if (ctx === "audio") setLeftTab("audio");
          }}
          onSeek={seekTimeline}
        />
      </div>

      {/* DEDICATED MOBILE EDITING ARRANGEMENT (< lg) */}
      <div className="lg:hidden space-y-4">
        <PreviewMonitor
          compact
          production={prod}
          selectedScene={selectedScene}
          scenesCount={scenes.length}
          monitorMode={monitorMode}
          onMonitorModeChange={setMonitorMode}
          showSafeZone={showSafeZone}
          onToggleSafeZone={() => setShowSafeZone((v) => !v)}
          isPlaying={isPlaying}
          playheadSec={playheadSec}
          effectiveDurationSec={effectiveDurationSec}
          activeCaptionText={activeCaptionText}
          videoRef={monitorVideoRef}
          onLoadedMetadata={setMediaDurationSec}
          onTimeUpdate={(cur) => setPlayheadSec(cur)}
          onPlayStateChange={setIsPlaying}
          onTogglePlay={togglePlayPause}
          onSeek={seekTimeline}
          onStepScene={stepScene}
        />

        <div className="grid grid-cols-4 gap-1.5 rounded-[10px] border border-studio-border bg-studio-surface p-1">
          {(
            [
              { id: "scenes", label: "Scenes" },
              { id: "script", label: "Script" },
              { id: "audio", label: "Audio" },
              { id: "director", label: "Director" },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setMobileTab(t.id)}
              className={`rounded-[7px] py-2 text-[12px] font-medium transition-colors ${
                mobileTab === t.id ? "bg-studio-elevated text-studio-text" : "text-studio-muted"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {mobileTab === "scenes" ? (
          <ContextInspector
            context="scene"
            onContextChange={setRightContext}
            production={prod}
            detail={detail}
            selectedScene={selectedScene}
            selectedOffset={selectedOffset}
            sceneEdits={sceneEdits}
            onSceneEditChange={(field, val) => {
              pushUndo();
              setSceneEdits((prev) => ({ ...prev, [field]: val }));
            }}
            onSaveScene={handleSaveScene}
            onRegenerateScene={handleRegenerateScene}
            sceneCandidates={sceneCandidates}
            candQuery={candQuery}
            onCandQueryChange={setCandQuery}
            searchingCands={searchingCands}
            onSearchCandidates={handleSearchCandidates}
            onSelectCandidate={handleSelectCandidate}
            uploadingCustom={uploadingCustom}
            onUploadCustom={handleUploadCustom}
            captions={captions}
            onCaptionsChange={(next) => {
              pushUndo();
              setCaptions(next);
            }}
            onSaveCaptions={handleSaveCaptions}
            musicLibrary={musicLibrary}
            onSelectMusic={handleSelectMusic}
            onRetryStep={() =>
              runAction(() => apiRequest(`/api/v1/productions/${params.id}/retry`, { method: "POST" }), "Retry queued.")
            }
            onArchive={() =>
              runAction(
                () =>
                  apiRequest(`/api/v1/productions/${params.id}/cancel`, {
                    method: "POST",
                    body: JSON.stringify({ reason: "Archived from Studio" }),
                  }),
                "Short archived."
              )
            }
            busy={busy}
          />
        ) : (
          <StudioLeftPanel
            tab={mobileTab}
            onTabChange={(t) => {
              if (t === "script" || t === "audio" || t === "director") setMobileTab(t);
              else setMobileTab("scenes");
            }}
            production={prod}
            detail={detail}
            scenes={scenes}
            sceneOffsets={sceneOffsets}
            selectedSceneId={selectedScene?.id || null}
            musicLibrary={musicLibrary}
            captions={captions}
            onCaptionsChange={(next) => {
              pushUndo();
              setCaptions(next);
            }}
            onSaveCaptions={handleSaveCaptions}
            scriptFields={scriptFields}
            onScriptChange={(field, val) => {
              pushUndo();
              setScriptFields((prev) => ({ ...prev, [field]: val }));
            }}
            onSaveScript={handleSaveScript}
            onSelectScene={(id, switchMon) => selectSceneSynced(id, switchMon)}
            onSelectMusic={handleSelectMusic}
            onAiOptimize={handleAiOptimize}
            onReviseEditorial={(topic, angle, rerun) =>
              runAction(
                () =>
                  apiRequest(`/api/v1/productions/${params.id}/revise-editorial`, {
                    method: "POST",
                    body: JSON.stringify({
                      working_topic: topic,
                      editorial_angle: angle || undefined,
                      rerun_research: rerun,
                    }),
                  }),
                "Editorial angle updated."
              )
            }
            onOverrideEditorial={() =>
              runAction(
                () =>
                  apiRequest(`/api/v1/productions/${params.id}/override-editorial`, {
                    method: "POST",
                    body: JSON.stringify({ notes: "" }),
                  }),
                "Continuing to script development."
              )
            }
            isEditorialHold={isEditorialHold}
            busy={busy}
          />
        )}
      </div>
      <InlineReviewDrawer
        open={reviewOpen}
        onClose={() => setReviewOpen(false)}
        production={prod}
        detail={detail}
        onUpdated={load}
      />
    </div>
  );
}
