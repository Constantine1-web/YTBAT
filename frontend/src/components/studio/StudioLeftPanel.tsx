"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Film,
  Mic,
  Music2,
  Save,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { SearchInput } from "@/components/ui/SearchInput";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Button } from "@/components/ui/Button";
import { ConsistencyPanel } from "@/components/studio/ConsistencyPanel";
import { formatShortTime, getMediaOriginPlain, getMusicLicenseInfo } from "@/lib/status";
import type { ProductionConsistencyReport } from "@/lib/consistency";
import type { MusicTrackItem } from "@/lib/types";

export type StudioLeftTab = "media" | "scenes" | "script" | "audio" | "director";

const SCORECARD_LABELS: Array<{ key: string; label: string; max: number }> = [
  { key: "original_editorial_angle", label: "Original editorial angle", max: 20 },
  { key: "research_quality", label: "Research quality", max: 25 },
  { key: "original_narration_commentary", label: "Original narration", max: 20 },
  { key: "storytelling", label: "Storytelling", max: 15 },
  { key: "visual_audio_treatment", label: "Visual & audio fit", max: 10 },
  { key: "distinction_from_previous", label: "Distinct from past Shorts", max: 10 },
];

interface StudioLeftPanelProps {
  tab: StudioLeftTab;
  onTabChange: (t: StudioLeftTab) => void;
  production: Record<string, any>;
  detail: Record<string, any>;
  scenes: Array<Record<string, any>>;
  sceneOffsets: Array<{ id: string; start: number; end: number; duration: number }>;
  selectedSceneId: string | null;
  musicLibrary: MusicTrackItem[];
  captions: Array<{ start: number; end: number; text: string }>;
  onCaptionsChange: (next: Array<{ start: number; end: number; text: string }>) => void;
  onSaveCaptions: () => void;
  scriptFields: {
    hook: string;
    context: string;
    development: string;
    facts: string;
    conclusion: string;
  };
  onScriptChange: (field: keyof StudioLeftPanelProps["scriptFields"], val: string) => void;
  onSaveScript: () => void;
  onSelectScene: (id: string, switchMonitor?: boolean) => void;
  onSelectMusic: (musicAssetId: string | null) => void;
  onAiOptimize: () => void;
  onReviseEditorial: (topic: string, angle: string, rerunResearch: boolean) => void;
  onOverrideEditorial: () => void;
  onRegenerateSceneById?: (sceneId: string) => void;
  consistencyReport?: ProductionConsistencyReport | null;
  isEditorialHold: boolean;
  busy: boolean;
}

