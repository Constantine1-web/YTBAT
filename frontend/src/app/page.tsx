"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Clapperboard,
  ExternalLink,
  Film,
  Lock,
  Music2,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { TimelineWaveform } from "@/components/studio/TimelineWaveform";

interface InboxCard {
  id: string;
  title: string;
  working_topic: string;
  state: string;
  paused_reason?: string | null;
  originality_score?: number | null;
  editorial_verdict?: string | null;
  proposed_youtube_title?: string | null;
  estimated_cost_usd: number;
  actual_duration_sec?: number | null;
  final_video_asset_id?: string | null;
  thumbnail_asset_id?: string | null;
  music_asset_id?: string | null;
  has_storyboard: boolean;
  has_script: boolean;
  last_error?: string | null;
  published_url?: string | null;
  updated_at: string;
  script?: {
    id: string;
    version_number: number;
    hook: string;
    context: string;
    development: string;
    supporting_facts: string;
    conclusion: string;
    full_narration: string;
    estimated_duration_sec: number;
  } | null;
  sources: Array<{
    id: string;
    title: string;
    url: string;
    source_tier: string;
    credibility_score: number;
  }>;
}

interface AutopilotInbox {
  channel: {
    id: string;
    channel_name: string;
    niche: string;
    youtube_channel_title?: string | null;
    default_duration_target_sec: number;
  } | null;
  scripts_to_approve: InboxCard[];
  ready_for_upload: InboxCard[];
  youtube_review: InboxCard[];
  active_pipelines: InboxCard[];
  attention_needed: InboxCard[];
  suggested_ideas: Array<{
    id: string;
    title: string;
    topic: string;
    editorial_angle?: string | null;
    source_type: string;
    audience_interest_score?: number | null;
  }>;
}

const PIPELINE_STEPS = [
  { key: "RESEARCHING", label: "Research" },
  { key: "SCRIPT_DEVELOPMENT", label: "Script" },
  { key: "MEDIA_GENERATION", label: "Clips & Visuals" },
  { key: "AUDIO_PRODUCTION", label: "Voice, Music & SFX" },
  { key: "VIDEO_EDITING", label: "Auto-Edit & Captions" },
  { key: "AWAITING_PRODUCTION_APPROVAL", label: "Ready for Upload" },
];

function AutopilotStudioContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [inbox, setInbox] = useState<AutopilotInbox | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [leftTab, setLeftTab] = useState<"scripts" | "ready" | "active" | "ideas">("scripts");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Inline Script Approval editor state
  const [editTitle, setEditTitle] = useState("");
  const [editHook, setEditHook] = useState("");
  const [editContext, setEditContext] = useState("");
  const [editDevelopment, setEditDevelopment] = useState("");
  const [editFacts, setEditFacts] = useState("");
  const [editConclusion, setEditConclusion] = useState("");
  const [loadedCardId, setLoadedCardId] = useState<string | null>(null);

  const [seedTheme, setSeedTheme] = useState("");
  const [nicheDrawerOpen, setNicheDrawerOpen] = useState(false);
  const [nicheOptions, setNicheOptions] = useState<Record<string, any> | null>(null);
  const [customNicheInput, setCustomNicheInput] = useState("");
  const [scheduleCfg, setScheduleCfg] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const handleOpenNicheSwitcher = async () => {
    const next = !nicheDrawerOpen;
    setNicheDrawerOpen(next);
    if (next) {
      apiRequest<Record<string, any>>("/api/v1/channel/niche-options").then(setNicheOptions).catch(() => null);
    }
  };

  const handleSwitchNiche = async (payload: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => {
    if (!payload.niche.trim()) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      await apiRequest("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({ ...payload, archive_stale_drafts: true }),
      });
      setCustomNicheInput("");
      setNicheDrawerOpen(false);
      setMsg(`Channel niche switched to "${payload.niche}".`);
      loadInbox();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to switch niche.");
    } finally {
      setBusy(false);
    }
  };

  const loadInbox = useCallback(() => {
    apiRequest<Record<string, any>>("/api/v1/autopilot/schedule").then(setScheduleCfg).catch(() => null);
    apiRequest<AutopilotInbox>("/api/v1/autopilot/inbox")
      .then((data) => {
        setInbox(data);
        setAuthError(null);
        const allCards = [
          ...data.scripts_to_approve,
          ...data.ready_for_upload,
          ...data.youtube_review,
          ...data.active_pipelines,
          ...data.attention_needed,
        ];
        setSelectedId((prev) => {
          if (prev && allCards.some((c) => c.id === prev)) return prev;
          return (
            data.scripts_to_approve[0]?.id ||
            data.ready_for_upload[0]?.id ||
            data.active_pipelines[0]?.id ||
            data.youtube_review[0]?.id ||
            data.attention_needed[0]?.id ||
            null
          );
        });
      })
      .catch((e) => {
        setAuthError(e instanceof Error ? e.message : "Sign in required.");
      });
  }, []);

  useEffect(() => {
    loadInbox();
    const timer = setInterval(loadInbox, 5000);
    return () => clearInterval(timer);
  }, [loadInbox]);

  const handlePitchNext = useCallback(async () => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await apiRequest<{ production_id: string; title: string }>("/api/v1/autopilot/pitch", {
        method: "POST",
        body: JSON.stringify({ seed_theme: seedTheme, use_mock: false }),
      });
      setSeedTheme("");
      setMsg(`Pitched "${res.title}" — researching & drafting your script automatically...`);
      setLeftTab("active");
      setSelectedId(res.production_id);
      loadInbox();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to pitch Short.");
    } finally {
      setBusy(false);
    }
  }, [loadInbox, seedTheme]);

  // Support clicking "+ Auto-Pitch Short" from top bar
  useEffect(() => {
    if (searchParams.get("pitch") === "1" && inbox && !busy) {
      router.replace("/");
      handlePitchNext();
    }
  }, [searchParams, inbox, busy, router, handlePitchNext]);

  const allCards: InboxCard[] = inbox
    ? [
        ...inbox.scripts_to_approve,
        ...inbox.ready_for_upload,
        ...inbox.youtube_review,
        ...inbox.active_pipelines,
        ...inbox.attention_needed,
      ]
    : [];

  const selectedCard = allCards.find((c) => c.id === selectedId) || allCards[0] || null;

  useEffect(() => {
    if (!selectedCard || selectedCard.id === loadedCardId) return;
    setEditTitle(selectedCard.proposed_youtube_title || selectedCard.title || "");
    setEditHook(selectedCard.script?.hook || "");
    setEditContext(selectedCard.script?.context || "");
    setEditDevelopment(selectedCard.script?.development || "");
    setEditFacts(selectedCard.script?.supporting_facts || "");
    setEditConclusion(selectedCard.script?.conclusion || "");
    setLoadedCardId(selectedCard.id);
  }, [selectedCard?.id, loadedCardId]);

  const handleApproveScript = async () => {
    if (!selectedCard) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      await apiRequest(`/api/v1/productions/${selectedCard.id}/approve-script`, {
        method: "POST",
        body: JSON.stringify({
          title: editTitle,
          proposed_youtube_title: editTitle,
          hook: editHook,
          context: editContext,
          development: editDevelopment,
          supporting_facts: editFacts,
          conclusion: editConclusion,
          use_mock: false,
        }),
      });
      setMsg(
        `Script approved! Studio is now autonomously sourcing video clips, matching royalty-free music & SFX, editing, and running QA for "${editTitle}".`
      );
      setLeftTab("active");
      loadInbox();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not approve script.");
    } finally {
      setBusy(false);
    }
  };

  const handleQuickApproveAndUploadPrivate = async (cardId: string) => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      await apiRequest(`/api/v1/reviews/${cardId}/stage-one`, {
        method: "POST",
        body: JSON.stringify({ decision: "approved", notes: "Approved from Autopilot Command Studio" }),
      });
      await apiRequest(`/api/v1/youtube/productions/${cardId}/upload-private`, { method: "POST" });
      setMsg("Approved & uploaded privately to YouTube Studio! Open Review/Publishing for final Stage 2 Go-Live check.");
      loadInbox();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleStartIdeaAutopilot = async (ideaId: string) => {
    setBusy(true);
    setErr(null);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true&use_mock=false`,
        { method: "POST" }
      );
      setMsg("Started research & script generation — will pause automatically as soon as the script is ready for your approval.");
      setLeftTab("active");
      setSelectedId(res.production_id);
      loadInbox();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not start idea.");
    } finally {
      setBusy(false);
    }
  };

  const handleRetryOrCancel = async (cardId: string, action: "retry" | "cancel") => {
    setBusy(true);
    setErr(null);
    try {
      if (action === "retry") {
        await apiRequest(`/api/v1/productions/${cardId}/retry`, { method: "POST" });
        setMsg("Queued recovery retry.");
      } else {
        await apiRequest(`/api/v1/productions/${cardId}/cancel`, {
          method: "POST",
          body: JSON.stringify({ reason: "Dismissed from Autopilot Studio" }),
        });
        setMsg("Dismissed production.");
      }
      loadInbox();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  // Unauthenticated View — clean NovaCut dark-glass sign-in card
  if (authError && !inbox) {
    return (
      <div className="h-[calc(100vh-92px)] flex items-center justify-center">
        <div className="max-w-lg w-full rounded-2xl border border-studio-border bg-studio-surface p-7 text-center space-y-5 shadow-2xl shadow-violet-500/10">
          <div className="h-12 w-12 mx-auto rounded-xl bg-studio-accent/20 border border-studio-accent/45 flex items-center justify-center text-violet-300">
            <Lock className="h-6 w-6" />
          </div>
          <div className="space-y-1.5">
            <h1 className="text-xl font-semibold text-white">Sign in to YouTube Automation Studio</h1>
            <p className="text-xs text-slate-400">
              Single-owner creative workbench locked via Supabase Auth. Sign in once in this browser to see AI-pitched
              video titles, scripts ready for approval, and finished 9:16 Shorts.
            </p>
          </div>
          <Link
            href="/login"
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25"
          >
            Sign in to Studio
          </Link>
        </div>
      </div>
    );
  }

  const scriptsList = inbox?.scripts_to_approve || [];
  const readyList = [...(inbox?.ready_for_upload || []), ...(inbox?.youtube_review || [])];
  const activeList = [...(inbox?.active_pipelines || []), ...(inbox?.attention_needed || [])];
  const ideasList = inbox?.suggested_ideas || [];

  const filteredList = (
    leftTab === "scripts"
      ? scriptsList
      : leftTab === "ready"
        ? readyList
        : leftTab === "active"
          ? activeList
          : []
  ).filter((item) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return `${item.title} ${item.working_topic} ${item.state}`.toLowerCase().includes(q);
  });

  const isSelectedScriptReady = selectedCard?.state === "AWAITING_OWNER_ACTION" && selectedCard.has_script;
  const isSelectedFinished = selectedCard?.state === "AWAITING_PRODUCTION_APPROVAL";

  return (
    <div className="space-y-3.5 max-w-[1600px] mx-auto">
      {/* Status / Error Strip */}
      {(msg || err) && (
        <div
          className={`px-3.5 py-2 rounded-xl border text-xs flex items-center justify-between gap-2 ${
            err
              ? "border-red-500/45 bg-red-500/10 text-red-200"
              : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
          }`}
        >
          <span>{err || msg}</span>
          <button onClick={() => { setMsg(null); setErr(null); }} className="text-slate-400 hover:text-white">
            Dismiss
          </button>
        </div>
      )}

      {/* MAIN NOVACUT 2-COLUMN WORKBENCH */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* LEFT PANE: AI PITCHES, SCRIPTS & QUEUE (NovaCut Project Media Bin Pattern) */}
        <section className="xl:col-span-6 rounded-2xl border border-studio-border bg-studio-surface flex flex-col overflow-hidden min-h-[540px]">
          {/* Search + Purple CTA Bar */}
          <div className="p-4 border-b border-studio-border/80 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h1 className="text-base font-semibold text-white">AI Autopilot Studio</h1>
                <div className="flex flex-wrap items-center gap-2 mt-0.5">
                  <p className="text-[11px] text-slate-400">
                    {inbox?.channel
                      ? `${inbox.channel.channel_name} • ${inbox.channel.niche}`
                      : "Configure your niche in Onboarding to start auto-pitching"}
                  </p>
                  <button
                    type="button"
                    onClick={handleOpenNicheSwitcher}
                    className="px-2 py-0.5 rounded-md bg-studio-elevated hover:bg-studio-accent/25 border border-studio-border text-[10px] font-mono text-violet-300"
                  >
                    {nicheDrawerOpen ? "Close Niche Switcher" : "Switch Niche"}
                  </button>
                  {scheduleCfg && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          const updated = await apiRequest<Record<string, any>>("/api/v1/autopilot/schedule", {
                            method: "PUT",
                            body: JSON.stringify({
                              enabled: !scheduleCfg.enabled,
                              target_script_buffer: scheduleCfg.target_script_buffer || 2,
                            }),
                          });
                          setScheduleCfg((prev) => ({ ...(prev || {}), ...updated }));
                          setMsg(
                            updated.enabled
                              ? `Hands-Free Buffer ENABLED (maintaining ${updated.target_script_buffer} scripts ready).`
                              : "Hands-Free Buffer paused (manual pitching remains active)."
                          );
                        } catch (e) {
                          setErr(e instanceof Error ? e.message : "Failed to update Autopilot schedule.");
                        } finally {
                          setBusy(false);
                        }
                      }}
                      className={`px-2 py-0.5 rounded-md border text-[10px] font-mono ${
                        scheduleCfg.enabled
                          ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                          : "bg-studio-bg border-studio-border text-slate-400 hover:text-white"
                      }`}
                    >
                      Auto-Buffer: {scheduleCfg.enabled ? `ON (${scheduleCfg.current_script_buffer ?? 0}/${scheduleCfg.target_script_buffer})` : "OFF"}
                    </button>
                  )}
                </div>
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={handlePitchNext}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Pitch Next Title & Script
              </button>
            </div>

            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter titles or enter optional theme for next AI pitch..."
                  className="w-full rounded-lg border border-studio-border bg-studio-bg pl-8 pr-3 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-studio-accent focus:outline-none"
                />
              </div>
              <input
                value={seedTheme}
                onChange={(e) => setSeedTheme(e.target.value)}
                placeholder="Optional AI theme..."
                className="hidden sm:block w-44 rounded-lg border border-studio-border bg-studio-bg px-3 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-studio-accent focus:outline-none"
              />
            </div>

            {nicheDrawerOpen && (
              <div className="rounded-xl border border-violet-500/35 bg-studio-bg p-3 space-y-2.5 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={customNicheInput}
                    onChange={(e) => setCustomNicheInput(e.target.value)}
                    placeholder="Switch to any niche (e.g. 'Deep Sea Mysteries' or 'Space Engineering')..."
                    className="flex-1 min-w-[200px] rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                  />
                  <button
                    type="button"
                    disabled={busy || customNicheInput.trim().length < 2}
                    onClick={() => handleSwitchNiche({ niche: customNicheInput })}
                    className="px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white disabled:opacity-50"
                  >
                    Apply Niche
                  </button>
                </div>
                {nicheOptions?.youtube_analysis?.detected_niche && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleSwitchNiche(nicheOptions.youtube_analysis)}
                    className="w-full text-left px-2.5 py-1.5 rounded-lg border border-emerald-500/35 bg-emerald-500/10 text-[11px] text-emerald-200 hover:bg-emerald-500/20"
                  >
                    YouTube Channel Match: <strong>{nicheOptions.youtube_analysis.detected_niche}</strong>
                  </button>
                )}
                {Array.isArray(nicheOptions?.presets) && (
                  <div className="flex flex-wrap gap-1.5">
                    {nicheOptions.presets.map((p: any) => (
                      <button
                        key={p.label}
                        type="button"
                        disabled={busy}
                        onClick={() => handleSwitchNiche(p)}
                        className="px-2 py-1 rounded bg-studio-surface border border-studio-border hover:border-violet-400 text-[11px] text-slate-200"
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* NovaCut Underline Tabs */}
            <div className="flex flex-wrap items-center gap-4 text-xs border-b border-studio-border/50 pb-1.5">
              {(
                [
                  { id: "scripts", label: `Scripts Ready (${scriptsList.length})` },
                  { id: "ready", label: `Finished Shorts (${readyList.length})` },
                  { id: "active", label: `Running / Issues (${activeList.length})` },
                  { id: "ideas", label: `Topic Pitches (${ideasList.length})` },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setLeftTab(tab.id)}
                  className={`pb-2 -mb-[7px] border-b-2 transition-colors ${
                    leftTab === tab.id
                      ? "border-studio-accent text-violet-300 font-semibold"
                      : "border-transparent text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {/* Left Pane Body */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3 max-h-[560px]">
            {leftTab === "ideas" ? (
              ideasList.length === 0 ? (
                <div className="py-12 text-center text-xs text-slate-400 space-y-2">
                  <p>No unused topic pitches left — click &ldquo;Pitch Next Title &amp; Script&rdquo; above.</p>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {ideasList.map((idea) => (
                    <div
                      key={idea.id}
                      className="rounded-xl border border-studio-border bg-studio-bg p-3.5 flex flex-col justify-between gap-3 hover:border-violet-400/50 transition-colors"
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="px-2 py-0.5 rounded bg-violet-500/20 border border-violet-400/35 text-[10px] font-mono text-violet-200">
                            AI PITCH
                          </span>
                          {idea.audience_interest_score && (
                            <span className="text-[10px] font-mono text-emerald-300">
                              Interest {Math.round(idea.audience_interest_score)}/100
                            </span>
                          )}
                        </div>
                        <div className="text-sm font-medium text-white leading-snug">{idea.title}</div>
                        <p className="text-[11px] text-slate-400 line-clamp-2">{idea.topic}</p>
                      </div>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleStartIdeaAutopilot(idea.id)}
                        className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-medium text-white"
                      >
                        <Play className="h-3.5 w-3.5" />
                        Draft Research &amp; Script
                      </button>
                    </div>
                  ))}
                </div>
              )
            ) : (
              <>
                {/* Card Selector Grid */}
                {filteredList.length === 0 ? (
                  <div className="py-10 text-center space-y-3 text-xs text-slate-400">
                    <p>
                      {leftTab === "scripts"
                        ? "No scripts currently waiting for approval. Click \"Pitch Next Title & Script\" or check Finished Shorts."
                        : leftTab === "ready"
                          ? "No finished Shorts awaiting upload right now."
                          : "No active pipelines right now."}
                    </p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {filteredList.map((card) => {
                      const isSel = selectedCard?.id === card.id;
                      return (
                        <button
                          key={card.id}
                          type="button"
                          onClick={() => {
                            setSelectedId(card.id);
                            setLoadedCardId(null);
                          }}
                          className={`text-left rounded-xl border p-3 transition-all flex gap-3 ${
                            isSel
                              ? "border-studio-accent ring-2 ring-studio-accent/35 bg-studio-elevated"
                              : "border-studio-border bg-studio-bg hover:border-violet-400/50"
                          }`}
                        >
                          <div className="w-14 h-20 rounded-lg overflow-hidden bg-black border border-studio-border shrink-0">
                            {card.thumbnail_asset_id ? (
                              <AuthorizedImage
                                assetId={card.thumbnail_asset_id}
                                alt={card.title}
                                className="w-full h-full object-cover"
                              />
                            ) : (
                              <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-violet-900/50 to-indigo-950">
                                <Film className="h-5 w-5 text-violet-300" />
                              </div>
                            )}
                          </div>
                          <div className="min-w-0 flex-1 flex flex-col justify-between">
                            <div>
                              <div className="text-xs font-semibold text-white line-clamp-2">{card.title}</div>
                              <div className="text-[10px] font-mono text-violet-300 mt-1">{card.state}</div>
                            </div>
                            <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
                              <span>{card.originality_score ? `${card.originality_score}/100` : "—"}</span>
                              <span>{card.actual_duration_sec ? `${card.actual_duration_sec.toFixed(0)}s` : `$${card.estimated_cost_usd.toFixed(2)}`}</span>
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Inline Script Review & One-Click Auto-Produce Desk */}
                {selectedCard && selectedCard.script && (
                  <div className="rounded-xl border border-studio-border bg-studio-bg p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white uppercase tracking-wider flex items-center gap-1.5">
                        <Sparkles className="h-3.5 w-3.5 text-violet-400" />
                        Video Title &amp; Script {isSelectedScriptReady ? "(Awaiting Your Approval)" : ""}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">
                        v{selectedCard.script.version_number} • ~{selectedCard.script.estimated_duration_sec}s
                      </span>
                    </div>

                    <div>
                      <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Video Title</label>
                      <input
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        className="w-full rounded-lg border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white focus:border-studio-accent focus:outline-none"
                      />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                      <div>
                        <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Hook (0–3s)</label>
                        <textarea
                          rows={2}
                          value={editHook}
                          onChange={(e) => setEditHook(e.target.value)}
                          className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Context</label>
                        <textarea
                          rows={2}
                          value={editContext}
                          onChange={(e) => setEditContext(e.target.value)}
                          className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Development</label>
                        <textarea
                          rows={3}
                          value={editDevelopment}
                          onChange={(e) => setEditDevelopment(e.target.value)}
                          className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <div>
                        <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Facts &amp; Payoff</label>
                        <textarea
                          rows={3}
                          value={editFacts}
                          onChange={(e) => setEditFacts(e.target.value)}
                          className="w-full rounded-lg border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                    </div>

                    <div>
                      <label className="text-[10px] font-mono uppercase text-slate-400 block mb-1">Loop Conclusion</label>
                      <input
                        value={editConclusion}
                        onChange={(e) => setEditConclusion(e.target.value)}
                        className="w-full rounded-lg border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
                      />
                    </div>

                    {isSelectedScriptReady && (
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={handleApproveScript}
                          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25 disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-4 w-4" />
                          Approve Script &amp; Auto-Produce Full Video
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRetryOrCancel(selectedCard.id, "cancel")}
                          className="px-3 py-2 rounded-lg border border-red-500/35 bg-red-500/10 text-xs text-red-300"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {/* Attention / Failed Recovery Helper */}
                {selectedCard && (selectedCard.state === "FAILED" || selectedCard.state === "AWAITING_OWNER_ACTION") && !selectedCard.has_script && (
                  <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs space-y-2">
                    <div className="font-semibold text-amber-200 flex items-center gap-1.5">
                      <AlertTriangle className="h-4 w-4" />
                      {selectedCard.paused_reason || selectedCard.last_error || "Production requires action"}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={() => handleRetryOrCancel(selectedCard.id, "retry")}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-600 text-white font-medium"
                      >
                        <RotateCcw className="h-3.5 w-3.5" /> Retry
                      </button>
                      <Link
                        href={`/studio/${selectedCard.id}`}
                        className="px-3 py-1.5 rounded-lg border border-studio-border bg-studio-surface text-white"
                      >
                        Open NLE Studio
                      </Link>
                      <button
                        onClick={() => handleRetryOrCancel(selectedCard.id, "cancel")}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-red-500/35 text-red-300"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Dismiss
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </section>

        {/* RIGHT PANE: EXPANSIVE 9:16 MONITOR & FINAL APPROVAL GATE (NovaCut Stage Pattern) */}
        <section className="xl:col-span-6 rounded-2xl border border-studio-border bg-[#08070E] flex flex-col overflow-hidden min-h-[540px]">
          <div className="h-11 px-4 border-b border-studio-border/80 bg-studio-surface/70 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-xs font-semibold text-white truncate">
                {selectedCard ? selectedCard.title : "Studio Monitor"}
              </span>
              {selectedCard && (
                <span className="px-2 py-0.5 rounded bg-studio-elevated border border-studio-border text-[10px] font-mono text-violet-300 shrink-0">
                  9:16 • 1080p
                </span>
              )}
            </div>
            {selectedCard && (
              <div className="flex items-center gap-2 shrink-0">
                <Link
                  href={`/studio/${selectedCard.id}`}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-studio-border bg-studio-elevated hover:border-violet-400/50 text-[11px] text-slate-200"
                >
                  <Clapperboard className="h-3 w-3" /> Open Timeline Editor
                </Link>
              </div>
            )}
          </div>

          <div className="flex-1 p-4 flex flex-col items-center justify-center gap-4">
            {selectedCard?.final_video_asset_id ? (
              <>
                <div className="relative w-56 sm:w-64 aspect-[9/16] rounded-2xl overflow-hidden border border-studio-border bg-black shadow-[0_20px_60px_-15px_rgba(124,92,255,0.28)]">
                  <AuthorizedVideo
                    assetId={selectedCard.final_video_asset_id}
                    className="w-full h-full object-contain bg-black"
                  />
                </div>

                {/* Compliance + Final Pre-Upload Action Bar */}
                <div className="w-full rounded-xl border border-studio-border bg-studio-surface p-3.5 flex flex-wrap items-center justify-between gap-3">
                  <div className="space-y-1 text-xs">
                    <div className="flex items-center gap-2 text-emerald-300 font-medium">
                      <ShieldCheck className="h-4 w-4" />
                      {selectedCard.music_asset_id
                        ? "Cleared Royalty-Free Music + Policy Check Complete"
                        : "Ready for Review (Check Music Track in Studio)"}
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Originality: {selectedCard.originality_score ?? "—"}/100 • Sources:{" "}
                      {selectedCard.sources.length}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href="/review"
                      className="px-3 py-2 rounded-lg border border-studio-border bg-studio-bg text-xs text-slate-200 hover:border-violet-400/50"
                    >
                      Inspect Full QA
                    </Link>
                    {isSelectedFinished && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleQuickApproveAndUploadPrivate(selectedCard.id)}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25"
                      >
                        <UploadCloud className="h-4 w-4" />
                        Approve &amp; Upload to YouTube
                      </button>
                    )}
                    {selectedCard.published_url && (
                      <a
                        href={selectedCard.published_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                      >
                        Watch on YouTube <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </div>
              </>
            ) : selectedCard ? (
              <div className="w-full max-w-md space-y-4">
                <div className="w-56 mx-auto aspect-[9/16] rounded-2xl border border-studio-border bg-gradient-to-b from-[#171429] via-[#110F1D] to-[#08070E] p-5 flex flex-col justify-between shadow-2xl">
                  <div className="space-y-1">
                    <span className="inline-block px-2 py-0.5 rounded bg-studio-accent/25 border border-studio-accent/45 text-[9px] font-mono text-violet-200">
                      {selectedCard.state}
                    </span>
                    <div className="text-[11px] font-mono text-slate-400 pt-1">
                      {selectedCard.sources.length} Verified Sources
                    </div>
                  </div>
                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-violet-300 uppercase">Opening Hook</div>
                    <p className="text-sm font-medium text-white leading-relaxed">
                      {selectedCard.script?.hook || selectedCard.working_topic}
                    </p>
                  </div>
                  <div className="text-[10px] font-mono text-slate-400 flex items-center justify-between border-t border-studio-border pt-2">
                    <span>Music: mood-matched</span>
                    <span>9:16 30fps</span>
                  </div>
                </div>

                {/* Live Stage Steps */}
                <div className="grid grid-cols-3 gap-1.5">
                  {PIPELINE_STEPS.map((step) => (
                    <div
                      key={step.key}
                      className={`px-2 py-1.5 rounded-lg border text-[10px] font-mono text-center ${
                        selectedCard.state === step.key
                          ? "border-studio-accent bg-studio-accent/20 text-violet-200 font-semibold"
                          : "border-studio-border bg-studio-surface/60 text-slate-400"
                      }`}
                    >
                      {step.label}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="text-center space-y-3 max-w-sm">
                <Clapperboard className="h-10 w-10 text-violet-400/70 mx-auto" />
                <div className="text-sm font-medium text-white">Your Autonomous Shorts Studio is Ready</div>
                <p className="text-xs text-slate-400">
                  Click &ldquo;Pitch Next Title &amp; Script&rdquo; and the AI will suggest a niche topic, verify facts,
                  draft the script, and bring it here for your 1-click approval.
                </p>
              </div>
            )}
          </div>
        </section>
      </div>

      {/* BOTTOM AUTOPILOT TIMELINE SUMMARY STRIP (NovaCut Track Aesthetics) */}
      {selectedCard && (
        <div className="rounded-2xl border border-studio-border bg-studio-surface p-3.5 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-white uppercase tracking-wider text-[11px]">
              Production Audio &amp; Source Pipeline
            </span>
            <div className="flex items-center gap-2 text-[11px] font-mono text-slate-400">
              <span>{selectedCard.sources.length} Sources Checked</span>
              <span>•</span>
              <Link href={`/studio/${selectedCard.id}`} className="text-violet-300 hover:text-white underline">
                Open Full Multi-Track NLE
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            <TimelineWaveform
              seed={selectedCard.id}
              active={Boolean(selectedCard.final_video_asset_id || selectedCard.script)}
              tone="emerald"
              label={
                selectedCard.final_video_asset_id
                  ? "Voice Narration + Transition SFX Mixed"
                  : selectedCard.script
                    ? `Spoken Script Ready (~${selectedCard.script.estimated_duration_sec}s)`
                    : "Awaiting Script"
              }
              actionLabel="Edit Script"
              onAction={() => router.push(`/studio/${selectedCard.id}`)}
            />
            <TimelineWaveform
              seed={selectedCard.music_asset_id || "music-autopilot"}
              active={Boolean(selectedCard.music_asset_id)}
              tone="sky"
              label={
                selectedCard.music_asset_id
                  ? "Mood-Matched Royalty-Free Music Linked"
                  : "Auto-selects cleared CC0/CC-BY soundtrack during production"
              }
              actionLabel="Music Vault"
              onAction={() => router.push("/settings")}
            />
          </div>
        </div>
      )}
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense fallback={<div className="text-sm text-slate-400">Loading Autopilot Studio...</div>}>
      <AutopilotStudioContent />
    </Suspense>
  );
}
