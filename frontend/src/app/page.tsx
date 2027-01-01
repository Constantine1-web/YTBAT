"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Clapperboard,
  Film,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Youtube,
} from "lucide-react";
import { apiRequest, notifyStudioRefresh } from "@/lib/api";
import { AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { AttentionInbox, type InboxTab } from "@/components/command-center/AttentionInbox";
import { ProductionProgressBar } from "@/components/studio/ProductionProgressBar";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { useToast } from "@/components/ui/ToastProvider";
import { formatDurationShort, getPlainStatus } from "@/lib/status";
import type {
  AutopilotInbox,
  ChannelProfile,
  InboxCard,
  OverviewStats,
  PeakSlot,
  Production,
} from "@/lib/types";

type QuickStyle = "channel" | "vox" | "documentary";

export default function CommandCentrePage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [inbox, setInbox] = useState<AutopilotInbox | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [productions, setProductions] = useState<Production[]>([]);
  const [peakSlot, setPeakSlot] = useState<PeakSlot | null>(null);

  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Hero Auto-Create bar state
  const [seedTheme, setSeedTheme] = useState("");
  const [outputFormat, setOutputFormat] = useState<"shorts_9x16" | "longform_16x9">("shorts_9x16");
  const [quickStyle, setQuickStyle] = useState<QuickStyle>("channel");
  const [pauseAtScript, setPauseAtScript] = useState(false);
  const [creating, setCreating] = useState(false);

  // Attention Inbox state
  const [tab, setTab] = useState<InboxTab>("finished");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  const [selectedIdeaId, setSelectedIdeaId] = useState<string | null>(null);

  // Inline script editor for selected script card
  const [editTitle, setEditTitle] = useState("");
  const [editHook, setEditHook] = useState("");
  const [editBody, setEditBody] = useState("");
  const [busyAction, setBusyAction] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [inboxData, ovData, chData, prodData] = await Promise.all([
        apiRequest<AutopilotInbox>("/api/v1/autopilot/inbox"),
        apiRequest<OverviewStats>("/api/v1/overview"),
        apiRequest<ChannelProfile | null>("/api/v1/channel"),
        apiRequest<Production[]>("/api/v1/productions"),
      ]);
      setInbox(inboxData);
      setOverview(ovData);
      setChannel(chData);
      setProductions(prodData.filter((p) => p.state !== "CANCELLED"));
      setAuthError(null);
      setError(null);

      // Default tab to first non-empty attention queue on initial load
      setTab((prev) => {
        const finished = [...inboxData.ready_for_upload, ...inboxData.youtube_review].length;
        const scripts = inboxData.scripts_to_approve.length;
        const prog = [...inboxData.active_pipelines, ...inboxData.attention_needed].length;
        if (prev === "finished" && finished === 0) {
          if (scripts > 0) return "scripts";
          if (prog > 0) return "progress";
          if (inboxData.suggested_ideas.length > 0) return "ideas";
        }
        return prev;
      });
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not load studio.";
      if (/auth|sign in|401|token/i.test(msg)) setAuthError(msg);
      else setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
    apiRequest<PeakSlot[]>("/api/v1/analytics/peak-slots?count=1")
      .then((slots) => setPeakSlot(slots[0] ?? null))
      .catch(() => null);
  }, [loadAll]);

  const hasActiveRun = (inbox?.active_pipelines?.length ?? 0) > 0;
  useEffect(() => {
    const ms = hasActiveRun ? 6000 : 25000;
    const t = setInterval(() => {
      if (document.visibilityState === "visible") loadAll();
    }, ms);
    return () => clearInterval(t);
  }, [hasActiveRun, loadAll]);

  const finishedCards = useMemo(
    () => [...(inbox?.ready_for_upload || []), ...(inbox?.youtube_review || [])],
    [inbox]
  );
  const scriptCards = useMemo(() => inbox?.scripts_to_approve || [], [inbox]);
  const progressCards = useMemo(
    () => [...(inbox?.active_pipelines || []), ...(inbox?.attention_needed || [])],
    [inbox]
  );
  const ideas = useMemo(() => inbox?.suggested_ideas || [], [inbox]);

  const q = searchQuery.trim().toLowerCase();
  const visibleCards = useMemo(() => {
    const list =
      tab === "finished" ? finishedCards : tab === "scripts" ? scriptCards : progressCards;
    return list.filter((c) => !q || `${c.title} ${c.working_topic}`.toLowerCase().includes(q));
  }, [tab, finishedCards, scriptCards, progressCards, q]);

  const visibleIdeas = useMemo(
    () => ideas.filter((i) => !q || `${i.title} ${i.topic} ${i.editorial_angle || ""}`.toLowerCase().includes(q)),
    [ideas, q]
  );

  useEffect(() => {
    if (tab === "ideas") {
      if (!selectedIdeaId || !visibleIdeas.some((i) => i.id === selectedIdeaId)) {
        setSelectedIdeaId(visibleIdeas[0]?.id ?? null);
      }
      return;
    }
    if (!selectedCardId || !visibleCards.some((c) => c.id === selectedCardId)) {
      setSelectedCardId(visibleCards[0]?.id ?? null);
    }
  }, [tab, visibleCards, visibleIdeas, selectedCardId, selectedIdeaId]);

  const selectedCard: InboxCard | null =
    tab !== "ideas" ? visibleCards.find((c) => c.id === selectedCardId) || null : null;
  const selectedIdea =
    tab === "ideas" ? visibleIdeas.find((i) => i.id === selectedIdeaId) || null : null;

  useEffect(() => {
    if (!selectedCard?.script) {
      setEditTitle(selectedCard?.title || "");
      setEditHook("");
      setEditBody("");
      return;
    }
    setEditTitle(selectedCard.proposed_youtube_title || selectedCard.title || "");
    setEditHook(selectedCard.script.hook || "");
    setEditBody(selectedCard.script.development || "");
  }, [selectedCard?.id]);

  const activeProduction = useMemo(() => {
    const activeIds = new Set((inbox?.active_pipelines || []).map((c) => c.id));
    return (
      productions.find((p) => p.pipeline_progress?.is_active) ||
      productions.find((p) => activeIds.has(p.id)) ||
      null
    );
  }, [productions, inbox]);

  const handleAutoCreate = async () => {
    if (!channel) {
      window.dispatchEvent(new CustomEvent("ytbat:open-discovery"));
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const styleSuffix =
        quickStyle === "vox"
          ? " [Visual style: Vox investigative animation]"
          : quickStyle === "documentary"
            ? " [Visual style: Documentary]"
            : "";
      const baseTheme = seedTheme.trim();
      const combined = baseTheme ? `${baseTheme}${styleSuffix}`.slice(0, 300) : styleSuffix.trim();

      const res = await apiRequest<{ production_id: string; title: string }>("/api/v1/autopilot/pitch", {
        method: "POST",
        body: JSON.stringify({
          seed_theme: combined,
          output_format: outputFormat,
          pause_at_script: pauseAtScript,
          use_mock: false,
        }),
      });
      setSeedTheme("");
      notifyStudioRefresh();
      showToast(`Started "${res.title}" — opening in Studio.`, "success");
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not launch production.";
      setError(msg);
      showToast(msg, "error");
    } finally {
      setCreating(false);
    }
  };

  const handleApproveScript = async () => {
    if (!selectedCard?.script) return;
    setBusyAction(true);
    try {
      await apiRequest(`/api/v1/productions/${selectedCard.id}/approve-script`, {
        method: "POST",
        body: JSON.stringify({
          title: editTitle || selectedCard.title,
          proposed_youtube_title: editTitle || selectedCard.title,
          hook: editHook,
          context: selectedCard.script.context,
          development: editBody,
          supporting_facts: selectedCard.script.supporting_facts,
          conclusion: selectedCard.script.conclusion,
          use_mock: false,
        }),
      });
      showToast("Script approved! Auto-producing video.", "success");
      notifyStudioRefresh();
      loadAll();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Script approval failed.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleStartIdea = async (ideaId: string) => {
    setBusyAction(true);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true&pause_at_script=false&use_mock=false`,
        { method: "POST" }
      );
      showToast("Started producing idea — opening in Studio.", "success");
      notifyStudioRefresh();
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not start idea.", "error");
    } finally {
      setBusyAction(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-[1440px] mx-auto py-16 flex items-center justify-center gap-2 text-studio-muted text-[13px]">
        <Loader2 className="h-4 w-4 animate-spin text-[#B6AAFF]" />
        <span>Loading Command Centre...</span>
      </div>
    );
  }

  if (authError) {
    return (
      <div className="max-w-md mx-auto py-20">
        <div className="studio-card p-6 text-center space-y-3">
          <div className="mx-auto h-11 w-11 rounded-[10px] bg-studio-panel2 border border-studio-borderStrong flex items-center justify-center">
            <Clapperboard className="h-5 w-5 text-[#B6AAFF]" />
          </div>
          <h1 className="text-[17px] font-semibold text-studio-text">Sign in to YTBAT Studio</h1>
          <p className="text-[12px] text-studio-muted">{authError}</p>
          <Link href="/login" className="studio-btn-primary w-full justify-center">
            Sign in
          </Link>
        </div>
      </div>
    );
  }

  const freeMode = (overview?.monthly_budget_usd ?? 0) === 0;
  const dateLabel = new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

  return (
    <div className="max-w-[1440px] mx-auto space-y-6">
      {/* Compact Header */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium">
            <span className="uppercase tracking-[0.1em] text-[#B6AAFF]">Command Centre</span>
            <span className="text-studio-subtle">·</span>
            <span className="text-studio-subtle">{dateLabel}</span>
          </div>
          <h1 className="text-[22px] sm:text-[24px] font-semibold tracking-tight text-studio-text">
            {channel ? `Ready to produce, ${channel.channel_name}` : "Welcome to YTBAT Studio"}
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone="green" dot size="sm">
            {freeMode ? "$0.00 Free Mode" : `$${Number(overview?.monthly_expenditure_usd ?? 0).toFixed(2)} spent`}
          </StatusBadge>
          {channel ? (
            <button
              type="button"
              onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-switch-niche"))}
              className="studio-btn text-[12px]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Switch Niche</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-discovery"))}
              className="studio-btn-primary text-[12px]"
            >
              Set Up Channel
            </button>
          )}
        </div>
      </header>

      {/* Channel Identity Strip */}
      {channel && (
        <div className="studio-card px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="h-9 w-9 rounded-[9px] bg-[#7C6AE6]/18 border border-[#7C6AE6]/35 flex items-center justify-center shrink-0">
              <Youtube className={`h-4 w-4 ${channel.youtube_channel_id ? "text-studio-emerald" : "text-studio-amber"}`} />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13px] font-semibold text-studio-text truncate">
                  {channel.channel_name}
                </span>
                {channel.channel_handle && (
                  <span className="text-[12px] text-studio-subtle">{channel.channel_handle}</span>
                )}
                <StatusBadge tone={channel.youtube_channel_id ? "green" : "yellow"} dot>
                  {channel.youtube_channel_id ? "YouTube connected" : "YouTube disconnected"}
                </StatusBadge>
              </div>
              <div className="text-[12px] text-studio-muted truncate mt-0.5">{channel.niche}</div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {!channel.youtube_channel_id && (
              <Link href="/publishing" className="studio-btn text-[11px]">
                Connect YouTube
              </Link>
            )}
            <Link href="/studio" className="studio-btn-quiet text-[12px]">
              All Projects <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadAll} onDismiss={() => setError(null)} />}

      {/* HERO AUTO-CREATE BAR */}
      <section className="studio-card p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-semibold text-studio-text flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#B6AAFF]" />
              <span>Create next video</span>
            </h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Type a topic or leave blank so AI pitches from your channel niche, past winners, and research.
            </p>
          </div>
          <label className="inline-flex items-center gap-2 text-[11px] text-studio-muted cursor-pointer">
            <input
              type="checkbox"
              checked={pauseAtScript}
              onChange={(e) => setPauseAtScript(e.target.checked)}
              className="accent-[#7C6AE6]"
            />
            <span>Pause at script before rendering</span>
          </label>
        </div>

        <div className="flex flex-col lg:flex-row gap-2.5">
          <input
            value={seedTheme}
            onChange={(e) => setSeedTheme(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !creating) handleAutoCreate();
            }}
            placeholder="e.g. Why fighter jets have tilted tails — or leave blank for AI to pick"
            aria-label="Topic for next video"
            className="studio-input flex-1 !py-2.5 !text-[14px]"
          />
          <Button
            variant="primary"
            size="lg"
            loading={creating}
            onClick={handleAutoCreate}
            icon={<Sparkles className="h-4 w-4" />}
            className="shrink-0 !px-5"
          >
            Auto-Create Video
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] text-studio-subtle font-medium">Format:</span>
            {(
              [
                { id: "shorts_9x16", label: "Short 9:16" },
                { id: "longform_16x9", label: "Long 16:9" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setOutputFormat(opt.id)}
                className={`rounded-[7px] border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  outputFormat === opt.id
                    ? "border-[#7C6AE6]/55 bg-[#7C6AE6]/18 text-studio-text"
                    : "border-studio-border bg-studio-panel2 text-studio-muted hover:text-studio-text"
                }`}
              >
                {opt.label}
              </button>
            ))}

            <span className="h-3.5 w-px bg-studio-border mx-1 hidden sm:inline-block" aria-hidden="true" />

            <span className="text-[11px] text-studio-subtle font-medium">Style:</span>
            {(
              [
                { id: "channel", label: "Channel Preset" },
                { id: "vox", label: "Vox Animation" },
                { id: "documentary", label: "Documentary" },
              ] as const
            ).map((st) => (
              <button
                key={st.id}
                type="button"
                onClick={() => setQuickStyle(st.id)}
                className={`rounded-[7px] border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  quickStyle === st.id
                    ? "border-[#7C6AE6]/55 bg-[#7C6AE6]/18 text-studio-text"
                    : "border-studio-border bg-studio-panel2 text-studio-muted hover:text-studio-text"
                }`}
              >
                {st.label}
              </button>
            ))}
          </div>

          {quickStyle !== "channel" && (
            <span className="text-[11px] text-studio-subtle">
              Guides this pitch without overwriting your channel preset.
            </span>
          )}
        </div>
      </section>

      {/* MAIN 2-COLUMN WORKSPACE: Attention Inbox + Right Live Rail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left: Attention Inbox + Inline Contextual Detail */}
        <div className="lg:col-span-8 space-y-5">
          <AttentionInbox
            tab={tab}
            onTabChange={setTab}
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
            scriptsCount={scriptCards.length}
            finishedCount={finishedCards.length}
            progressCount={progressCards.length}
            ideasCount={ideas.length}
            visibleCards={visibleCards}
            visibleIdeas={visibleIdeas}
            selectedCardId={selectedCardId}
            selectedIdeaId={selectedIdeaId}
            onSelectCard={setSelectedCardId}
            onSelectIdea={setSelectedIdeaId}
            onRefresh={loadAll}
          />

          {/* Contextual Detail Panel for Selected Item */}
          {selectedCard && (
            <section className="studio-card p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge
                      tone={getPlainStatus(selectedCard.state, { pausedReason: selectedCard.paused_reason }).tone}
                      dot
                    >
                      {getPlainStatus(selectedCard.state, { pausedReason: selectedCard.paused_reason }).label}
                    </StatusBadge>
                    {selectedCard.actual_duration_sec && (
                      <span className="text-[11px] font-mono text-studio-subtle">
                        {formatDurationShort(selectedCard.actual_duration_sec)}
                      </span>
                    )}
                    {selectedCard.originality_score != null && (
                      <span className="text-[11px] text-studio-emerald">
                        {Math.round(selectedCard.originality_score)}/100 originality
                      </span>
                    )}
                  </div>
                  <h3 className="text-[16px] font-semibold text-studio-text truncate">{selectedCard.title}</h3>
                  <p className="text-[12px] text-studio-muted line-clamp-2">{selectedCard.working_topic}</p>
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <Link href={`/studio/${selectedCard.id}`} className="studio-btn text-[12px]">
                    <Clapperboard className="h-3.5 w-3.5" />
                    <span>Open in Editor</span>
                  </Link>
                  {(selectedCard.state === "AWAITING_PRODUCTION_APPROVAL" ||
                    selectedCard.state === "AWAITING_PUBLICATION_APPROVAL") && (
                    <Link href="/review" className="studio-btn-primary text-[12px]">
                      <span>Review &amp; Send to YouTube</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  )}
                </div>
              </div>

              {tab === "scripts" && selectedCard.script ? (
                <div className="space-y-3 pt-2 border-t border-studio-border">
                  <div>
                    <label className="block text-[11px] font-medium text-studio-subtle mb-1">Video title</label>
                    <input
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      className="studio-input"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-studio-subtle mb-1">Opening hook</label>
                    <textarea
                      rows={2}
                      value={editHook}
                      onChange={(e) => setEditHook(e.target.value)}
                      className="studio-input text-[13px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-studio-subtle mb-1">Script body</label>
                    <textarea
                      rows={4}
                      value={editBody}
                      onChange={(e) => setEditBody(e.target.value)}
                      className="studio-input text-[13px]"
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-[11px] text-studio-subtle">
                      {selectedCard.sources.length} verified source(s) attached
                    </span>
                    <Button
                      variant="primary"
                      loading={busyAction}
                      onClick={handleApproveScript}
                      icon={<CheckCircle2 className="h-4 w-4" />}
                    >
                      Approve Script &amp; Auto-Produce
                    </Button>
                  </div>
                </div>
              ) : selectedCard.final_video_asset_id ? (
                <div className="flex flex-col sm:flex-row gap-4 items-center sm:items-start pt-2 border-t border-studio-border">
                  <div
                    className={`rounded-[10px] overflow-hidden border border-studio-borderStrong bg-black shrink-0 ${
                      selectedCard.output_format === "longform_16x9"
                        ? "w-full sm:w-64 aspect-[16/9]"
                        : "w-[132px] aspect-[9/16]"
                    }`}
                  >
                    <AuthorizedVideo
                      assetId={selectedCard.final_video_asset_id}
                      className="w-full h-full object-contain bg-black"
                    />
                  </div>
                  <div className="flex-1 min-w-0 space-y-2.5 text-[12px]">
                    <div className="studio-subcard p-3 space-y-1.5">
                      <div className="flex justify-between gap-2">
                        <span className="text-studio-muted">Stage</span>
                        <span className="text-studio-text font-medium">
                          {getPlainStatus(selectedCard.state).label}
                        </span>
                      </div>
                      <div className="flex justify-between gap-2">
                        <span className="text-studio-muted">Verified sources</span>
                        <span className="text-studio-sky font-medium">{selectedCard.sources.length}</span>
                      </div>
                      <div className="flex justify-between gap-2">
                        <span className="text-studio-muted">Estimated cost</span>
                        <span className="text-studio-emerald font-mono">
                          ${Number(selectedCard.estimated_cost_usd || 0).toFixed(2)}
                        </span>
                      </div>
                    </div>
                    <p className="text-[11px] text-studio-subtle leading-relaxed">
                      Open in Editor to inspect per-scene Script-to-Clip Consistency scores, swap visuals, or adjust captions before uploading privately.
                    </p>
                  </div>
                </div>
              ) : selectedCard.last_error ? (
                <div className="rounded-[8px] border border-studio-danger/30 bg-studio-danger/10 p-3 text-[12px] text-studio-danger">
                  {selectedCard.last_error}
                </div>
              ) : null}
            </section>
          )}

          {selectedIdea && (
            <section className="studio-card p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="min-w-0 space-y-1 max-w-2xl">
                <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#B6AAFF]">
                  Selected Idea
                </div>
                <h3 className="text-[15px] font-semibold text-studio-text">{selectedIdea.title}</h3>
                <p className="text-[12px] text-studio-muted">{selectedIdea.editorial_angle || selectedIdea.topic}</p>
              </div>
              <Button
                variant="primary"
                loading={busyAction}
                onClick={() => handleStartIdea(selectedIdea.id)}
                icon={<Sparkles className="h-4 w-4" />}
              >
                Start Production
              </Button>
            </section>
          )}
        </div>

        {/* Right Rail: Active Render + Channel Pulse */}
        <aside className="lg:col-span-4 space-y-5">
          {/* Active Render Card */}
          <section className="studio-card p-5 space-y-3.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-studio-text flex items-center gap-2">
                <Activity className="h-4 w-4 text-[#B6AAFF]" />
                <span>Active Render</span>
              </h2>
              {activeProduction && (
                <StatusBadge tone="purple" dot pulse>
                  Running
                </StatusBadge>
              )}
            </div>

            {activeProduction ? (
              <div className="space-y-3">
                <div className="text-[13px] font-medium text-studio-text truncate">
                  {activeProduction.title}
                </div>
                {activeProduction.pipeline_progress ? (
                  <ProductionProgressBar variant="card" progress={activeProduction.pipeline_progress} />
                ) : (
                  <div className="studio-subcard p-3 text-[12px] text-studio-muted flex items-center gap-2">
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-[#B6AAFF]" />
                    <span>{getPlainStatus(activeProduction.state).label}</span>
                  </div>
                )}
                <Link href={`/studio/${activeProduction.id}`} className="studio-btn w-full justify-center">
                  Open in Studio <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ) : (
              <div className="studio-subcard p-4 text-center space-y-1.5">
                <Film className="h-5 w-5 mx-auto text-studio-subtle" />
                <div className="text-[13px] font-medium text-studio-text">Pipeline idle</div>
                <p className="text-[11px] text-studio-subtle leading-relaxed">
                  No heavy render is running right now. Launch a video above to track live stages and rolling ETA.
                </p>
              </div>
            )}
          </section>

          {/* Channel Pulse Card */}
          <section className="studio-card p-5 space-y-3.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-studio-text flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-studio-emerald" />
                <span>Channel Pulse</span>
              </h2>
              <Link href="/analytics" className="text-[11px] text-[#B6AAFF] hover:underline">
                Insights →
              </Link>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="studio-subcard p-3">
                <div className="text-[11px] text-studio-subtle">Monthly Spend</div>
                <div className="text-[18px] font-semibold font-mono text-studio-emerald tabular-nums mt-0.5">
                  ${Number(overview?.monthly_expenditure_usd ?? 0).toFixed(2)}
                </div>
                <div className="text-[10px] text-studio-subtle">
                  {freeMode ? "Zero-cost cap active" : `of $${Number(overview?.monthly_budget_usd ?? 0).toFixed(0)} cap`}
                </div>
              </div>
              <div className="studio-subcard p-3">
                <div className="text-[11px] text-studio-subtle">Published</div>
                <div className="text-[18px] font-semibold text-studio-text tabular-nums mt-0.5">
                  {overview?.published_shorts ?? 0}
                </div>
                <div className="text-[10px] text-studio-subtle">Live on YouTube</div>
              </div>
              <div className="studio-subcard p-3">
                <div className="text-[11px] text-studio-subtle">Ready to Review</div>
                <div className="text-[18px] font-semibold text-studio-amber tabular-nums mt-0.5">
                  {overview?.awaiting_approval ?? 0}
                </div>
                <div className="text-[10px] text-studio-subtle">Awaiting your gate</div>
              </div>
              <div className="studio-subcard p-3">
                <div className="text-[11px] text-studio-subtle">Active Jobs</div>
                <div className="text-[18px] font-semibold text-[#B6AAFF] tabular-nums mt-0.5">
                  {overview?.active_productions ?? 0}
                </div>
                <div className="text-[10px] text-studio-subtle">In progress</div>
              </div>
            </div>

            {peakSlot && (
              <Link
                href="/publishing"
                className="studio-subcard p-3 flex items-start gap-2.5 hover:border-[#7C6AE6]/50 transition-colors"
              >
                <CalendarClock className="h-4 w-4 text-studio-sky shrink-0 mt-0.5" />
                <div className="min-w-0">
                  <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
                    Next Peak Slot
                  </div>
                  <div className="text-[12px] font-semibold text-studio-text truncate mt-0.5">
                    {peakSlot.label}
                  </div>
                  <div className="text-[11px] text-studio-muted truncate">{peakSlot.reason}</div>
                </div>
              </Link>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