export function StudioLeftPanel({
  tab,
  onTabChange,
  production,
  detail,
  scenes,
  sceneOffsets,
  selectedSceneId,
  musicLibrary,
  captions,
  onCaptionsChange,
  onSaveCaptions,
  scriptFields,
  onScriptChange,
  onSaveScript,
  onSelectScene,
  onSelectMusic,
  onAiOptimize,
  onReviseEditorial,
  onOverrideEditorial,
  onRegenerateSceneById,
  consistencyReport,
  isEditorialHold,
  busy,
}: StudioLeftPanelProps) {
  const [mediaSearch, setMediaSearch] = useState("");
  const [mediaFilter, setMediaFilter] = useState<"all" | "video" | "images" | "fallback">("all");
  const [reviseTopic, setReviseTopic] = useState(production.working_topic || "");
  const [reviseAngle, setReviseAngle] = useState("");
  const [rerunResearch, setRerunResearch] = useState(false);

  const mediaSummary = detail.media_summary || {};
  const fallbackCount = Number(mediaSummary.counts?.degraded_fallback_card || 0);
  const activeScript = detail.scripts?.[0];
  const breakdown: Record<string, number> = production.originality_breakdown || {};
  const selectedMusicObj = musicLibrary.find((m) => m.id === production.music_asset_id) || null;
  const selectedMusicLicense = selectedMusicObj
    ? getMusicLicenseInfo(selectedMusicObj)
    : mediaSummary.music_track
      ? getMusicLicenseInfo(mediaSummary.music_track)
      : null;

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

  const tabs: Array<{ id: StudioLeftTab; label: string }> = [
    { id: "media", label: "Media Library" },
    { id: "scenes", label: "Scene List" },
    { id: "script", label: "Script & Captions" },
    { id: "audio", label: "Audio & Music" },
    { id: "director", label: "AI Director" },
  ];

  const estWords = Object.values(scriptFields).join(" ").split(/\s+/).filter(Boolean).length;

  return (
    <section className="flex flex-col overflow-hidden h-full min-h-0 bg-studio-sidebar">
      {/* Tool Tabs */}
      <div className="p-2 border-b border-studio-border flex flex-wrap gap-1 bg-studio-panel2/40 shrink-0" role="tablist">
        {tabs.map((t) => {
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onTabChange(t.id)}
              className={`rounded-[6px] px-2.5 py-1.5 text-[11px] font-medium transition-colors ${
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

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
        {tab === "media" && (
          <>
            <SearchInput
              value={mediaSearch}
              onChange={setMediaSearch}
              placeholder="Search scenes or narration..."
              ariaLabel="Filter media library"
              compact
            />

            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  { id: "all", label: `All (${scenes.length})` },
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
                      ? "bg-[#F5F5F7]/12 border-[#F5F5F7]/40 text-[#F5F5F7]"
                      : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-studio-text"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            {filteredScenes.length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-8 text-center">No scenes match this filter.</p>
            ) : (
              <div className="grid grid-cols-2 gap-2.5">
                {filteredScenes.map((sc) => {
                  const active = selectedSceneId === sc.id;
                  const origin = getMediaOriginPlain(sc.visual_source_tier);
                  const isVid = sc.asset_type === "scene_video" || sc.asset_type === "stock_video";
                  const scCons = consistencyReport?.scenes.find((c) => c.sceneId === sc.id);
                  const score = scCons?.compositeScore ?? sc.visual_alignment?.match_score;
                  const verdict = scCons?.verdict;
                  const scoreIsWarn = verdict === "review" || (typeof score === "number" && score < 70);
                  const scoreIsBad = verdict === "mismatch" || sc.visual_alignment?.aligned === false;
                  return (
                    <button
                      key={sc.id}
                      type="button"
                      onClick={() => onSelectScene(sc.id, true)}
                      title={scCons?.reasons?.[0]}
                      className={`text-left studio-subcard p-2 space-y-1.5 transition-colors ${
                        active ? "border-[#7C6AE6] ring-1 ring-[#7C6AE6]/50 bg-studio-elevated" : "hover:border-studio-borderStrong"
                      }`}
                    >
                      <div className="relative h-20 rounded-[6px] overflow-hidden bg-studio-bg border border-studio-border">
                        {sc.selected_asset_id && !isVid ? (
                          <AuthorizedImage
                            assetId={sc.selected_asset_id}
                            alt={`Scene ${sc.scene_number}`}
                            className="w-full h-full object-cover"
                          />
                        ) : sc.selected_asset_id && isVid ? (
                          <div className="relative w-full h-full">
                            <AuthorizedVideo
                              assetId={sc.selected_asset_id}
                              controls={false}
                              muted
                              playsInline
                              preload="metadata"
                              onLoadedMetadata={(e) => {
                                if (e.currentTarget.duration > 1.0) {
                                  e.currentTarget.currentTime = Math.min(0.8, e.currentTarget.duration * 0.45);
                                }
                              }}
                              className="w-full h-full object-cover pointer-events-none"
                            />
                            <span className="absolute bottom-1 right-1 inline-flex items-center gap-0.5 rounded bg-black/80 px-1 py-0.5 text-[9px] font-medium text-[#2CE5A0]">
                              <Film className="h-2.5 w-2.5" /> MP4
                            </span>
                          </div>
                        ) : (
                          <div className="w-full h-full flex items-center justify-center text-[10px] text-studio-subtle">
                            Pending
                          </div>
                        )}
                        <span className="absolute top-1 left-1 rounded bg-black/80 px-1.5 py-0.5 text-[9px] font-semibold text-white">
                          Scene {String(sc.scene_number).padStart(2, "0")}
                        </span>
                      </div>

                      <div className="flex items-center justify-between gap-1">
                        <StatusBadge tone={origin.tone}>{origin.label}</StatusBadge>
                        <span className="text-[10px] font-mono text-studio-subtle">
                          {Number(sc.duration_sec).toFixed(0)}s
                        </span>
                      </div>

                      {typeof score === "number" && (
                        <div className="space-y-0.5">
                          <div
                            className={`text-[10px] font-medium ${
                              scoreIsBad
                                ? "text-studio-danger"
                                : scoreIsWarn
                                  ? "text-studio-amber"
                                  : "text-studio-emerald"
                            }`}
                          >
                            {score}% Match{scoreIsBad ? " · Fix" : scoreIsWarn ? " · Check" : ""}
                          </div>
                          <div className="h-1 w-full rounded-full bg-studio-bg overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                scoreIsBad
                                  ? "bg-studio-danger"
                                  : scoreIsWarn
                                    ? "bg-studio-amber"
                                    : "bg-studio-emerald"
                              }`}
                              style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
                            />
                          </div>
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            )}

            {/* Separate Narration & Background Music Cards */}
            <div className="pt-2 border-t border-studio-border space-y-2">
              <button
                type="button"
                onClick={() => onTabChange("audio")}
                className="w-full text-left studio-subcard p-3 flex items-center justify-between gap-2 hover:border-studio-borderStrong"
              >
                <div className="min-w-0">
                  <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                    <Mic className="h-3.5 w-3.5 text-studio-emerald shrink-0" />
                    <span>Narration Track</span>
                  </div>
                  <div className="text-[11px] text-studio-muted truncate">
                    {mediaSummary.narration_asset_id ? "Voiceover ready · Pauses preserved" : "Pending synthesis"}
                  </div>
                </div>
                <StatusBadge tone={mediaSummary.narration_asset_id ? "green" : "neutral"}>
                  {mediaSummary.narration_asset_id ? "Ready" : "Queued"}
                </StatusBadge>
              </button>

              <button
                type="button"
                onClick={() => onTabChange("audio")}
                className="w-full text-left studio-subcard p-3 flex items-center justify-between gap-2 hover:border-studio-borderStrong"
              >
                <div className="min-w-0">
                  <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                    <Music2 className="h-3.5 w-3.5 text-studio-sky shrink-0" />
                    <span>Background Music</span>
                  </div>
                  <div className="text-[11px] text-studio-muted truncate">
                    {selectedMusicLicense
                      ? `${selectedMusicLicense.licenseName} · Auto-ducked`
                      : "Pick a licensed track"}
                  </div>
                </div>
                <StatusBadge tone={selectedMusicLicense?.requiresAttribution ? "yellow" : mediaSummary.music_asset_id ? "blue" : "neutral"}>
                  {selectedMusicLicense?.requiresAttribution ? "CC-BY" : mediaSummary.music_asset_id ? "Cleared" : "Select"}
                </StatusBadge>
              </button>
            </div>
          </>
        )}

        {tab === "scenes" && (
          <div className="space-y-2">
            {consistencyReport && (
              <div className="rounded-[8px] border border-studio-border bg-studio-panel2/60 px-3 py-2 flex items-center justify-between gap-2 text-[11px]">
                <span className="text-studio-muted truncate">{consistencyReport.rubric.label}</span>
                <StatusBadge
                  tone={
                    consistencyReport.overallScore === null
                      ? "neutral"
                      : consistencyReport.overallScore >= 78
                        ? "green"
                        : consistencyReport.overallScore >= 60
                          ? "yellow"
                          : "red"
                  }
                >
                  {consistencyReport.overallScore !== null ? `${consistencyReport.overallScore}%` : "Pending"}
                  {consistencyReport.flaggedScenes.length > 0 ? ` · ${consistencyReport.flaggedScenes.length} flagged` : ""}
                </StatusBadge>
              </div>
            )}
            {scenes.length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-8 text-center">No storyboard scenes yet.</p>
            ) : (
              scenes.map((sc) => {
                const active = selectedSceneId === sc.id;
                const off = sceneOffsets.find((o) => o.id === sc.id);
                const origin = getMediaOriginPlain(sc.visual_source_tier);
                const scCons = consistencyReport?.scenes.find((c) => c.sceneId === sc.id);
                const score = scCons?.compositeScore ?? sc.visual_alignment?.match_score;
                return (
                  <button
                    key={sc.id}
                    type="button"
                    onClick={() => onSelectScene(sc.id, true)}
                    className={`w-full text-left studio-subcard p-3 space-y-1.5 transition-colors ${
                      active ? "border-[#7C6AE6] bg-studio-elevated" : "hover:border-studio-borderStrong"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[12px] font-semibold text-studio-text">
                        Scene {String(sc.scene_number).padStart(2, "0")}
                      </span>
                      <span className="text-[10px] font-mono text-studio-subtle">
                        {off ? `${formatShortTime(off.start)}–${formatShortTime(off.end)}` : `${sc.duration_sec}s`}
                      </span>
                    </div>
                    <p className="text-[11px] text-studio-muted line-clamp-2">
                      {sc.narration_segment || sc.narrative_purpose || "Visual beat"}
                    </p>
                    <div className="flex items-center justify-between gap-2 pt-0.5">
                      <StatusBadge tone={origin.tone}>{origin.label}</StatusBadge>
                      {typeof score === "number" && (
                        <span
                          className={`text-[10px] font-medium ${
                            scCons?.verdict === "mismatch"
                              ? "text-studio-danger"
                              : scCons?.verdict === "review" || score < 70
                                ? "text-studio-amber"
                                : "text-studio-emerald"
                          }`}
                        >
                          {score}% match
                        </span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        )}

        {tab === "script" && (
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[13px] font-semibold text-studio-text">
                Spoken Script {activeScript ? `· v${activeScript.version_number}` : ""}
              </h2>
              <span className="text-[11px] text-studio-muted">
                ~{Math.round(Math.max(10, estWords / 2.4))}s
              </span>
            </div>

            {isEditorialHold && (
              <div className="rounded-[6px] border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-3.5 space-y-2.5">
                <div className="flex items-center gap-2 text-[12px] font-semibold text-studio-amber">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  <span>Editorial hold — adjust angle to continue</span>
                </div>
                <input
                  value={reviseTopic}
                  onChange={(e) => setReviseTopic(e.target.value)}
                  placeholder="Refine topic..."
                  className="studio-input text-[12px]"
                />
                <textarea
                  rows={2}
                  value={reviseAngle}
                  onChange={(e) => setReviseAngle(e.target.value)}
                  placeholder="Sharper editorial angle..."
                  className="studio-input text-[12px]"
                />
                <label className="flex items-center gap-2 text-[11px] text-studio-muted">
                  <input
                    type="checkbox"
                    checked={rerunResearch}
                    onChange={(e) => setRerunResearch(e.target.checked)}
                    className="accent-[#F5F5F7]"
                  />
                  <span>Gather fresh research sources</span>
                </label>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    loading={busy}
                    onClick={() => onReviseEditorial(reviseTopic, reviseAngle, rerunResearch)}
                  >
                    Revise &amp; Re-check
                  </Button>
                  <Button size="sm" disabled={busy} onClick={onOverrideEditorial}>
                    Continue to script
                  </Button>
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {(
                [
                  { key: "hook", label: "Hook (first 3 seconds)", rows: 2 },
                  { key: "context", label: "Context", rows: 2 },
                  { key: "development", label: "Main story", rows: 3 },
                  { key: "facts", label: "Supporting facts", rows: 2 },
                  { key: "conclusion", label: "Conclusion", rows: 2 },
                ] as const
              ).map((f) => (
                <div key={f.key}>
                  <label className="block text-[11px] font-medium text-studio-subtle mb-1">{f.label}</label>
                  <textarea
                    rows={f.rows}
                    value={scriptFields[f.key]}
                    onChange={(e) => onScriptChange(f.key, e.target.value)}
                    className="studio-input !text-[12px]"
                  />
                </div>
              ))}
              <Button
                variant="primary"
                size="sm"
                loading={busy}
                disabled={!scriptFields.hook.trim()}
                onClick={onSaveScript}
                icon={<Save className="h-3.5 w-3.5" />}
                className="w-full"
              >
                Save Script Version
              </Button>
            </div>

            {/* Synchronized Caption Segments */}
            <div className="pt-3 border-t border-studio-border space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-[13px] font-semibold text-studio-text">Timed Captions ({captions.length})</h3>
                <StatusBadge tone="green">Safe-zone fitted</StatusBadge>
              </div>
              <p className="text-[11px] text-studio-subtle">
                Typography, contrast outline, and bottom Shorts safe-zone placement are applied automatically during FFmpeg render.
              </p>

              {captions.length === 0 ? (
                <p className="text-[12px] text-studio-subtle py-2">Captions appear after narration synthesis.</p>
              ) : (
                <div className="space-y-1.5">
                  {captions.map((seg, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <span className="text-[10px] font-mono text-studio-subtle w-10 shrink-0">
                        {seg.start.toFixed(1)}s
                      </span>
                      <input
                        value={seg.text}
                        onChange={(e) => {
                          const next = [...captions];
                          next[idx] = { ...seg, text: e.target.value };
                          onCaptionsChange(next);
                        }}
                        className="studio-input !py-1.5 !text-[12px]"
                      />
                    </div>
                  ))}
                  <Button
                    size="sm"
                    loading={busy}
                    onClick={onSaveCaptions}
                    icon={<Save className="h-3.5 w-3.5" />}
                    className="w-full mt-1"
                  >
                    Save Caption Text
                  </Button>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "audio" && (
          <div className="space-y-3.5">
            <div className="studio-subcard p-3.5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                  <Mic className="h-3.5 w-3.5 text-studio-emerald" />
                  Narration
                </span>
                <StatusBadge tone={mediaSummary.narration_asset_id ? "green" : "neutral"}>
                  {mediaSummary.narration_asset_id ? "Pauses preserved" : "Pending"}
                </StatusBadge>
              </div>
              {mediaSummary.narration_asset_id ? (
                <AuthorizedAudio assetId={mediaSummary.narration_asset_id} />
              ) : (
                <p className="text-[11px] text-studio-subtle">Narration will be generated automatically.</p>
              )}
              <div className="text-[11px] text-studio-subtle">
                Switch narrator voice in{" "}
                <Link href="/settings" className="text-studio-accent hover:underline">
                  Studio Settings
                </Link>{" "}
                (supports expressive Andrew, Brian, Ava, Emma, and more).
              </div>
            </div>

            {mediaSummary.mixed_audio_asset_id && (
              <div className="studio-subcard p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-studio-text">Final Audio Mix</span>
                  <StatusBadge tone="purple">Sidechain ducked</StatusBadge>
                </div>
                <AuthorizedAudio assetId={mediaSummary.mixed_audio_asset_id} />
                <p className="text-[11px] text-studio-subtle">
                  Music ducks automatically beneath narration during render.
                </p>
              </div>
            )}

            <div className="studio-subcard p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                  <Music2 className="h-3.5 w-3.5 text-studio-sky" />
                  Background Music
                </span>
                {selectedMusicLicense && (
                  <StatusBadge tone={selectedMusicLicense.requiresAttribution ? "yellow" : "green"}>
                    {selectedMusicLicense.licenseName}
                  </StatusBadge>
                )}
              </div>
              {mediaSummary.music_asset_id && <AuthorizedAudio assetId={mediaSummary.music_asset_id} />}
              <select
                aria-label="Choose background music"
                value={production.music_asset_id || ""}
                onChange={(e) => onSelectMusic(e.target.value || null)}
                className="studio-input !text-[12px]"
              >
                <option value="">— No background music —</option>
                {musicLibrary.map((t) => {
                  const info = getMusicLicenseInfo(t);
                  const fname = t.storage_key.split("/").pop() || t.id;
                  return (
                    <option key={t.id} value={t.id}>
                      {fname} ({info.licenseName}{info.requiresAttribution ? " · Credit req." : ""})
                    </option>
                  );
                })}
              </select>

              {selectedMusicLicense?.requiresAttribution && (
                <div className="rounded-[6px] border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-2.5 text-[11px] text-[#F59E0B] flex items-start gap-2">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                  <span>
                    Attribution required ({selectedMusicLicense.licenseName}).
                    {selectedMusicLicense.attributionText
                      ? ` Add: ${selectedMusicLicense.attributionText}`
                      : ` Credit ${selectedMusicLicense.licensorName} in your YouTube description.`}
                  </span>
                </div>
              )}

              <Link href="/settings" className="block text-[11px] text-studio-accent hover:underline">
                Search Openverse or upload tracks in Studio Settings →
              </Link>
            </div>
          </div>
        )}

        {tab === "director" && (
          <div className="space-y-3.5">
            {consistencyReport && (
              <ConsistencyPanel
                report={consistencyReport}
                onSelectScene={(id) => onSelectScene(id, true)}
                onRegenerateScene={onRegenerateSceneById}
              />
            )}

            {detail.latest_ai_edit_report ? (
              <div className="studio-subcard p-3.5 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-semibold text-studio-text">Optimization scorecard</span>
                  <StatusBadge tone={detail.latest_ai_edit_report.youtube_policy_clear ? "green" : "yellow"}>
                    {detail.latest_ai_edit_report.youtube_policy_clear ? "Policy clear" : "Check notes"}
                  </StatusBadge>
                </div>

                {(
                  [
                    { key: "hook", label: "Hook strength" },
                    { key: "pacing", label: "Pacing" },
                    { key: "captions", label: "Caption readability" },
                    { key: "audio", label: "Audio balance" },
                    { key: "policy_safety", label: "YouTube policy safety" },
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
                        <div
                          className="h-full rounded-full bg-studio-accent"
                          style={{ width: `${Math.min(100, val)}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
                {detail.latest_ai_edit_report.director_notes && (
                  <p className="text-[11px] text-studio-muted pt-1 leading-relaxed">
                    {detail.latest_ai_edit_report.director_notes}
                  </p>
                )}
              </div>
            ) : (
              <div className="studio-subcard p-3.5 text-[12px] text-studio-muted">
                Run AI Smart Optimize below to score hook strength, pacing, captions, audio balance, and policy safety.
              </div>
            )}

            <Button
              variant="primary"
              size="sm"
              loading={busy}
              disabled={scenes.length === 0}
              onClick={onAiOptimize}
              icon={<Sparkles className="h-3.5 w-3.5" />}
              className="w-full"
            >
              AI Smart Optimize &amp; Re-Edit
            </Button>

            {Object.keys(breakdown).length > 0 && (
              <div className="studio-subcard p-3.5 space-y-2">
                <div className="flex items-center justify-between text-[12px]">
                  <span className="font-semibold text-studio-text">Originality breakdown</span>
                  <span className="text-studio-emerald font-semibold">{production.originality_score ?? "—"}/100</span>
                </div>
                <div className="space-y-1 text-[11px]">
                  {SCORECARD_LABELS.map(({ key, label, max }) => (
                    <div key={key} className="flex justify-between text-studio-muted">
                      <span>{label}</span>
                      <span className="text-studio-text font-medium">
                        {Number(breakdown[key] ?? 0)}/{max}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="studio-subcard p-3.5 space-y-2">
              <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-studio-emerald" />
                <span>Verified research ({detail.sources?.length || 0})</span>
              </div>
              {(detail.sources || []).length === 0 ? (
                <p className="text-[11px] text-studio-subtle">No research sources attached yet.</p>
              ) : (
                (detail.sources || []).map((s: any) => (
                  <div key={s.id} className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="text-studio-muted truncate">{s.title}</span>
                    {s.url && (
                      <a
                        href={s.url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-studio-accent hover:underline shrink-0"
                      >
                        Source ↗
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
  );
}
