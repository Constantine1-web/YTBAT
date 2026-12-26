"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  Clapperboard,
  ExternalLink,
  Eye,
  Lock,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  Youtube,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { WorkflowStepper } from "@/components/ui/WorkflowStepper";
import { useToast } from "@/components/ui/ToastProvider";
import {
  formatRelativeTime,
  formatShortTime,
  getBadgeClasses,
  getIdeaSourcePlain,
  getPlainStatus,
} from "@/lib/status";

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
  actual_cost_usd?: number | null;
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

interface SuggestedIdeaItem {
  id: string;
  title: string;
  topic: string;
  editorial_angle?: string | null;
  source_type: string;
  audience_interest_score?: number | null;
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
  suggested_ideas: SuggestedIdeaItem[];
}

function CommandCenterContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const [inbox, setInbox] = useState<AutopilotInbox | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [leftTab, setLeftTab] = useState<"scripts" | "finished" | "progress" | "ideas">("scripts");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedIdeaId, setSelectedIdeaId] = useState<string | null>(null);

  // Inline editable script approval fields
  const [editTitle, setEditTitle] = useState("");
  const [editHook, setEditHook] = useState("");
  const [editContext, setEditContext] = useState("");
  const [editDevelopment, setEditDevelopment] = useState("");
  const [editFacts, setEditFacts] = useState("");
  const [editConclusion, setEditConclusion] = useState("");
  const [loadedCardId, setLoadedCardId] = useState<string | null>(null);

  // Controls & drawers
  const [seedTheme, setSeedTheme] = useState("");
  const [nicheDrawerOpen, setNicheDrawerOpen] = useState(false);
  const [nicheOptions, setNicheOptions] = useState<Record<string, any> | null>(null);
  const [customNicheInput, setCustomNicheInput] = useState("");
  const [scheduleCfg, setScheduleCfg] = useState<Record<string, any> | null>(null);
  const [showSafeZone, setShowSafeZone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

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
        setSelectedIdeaId((prev) => {
          if (prev && data.suggested_ideas.some((i) => i.id === prev)) return prev;
          return data.suggested_ideas[0]?.id || null;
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
    try {
      await apiRequest("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({ ...payload, archive_stale_drafts: true }),
      });
      setCustomNicheInput("");
      setNicheDrawerOpen(false);
      showToast(`Channel niche switched to "${payload.niche}".`, "success");
      loadInbox();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Failed to switch niche.";
      setErr(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleBuffer = async () => {
    if (!scheduleCfg || busy) return;
    setBusy(true);
    setErr(null);
    try {
      const updated = await apiRequest<Record<string, any>>("/api/v1/autopilot/schedule", {
        method: "PUT",
        body: JSON.stringify({
          enabled: !scheduleCfg.enabled,
          target_script_buffer: scheduleCfg.target_script_buffer || 2,
        }),
      });
      setScheduleCfg((prev) => ({ ...(prev || {}), ...updated }));
      showToast(
        updated.enabled
          ? `Hands-Free Buffer is on (${updated.target_script_buffer} scripts ready).`
          : "Hands-Free Buffer paused.",
        "success"
      );
    } catch (e) {
      const m = e instanceof Error ? e.message : "Could not update Hands-Free Buffer.";
      setErr(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handlePitchNext = useCallback(async () => {
    setBusy(true);
    setErr(null);
    try {
      const res = await apiRequest<{ production_id: string; title: string }>("/api/v1/autopilot/pitch", {
        method: "POST",
        body: JSON.stringify({ seed_theme: seedTheme.trim(), use_mock: false }),
      });
      const themeCopy = seedTheme.trim();
      setSeedTheme("");
      showToast(
        themeCopy ? `Pitching a Short around "${themeCopy}".` : `Started "${res.title}" from channel insights.`,
        "success"
      );
      setLeftTab("progress");
      setSelectedId(res.production_id);
      loadInbox();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Failed to pitch Short.";
      setErr(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  }, [loadInbox, seedTheme, showToast]);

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

  const selectedCard = allCards.find((c) => c.id === selectedId) || null;
  const selectedIdea = inbox?.suggested_ideas.find((i) => i.id === selectedIdeaId) || inbox?.suggested_ideas[0] || null;

  useEffect(() => {
    if (!selectedCard || selectedCard.id === loadedCardId) return;
    setEditTitle(selectedCard.proposed_youtube_title || selectedCard.title || "");
    setEditHook(selectedCard.script?.hook || "");
    setEditContext(selectedCard.script?.context || "");
    setEditDevelopment(selectedCard.script?.development || "");
    setEditFacts(selectedCard.script?.supporting_facts || "");
    setEditConclusion(selectedCard.script?.conclusion || "");
    setLoadedCardId(selectedCard.id);
  }, [selectedCard, loadedCardId]);

  const handleApproveScript = async () => {
    if (!selectedCard) return;
    setBusy(true);
    setErr(null);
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
      showToast("Script approved. Your Short is moving into production.", "success");
      setLeftTab("progress");
      loadInbox();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Could not approve script.";
      setErr(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleQuickApproveAndUploadPrivate = async (cardId: string) => {
    setBusy(true);
    setErr(null);
    try {
      await apiRequest(`/api/v1/reviews/${cardId}/stage-one`, {
        method: "POST",
        body: JSON.stringify({ decision: "approved", notes: "Approved from Command Center" }),
      });
      await apiRequest(`/api/v1/youtube/productions/${cardId}/upload-private`, { method: "POST" });
      showToast("Uploaded privately to YouTube. Complete the final Go-Live check in Review & Publish.", "success");
      loadInbox();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Private upload failed.";
      setErr(m);
      showToast(m, "error");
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
      showToast("Started research and script writing.", "success");
      setLeftTab("progress");
      setSelectedId(res.production_id);
      loadInbox();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Could not start idea.";
      setErr(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleRetryOrDismiss = async (cardId: string, action: "retry" | "cancel") => {
    setBusy(true);
    setErr(null);
    try {
      if (action === "retry") {
        await apiRequest(`/api/v1/productions/${cardId}/retry`, { method: "POST" });
        showToast("Retry started for this Short.", "success");
      } else {
        await apiRequest(`/api/v1/productions/${cardId}/cancel`, {
          method: "POST",
          body: JSON.stringify({ reason: "Dismissed from Command Center" }),
        });
        showToast("Short archived from your inbox.");
      }
      loadInbox();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Action failed.";
      setErr(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  if (authError && !inbox) {
    return (
      <div className="min-h-[calc(100vh-120px)] flex items-center justify-center">
        <div className="studio-card max-w-md w-full p-8 text-center space-y-5">
          <div className="h-12 w-12 mx-auto rounded-2xl bg-[#211B3A] border border-[#3D3169] flex items-center justify-center text-[#C7B8FF]">
            <Lock className="h-6 w-6" />
          </div>
          <div className="space-y-2">
            <h1 className="text-[22px] font-semibold text-studio-text">Sign in to YTBAT Studio</h1>
            <p className="text-[13px] text-studio-muted leading-relaxed">
              Your single-owner autonomous Shorts studio is protected. Sign in to review ready scripts, preview finished cuts, and publish safely.
            </p>
          </div>
          <Link href="/login" className="studio-btn-primary w-full py-2.5 text-[13px]">
            Sign in to Studio
          </Link>
        </div>
      </div>
    );
  }

  const scriptsList = inbox?.scripts_to_approve || [];
  const finishedList = [...(inbox?.ready_for_upload || []), ...(inbox?.youtube_review || [])];
  const progressList = [...(inbox?.active_pipelines || []), ...(inbox?.attention_needed || [])];
  const ideasList = inbox?.suggested_ideas || [];

  const q = searchQuery.trim().toLowerCase();
  const visibleCards = (
    leftTab === "scripts" ? scriptsList : leftTab === "finished" ? finishedList : leftTab === "progress" ? progressList : []
  ).filter((item) => !q || `${item.title} ${item.working_topic}`.toLowerCase().includes(q));

  const visibleIdeas = ideasList.filter(
    (idea) => !q || `${idea.title} ${idea.topic} ${idea.editorial_angle || ""}`.toLowerCase().includes(q)
  );

  const activeCardForDetail: InboxCard | null = (() => {
    if (leftTab === "ideas") return null;
    if (selectedCard && visibleCards.some((c) => c.id === selectedCard.id)) return selectedCard;
    return visibleCards[0] || selectedCard;
  })();

  const activePlain = activeCardForDetail
    ? getPlainStatus(activeCardForDetail.state, {
        pausedReason: activeCardForDetail.paused_reason,
        isScriptTab: leftTab === "scripts" || (activeCardForDetail.has_script && activeCardForDetail.state === "AWAITING_OWNER_ACTION"),
      })
    : null;

  const isScriptReady =
    activeCardForDetail &&
    activeCardForDetail.has_script &&
    (activeCardForDetail.state === "AWAITING_OWNER_ACTION" || activeCardForDetail.state === "SCRIPT_DEVELOPMENT");

  const isFinishedPreview =
    activeCardForDetail &&
    Boolean(activeCardForDetail.final_video_asset_id) &&
    (activeCardForDetail.state === "AWAITING_PRODUCTION_APPROVAL" ||
      activeCardForDetail.state === "AWAITING_PUBLICATION_APPROVAL" ||
      activeCardForDetail.state === "UPLOADED_AS_PRIVATE" ||
      activeCardForDetail.state === "PUBLISHED");

  const needsIntervention =
    activeCardForDetail &&
    (activeCardForDetail.state === "FAILED" ||
      activeCardForDetail.state === "PAUSED" ||
      activeCardForDetail.state === "BUDGET_EXCEEDED" ||
      (activeCardForDetail.state === "AWAITING_OWNER_ACTION" && !activeCardForDetail.has_script));

  const pendingActionTotal = scriptsList.length + finishedList.length;

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Page Heading */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Daily Creator Inbox
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">
            Approve what matters. Let the studio build the rest.
          </h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Review AI-pitched scripts, preview finished 9:16 cuts, and send approved Shorts to your private YouTube queue.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses(
              pendingActionTotal > 0 ? "yellow" : "green"
            )}`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                pendingActionTotal > 0 ? "bg-[#F1C46B]" : "bg-[#42D6A0]"
              }`}
            />
            {pendingActionTotal > 0 ? `${pendingActionTotal} waiting for your look` : "Inbox clear"}
          </span>
        </div>
      </div>

      {err && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8] flex items-center justify-between gap-3">
          <span>{err}</span>
          <button type="button" onClick={() => setErr(null)} className="text-[#FF9AA8]/80 hover:text-white text-[11px]">
            Dismiss
          </button>
        </div>
      )}

      {/* Channel Context Banner + Hands-Free Buffer */}
      <section className="studio-card p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="h-11 w-11 rounded-[13px] bg-gradient-to-br from-[#6C4FF0] to-[#987BFF] flex items-center justify-center text-[16px] font-bold text-white shrink-0 shadow-[0_8px_20px_rgba(108,79,240,0.3)]">
              {(inbox?.channel?.channel_name || "Y").slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-[15px] font-semibold text-studio-text truncate">
                  {inbox?.channel?.channel_name || "Configure your channel"}
                </h2>
                {inbox?.channel?.youtube_channel_title ? (
                  <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                    <Youtube className="h-3 w-3" />
                    {inbox.channel.youtube_channel_title}
                  </span>
                ) : (
                  <Link href="/review" className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-medium hover:brightness-110 ${getBadgeClasses("neutral")}`}>
                    Connect YouTube
                  </Link>
                )}
                {inbox?.channel?.niche && (
                  <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("purple")}`}>
                    {inbox.channel.niche}
                  </span>
                )}
              </div>
              <p className="text-[12px] text-studio-muted">
                {inbox?.channel
                  ? `Target length ~${inbox.channel.default_duration_target_sec} sec · Switch focus anytime without losing history`
                  : "Finish quick channel setup in Settings so new pitches match your voice and audience."}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button type="button" onClick={handleOpenNicheSwitcher} className="studio-btn">
              <RefreshCw className="h-3.5 w-3.5 text-[#C7B8FF]" />
              <span>{nicheDrawerOpen ? "Close niche picker" : "Switch niche"}</span>
            </button>

            {scheduleCfg && (
              <div className="flex items-center gap-3 rounded-[12px] border border-studio-border bg-studio-panel2 px-3.5 py-2">
                <div className="text-left">
                  <div className="text-[11px] font-semibold text-studio-text">Hands-Free Buffer</div>
                  <div className="text-[10px] text-studio-muted">
                    {scheduleCfg.enabled
                      ? `ON · ${scheduleCfg.current_script_buffer ?? 0}/${scheduleCfg.target_script_buffer ?? 2} scripts ready`
                      : "OFF · Manual pitching only"}
                  </div>
                </div>
                <SwitchToggle
                  checked={Boolean(scheduleCfg.enabled)}
                  disabled={busy}
                  ariaLabel="Hands-Free Buffer"
                  onChange={handleToggleBuffer}
                />
              </div>
            )}
          </div>
        </div>

        {/* Inline Switch Niche Drawer */}
        {nicheDrawerOpen && (
          <div className="rounded-[12px] border border-[#3D3169] bg-studio-panel2 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-[13px] font-semibold text-studio-text">Switch channel focus</h3>
                <p className="text-[11px] text-studio-muted">
                  Past Shorts, analytics, and your YouTube connection stay intact.
                </p>
              </div>
              {nicheOptions?.youtube_analysis?.detected_niche && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleSwitchNiche(nicheOptions.youtube_analysis)}
                  className="studio-btn text-[11px] border-[#264C3F] bg-[#142B24] text-[#83EDC3]"
                >
                  Restore YouTube match: {nicheOptions.youtube_analysis.detected_niche}
                </button>
              )}
            </div>

            {Array.isArray(nicheOptions?.presets) && nicheOptions.presets.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {nicheOptions.presets.map((preset: any) => (
                  <button
                    key={preset.label}
                    type="button"
                    disabled={busy}
                    onClick={() => handleSwitchNiche(preset)}
                    className="rounded-full border border-studio-border bg-studio-surface hover:border-studio-accent px-3 py-1 text-[11px] text-studio-text transition-colors"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <input
                value={customNicheInput}
                onChange={(e) => setCustomNicheInput(e.target.value)}
                placeholder="Or type any new niche (e.g. Deep Sea Mysteries, Everyday Architecture)..."
                className="studio-input flex-1 min-w-[240px]"
              />
              <button
                type="button"
                disabled={busy || customNicheInput.trim().length < 2}
                onClick={() => handleSwitchNiche({ niche: customNicheInput })}
                className="studio-btn-primary"
              >
                Apply niche
              </button>
            </div>
          </div>
        )}

        {/* Pitch Composer Row */}
        <div className="flex flex-col sm:flex-row gap-2.5 pt-1 border-t border-studio-border/60">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-studio-subtle absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              value={seedTheme}
              onChange={(e) => setSeedTheme(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !busy) handlePitchNext();
              }}
              placeholder="Optional theme or question (leave blank to auto-pick from channel insights)..."
              className="studio-input pl-10"
            />
          </div>
          <button type="button" disabled={busy} onClick={handlePitchNext} className="studio-btn-primary shrink-0 px-4">
            <Sparkles className="h-4 w-4" />
            <span>{busy ? "Working..." : "Pitch next Short"}</span>
          </button>
        </div>
      </section>

      {/* 5-Step Progress Strip */}
      <WorkflowStepper currentStep={activePlain?.stepIndex || 1} />

      {/* Main Split Workspace: Left Inbox + Right Review / Preview */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* LEFT COLUMN: WORK INBOX */}
        <section className="xl:col-span-5 studio-card overflow-hidden flex flex-col">
          <div className="p-4 border-b border-studio-border space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-studio-text">Studio queue</h2>
              <button
                type="button"
                onClick={loadInbox}
                aria-label="Refresh queue"
                className="studio-btn-quiet text-[11px] py-1 px-2"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Refresh</span>
              </button>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  { id: "scripts", label: "Scripts to approve", count: scriptsList.length },
                  { id: "finished", label: "Finished Shorts", count: finishedList.length },
                  { id: "progress", label: "In progress", count: progressList.length },
                  { id: "ideas", label: "Topic ideas", count: ideasList.length },
                ] as const
              ).map((t) => {
                const active = leftTab === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setLeftTab(t.id)}
                    className={`rounded-full border px-3 py-1.5 text-[11px] font-medium transition-colors flex items-center gap-1.5 ${
                      active
                        ? "bg-[#211B3A] border-[#8A6CFF]/50 text-[#F4F2FB]"
                        : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-studio-text"
                    }`}
                  >
                    <span>{t.label}</span>
                    <span
                      className={`rounded-full px-1.5 py-0.2 text-[10px] font-semibold ${
                        active ? "bg-[#8A6CFF]/30 text-white" : "bg-studio-surface text-studio-subtle"
                      }`}
                    >
                      {t.count}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="relative">
              <Search className="h-3.5 w-3.5 text-studio-subtle absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter queue..."
                className="studio-input pl-8 py-1.5 text-[12px]"
              />
            </div>
          </div>

          <div className="p-3 space-y-2 max-h-[620px] overflow-y-auto">
            {leftTab === "ideas" ? (
              visibleIdeas.length === 0 ? (
                <div className="text-center py-10 px-4 space-y-2">
                  <p className="text-[13px] font-medium text-studio-text">No fresh topic ideas yet</p>
                  <p className="text-[12px] text-studio-muted">
                    Use <strong className="text-studio-text">Pitch next Short</strong> above or browse angles in{" "}
                    <Link href="/planner" className="text-[#C7B8FF] underline">
                      Content Planner
                    </Link>
                    .
                  </p>
                </div>
              ) : (
                visibleIdeas.map((idea) => {
                  const sourceMeta = getIdeaSourcePlain(idea.source_type);
                  const active = selectedIdea?.id === idea.id;
                  return (
                    <button
                      key={idea.id}
                      type="button"
                      onClick={() => setSelectedIdeaId(idea.id)}
                      className={`w-full text-left rounded-[12px] border p-3.5 transition-all flex items-start gap-3 ${
                        active
                          ? "bg-[#1A182B] border-[#8A6CFF]/60 shadow-[0_6px_18px_rgba(138,108,255,0.12)]"
                          : "bg-studio-panel2/75 border-studio-border hover:border-[#3c3658]"
                      }`}
                    >
                      <div className="h-12 w-10 rounded-lg bg-gradient-to-br from-[#2B224B] to-[#171527] border border-studio-border shrink-0 flex items-center justify-center text-[9px] font-semibold text-[#C7B8FF]">
                        IDEA
                      </div>
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(sourceMeta.tone)}`}>
                            {sourceMeta.label}
                          </span>
                          {idea.audience_interest_score != null && (
                            <span className="text-[10px] text-[#83EDC3] font-medium">
                              {Math.round(idea.audience_interest_score)}% fit
                            </span>
                          )}
                        </div>
                        <div className="text-[13px] font-semibold text-studio-text truncate">{idea.title}</div>
                        <p className="text-[11px] text-studio-muted line-clamp-2">{idea.editorial_angle || idea.topic}</p>
                      </div>
                    </button>
                  );
                })
              )
            ) : visibleCards.length === 0 ? (
              <div className="text-center py-10 px-4 space-y-2">
                <p className="text-[13px] font-medium text-studio-text">Nothing waiting in this tab</p>
                <p className="text-[12px] text-studio-muted">
                  Click <strong className="text-studio-text">Pitch next Short</strong> above to research and draft a fresh script.
                </p>
              </div>
            ) : (
              visibleCards.map((card) => {
                const plain = getPlainStatus(card.state, {
                  pausedReason: card.paused_reason,
                  isScriptTab: leftTab === "scripts",
                });
                const active = activeCardForDetail?.id === card.id;
                const estSec = card.actual_duration_sec || card.script?.estimated_duration_sec;
                return (
                  <button
                    key={card.id}
                    type="button"
                    onClick={() => setSelectedId(card.id)}
                    className={`w-full text-left rounded-[12px] border p-3.5 transition-all flex items-start gap-3 ${
                      active
                        ? "bg-[#1A182B] border-[#8A6CFF]/60 shadow-[0_6px_18px_rgba(138,108,255,0.12)]"
                        : "bg-studio-panel2/75 border-studio-border hover:border-[#3c3658]"
                    }`}
                  >
                    <div
                      className={`h-14 w-10 rounded-lg border shrink-0 flex items-center justify-center text-[8px] font-semibold text-center px-1 ${
                        card.final_video_asset_id
                          ? "bg-gradient-to-br from-[#193A3E] to-[#17251D] border-[#264C3F] text-[#83EDC3]"
                          : "bg-gradient-to-br from-[#231D3F] to-[#151324] border-studio-border text-[#C7B8FF]"
                      }`}
                    >
                      {card.final_video_asset_id ? "9:16 READY" : "SCRIPT"}
                    </div>

                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(plain.tone)}`}>
                          {plain.label}
                        </span>
                        <span className="text-[10px] text-studio-subtle">{formatRelativeTime(card.updated_at)}</span>
                      </div>
                      <div className="text-[13px] font-semibold text-studio-text truncate">{card.title}</div>
                      <p className="text-[11px] text-studio-muted line-clamp-2">{card.working_topic}</p>
                      <div className="flex items-center gap-2 pt-0.5 text-[11px] text-studio-subtle">
                        <span className="text-[#B8A7FF]">{card.sources.length} cited sources</span>
                        {estSec ? <span>· ~{Math.round(estSec)} sec</span> : null}
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        {/* RIGHT COLUMN: WORKSPACE DETAIL PANE */}
        <section className="xl:col-span-7 studio-card overflow-hidden flex flex-col min-h-[620px]">
          {leftTab === "ideas" && selectedIdea ? (
            <>
              <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#92C6FF]">
                    Recommended Topic Idea
                  </div>
                  <h2 className="text-[18px] font-semibold text-studio-text mt-1">{selectedIdea.title}</h2>
                  <p className="text-[12px] text-studio-muted mt-1">{selectedIdea.topic}</p>
                </div>
                {selectedIdea.audience_interest_score != null && (
                  <span className={`rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses("green")}`}>
                    {Math.round(selectedIdea.audience_interest_score)}% niche fit
                  </span>
                )}
              </div>

              <div className="p-5 space-y-4 flex-1">
                {selectedIdea.editorial_angle && (
                  <div className="studio-subcard p-4 space-y-1">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-studio-subtle">
                      Suggested Angle
                    </div>
                    <p className="text-[13px] text-studio-text leading-relaxed">{selectedIdea.editorial_angle}</p>
                  </div>
                )}

                <div className="studio-subcard p-4 space-y-2">
                  <div className="text-[12px] font-semibold text-studio-text">What happens next</div>
                  <p className="text-[12px] text-studio-muted leading-relaxed">
                    When you start production, the studio gathers credible sources, checks originality against your past uploads, writes a natural spoken script, and pauses right here so you can approve before rendering.
                  </p>
                </div>
              </div>

              <div className="px-5 py-4 border-t border-studio-border bg-studio-panel2/40 flex flex-wrap items-center justify-between gap-3">
                <Link href="/planner" className="studio-btn-quiet">
                  Browse all topic ideas
                </Link>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleStartIdeaAutopilot(selectedIdea.id)}
                  className="studio-btn-primary"
                >
                  <Sparkles className="h-4 w-4" />
                  <span>Draft script &amp; sources</span>
                </button>
              </div>
            </>
          ) : !activeCardForDetail ? (
            <div className="flex-1 flex flex-col items-center justify-center p-10 text-center space-y-3">
              <div className="h-12 w-12 rounded-2xl bg-[#211B3A] border border-[#3D3169] flex items-center justify-center text-[#C7B8FF]">
                <Clapperboard className="h-6 w-6" />
              </div>
              <h3 className="text-[16px] font-semibold text-studio-text">Your studio is ready</h3>
              <p className="text-[13px] text-studio-muted max-w-sm leading-relaxed">
                Click <strong className="text-studio-text">Pitch next Short</strong> above and the studio will research a niche-aligned story, draft a natural spoken script, and bring it here for your quick green light.
              </p>
            </div>
          ) : isScriptReady ? (
            <>
              <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#C7B8FF]">
                    {activePlain?.label}
                  </div>
                  <h2 className="text-[18px] font-semibold text-studio-text">{activeCardForDetail.title}</h2>
                  <p className="text-[12px] text-studio-muted">
                    Estimated {activeCardForDetail.script?.estimated_duration_sec ?? 52} sec ·{" "}
                    {inbox?.channel?.niche || "Your channel"} · {activeCardForDetail.sources.length} research sources attached
                  </p>
                </div>
                <Link href={`/studio/${activeCardForDetail.id}`} className="studio-btn text-[11px] py-1.5">
                  <Clapperboard className="h-3.5 w-3.5" />
                  <span>Open in Studio</span>
                </Link>
              </div>

              <div className="p-5 space-y-3.5 flex-1 overflow-y-auto max-h-[560px]">
                <div>
                  <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                    Title
                  </label>
                  <input
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="studio-input font-medium"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                    Hook · First 3 seconds
                  </label>
                  <textarea
                    rows={2}
                    value={editHook}
                    onChange={(e) => setEditHook(e.target.value)}
                    className="studio-input resize-y"
                  />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                      Context
                    </label>
                    <textarea
                      rows={3}
                      value={editContext}
                      onChange={(e) => setEditContext(e.target.value)}
                      className="studio-input resize-y"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                      Story · Main narration
                    </label>
                    <textarea
                      rows={3}
                      value={editDevelopment}
                      onChange={(e) => setEditDevelopment(e.target.value)}
                      className="studio-input resize-y"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                    Facts &amp; sources checked ({activeCardForDetail.sources.length})
                  </label>
                  <div className="studio-subcard p-3 space-y-2">
                    <textarea
                      rows={2}
                      value={editFacts}
                      onChange={(e) => setEditFacts(e.target.value)}
                      className="studio-input text-[12px]"
                    />
                    <div className="space-y-1.5 pt-1">
                      {activeCardForDetail.sources.length === 0 ? (
                        <div className="flex items-center gap-2 text-[12px] text-studio-muted">
                          <Check className="h-3.5 w-3.5 text-[#42D6A0]" />
                          <span>No external links attached yet; claims can still be edited above.</span>
                        </div>
                      ) : (
                        activeCardForDetail.sources.slice(0, 5).map((src) => (
                          <div key={src.id} className="flex items-center justify-between gap-2 text-[12px]">
                            <span className="flex items-center gap-2 text-studio-text min-w-0">
                              <Check className="h-3.5 w-3.5 text-[#42D6A0] shrink-0" />
                              <span className="truncate">{src.title}</span>
                            </span>
                            {src.url && (
                              <a
                                href={src.url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[11px] text-[#C7B8FF] hover:underline shrink-0 inline-flex items-center gap-1"
                              >
                                Source <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                    Conclusion
                  </label>
                  <textarea
                    rows={2}
                    value={editConclusion}
                    onChange={(e) => setEditConclusion(e.target.value)}
                    className="studio-input resize-y"
                  />
                </div>
              </div>

              <div className="px-5 py-4 border-t border-studio-border bg-studio-panel2/40 flex flex-wrap items-center justify-between gap-3">
                <span className="inline-flex items-center gap-1.5 text-[12px] text-studio-muted">
                  <ShieldCheck className="h-4 w-4 text-[#42D6A0]" />
                  <span>
                    Research checked
                    {activeCardForDetail.originality_score != null
                      ? ` · Originality ${Math.round(activeCardForDetail.originality_score)}/100`
                      : ""}
                  </span>
                </span>
                <button type="button" disabled={busy} onClick={handleApproveScript} className="studio-btn-primary">
                  <Sparkles className="h-4 w-4" />
                  <span>{busy ? "Starting production..." : "Approve script & auto-produce"}</span>
                </button>
              </div>
            </>
          ) : isFinishedPreview && activeCardForDetail.final_video_asset_id ? (
            <>
              <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#83EDC3]">
                    {activePlain?.label}
                  </div>
                  <h2 className="text-[18px] font-semibold text-studio-text">{activeCardForDetail.title}</h2>
                  <p className="text-[12px] text-studio-muted">
                    Final 9:16 vertical cut · {formatShortTime(activeCardForDetail.actual_duration_sec || 52)} · Quality &amp; policy scan ready
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowSafeZone((v) => !v)}
                    className={`studio-btn text-[11px] py-1.5 ${showSafeZone ? "border-studio-accent text-[#C7B8FF]" : ""}`}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    <span>{showSafeZone ? "Hide safe zone" : "YouTube safe zone"}</span>
                  </button>
                  <Link href={`/studio/${activeCardForDetail.id}`} className="studio-btn text-[11px] py-1.5">
                    <Clapperboard className="h-3.5 w-3.5" />
                    <span>Open in Studio</span>
                  </Link>
                </div>
              </div>

              <div className="p-5 flex-1 flex flex-col lg:flex-row items-center lg:items-start gap-6">
                {/* 9:16 Phone Monitor */}
                <div className="relative w-[224px] shrink-0 aspect-[9/16] rounded-[24px] overflow-hidden border-[5px] border-[#29263A] bg-black shadow-[0_24px_60px_rgba(0,0,0,0.55)]">
                  <AuthorizedVideo
                    assetId={activeCardForDetail.final_video_asset_id}
                    className="w-full h-full object-contain bg-black"
                  />
                  {showSafeZone && (
                    <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-3 text-[9px] font-medium text-white/75">
                      <div className="flex justify-between px-1">
                        <span>Safe Top Area</span>
                        <span>Shorts UI</span>
                      </div>
                      <div className="space-y-1">
                        <div className="self-end ml-auto w-8 text-center rounded bg-black/55 py-1 border border-white/20">
                          ♡<br />Share
                        </div>
                        <div className="rounded bg-[#FF7589]/15 border border-dashed border-[#FF7589]/60 px-2 py-1.5 text-[9px] text-[#FF9AA8]">
                          Bottom YouTube title overlay zone — kept clear of captions
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* Quality & Readiness Details */}
                <div className="flex-1 min-w-0 space-y-4 w-full">
                  <div className="space-y-1">
                    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${getBadgeClasses("green")}`}>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Quality &amp; policy check clear
                    </span>
                    <h3 className="text-[15px] font-semibold text-studio-text pt-1">Final Short preview</h3>
                    <p className="text-[12px] text-studio-muted leading-relaxed">
                      Watch the full vertical cut, verify caption framing with the safe-zone guide, and approve to upload privately to YouTube.
                    </p>
                  </div>

                  <div className="studio-subcard divide-y divide-studio-border">
                    <div className="px-3.5 py-2.5 flex items-center justify-between text-[12px]">
                      <span className="text-studio-muted">Originality review</span>
                      <span className="text-[#83EDC3] font-medium">
                        {activeCardForDetail.originality_score != null
                          ? `${Math.round(activeCardForDetail.originality_score)}/100 · Passed`
                          : "Passed"}
                      </span>
                    </div>
                    <div className="px-3.5 py-2.5 flex items-center justify-between text-[12px]">
                      <span className="text-studio-muted">Verified sources attached</span>
                      <span className="text-studio-text font-medium">{activeCardForDetail.sources.length} sources</span>
                    </div>
                    <div className="px-3.5 py-2.5 flex items-center justify-between text-[12px]">
                      <span className="text-studio-muted">Music &amp; asset licences</span>
                      <span className="text-[#83EDC3] font-medium">
                        {activeCardForDetail.music_asset_id ? "Rights verified" : "Check soundtrack in Studio"}
                      </span>
                    </div>
                    <div className="px-3.5 py-2.5 flex items-center justify-between text-[12px]">
                      <span className="text-studio-muted">Production cost</span>
                      <span className="text-[#83EDC3] font-semibold">
                        ${(activeCardForDetail.actual_cost_usd ?? activeCardForDetail.estimated_cost_usd ?? 0).toFixed(2)}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="px-5 py-4 border-t border-studio-border bg-studio-panel2/40 flex flex-wrap items-center justify-between gap-3">
                <span className="text-[12px] text-studio-muted">
                  Nothing goes public without your separate Stage 2 approval.
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  <Link href="/review" className="studio-btn">
                    Open Review &amp; Publish
                  </Link>
                  {activeCardForDetail.state === "AWAITING_PRODUCTION_APPROVAL" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleQuickApproveAndUploadPrivate(activeCardForDetail.id)}
                      className="studio-btn-primary"
                    >
                      <UploadCloud className="h-4 w-4" />
                      <span>Approve &amp; upload privately</span>
                    </button>
                  )}
                  {activeCardForDetail.published_url && (
                    <a
                      href={activeCardForDetail.published_url}
                      target="_blank"
                      rel="noreferrer"
                      className="studio-btn-primary"
                    >
                      <span>Watch on YouTube</span>
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>
              </div>
            </>
          ) : (
            /* In Progress / Attention Needed */
            <>
              <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses(activePlain?.tone || "purple")}`}>
                    {activePlain?.label}
                  </span>
                  <h2 className="text-[18px] font-semibold text-studio-text pt-1">{activeCardForDetail.title}</h2>
                  <p className="text-[12px] text-studio-muted">{activeCardForDetail.working_topic}</p>
                </div>
                <Link href={`/studio/${activeCardForDetail.id}`} className="studio-btn text-[11px] py-1.5">
                  <Clapperboard className="h-3.5 w-3.5" />
                  <span>Open Studio</span>
                </Link>
              </div>

              <div className="p-5 space-y-4 flex-1">
                <div className="studio-subcard p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-[13px] font-semibold text-studio-text">Production progress</h3>
                    <span className="text-[11px] text-studio-muted">{activePlain?.hint}</span>
                  </div>
                  <div className="divide-y divide-studio-border text-[12px]">
                    <div className="py-2 flex items-center justify-between">
                      <span className="text-studio-muted">Research &amp; script</span>
                      <span className="text-[#83EDC3] font-medium">
                        {activeCardForDetail.has_script ? "Complete" : "In progress"}
                      </span>
                    </div>
                    <div className="py-2 flex items-center justify-between">
                      <span className="text-studio-muted">Scene plan &amp; visuals</span>
                      <span className="text-studio-text font-medium">
                        {activeCardForDetail.has_storyboard ? "Ready" : "Queued next"}
                      </span>
                    </div>
                    <div className="py-2 flex items-center justify-between">
                      <span className="text-studio-muted">Narration, music &amp; captions</span>
                      <span className="text-studio-text font-medium">
                        {activeCardForDetail.final_video_asset_id ? "Complete" : "Automated in pipeline"}
                      </span>
                    </div>
                    <div className="py-2 flex items-center justify-between">
                      <span className="text-studio-muted">Quality &amp; policy scan</span>
                      <span className="text-studio-muted">
                        {activeCardForDetail.final_video_asset_id ? "Complete" : "Runs after render"}
                      </span>
                    </div>
                  </div>
                </div>

                {needsIntervention && (
                  <div className="rounded-[12px] border border-[#4B3C1F] bg-[#2C2416]/60 p-4 space-y-2">
                    <div className="flex items-center gap-2 text-[13px] font-semibold text-[#F2CA77]">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      <span>This step paused for your attention</span>
                    </div>
                    <p className="text-[12px] text-studio-muted">
                      Open Production Studio to review scenes, adjust inputs, or retry the step below.
                    </p>
                    {(activeCardForDetail.last_error || activeCardForDetail.paused_reason) && (
                      <details className="pt-1">
                        <summary className="cursor-pointer inline-flex items-center gap-1 text-[11px] text-[#F2CA77]/90 hover:text-white">
                          <ChevronDown className="h-3 w-3" />
                          <span>Advanced technical details</span>
                        </summary>
                        <pre className="mt-2 rounded-lg bg-[#0E0D17] border border-studio-border p-2.5 text-[11px] font-mono text-studio-muted whitespace-pre-wrap">
                          {activeCardForDetail.last_error || activeCardForDetail.paused_reason}
                        </pre>
                      </details>
                    )}
                  </div>
                )}
              </div>

              <div className="px-5 py-4 border-t border-studio-border bg-studio-panel2/40 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  {needsIntervention && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleRetryOrDismiss(activeCardForDetail.id, "retry")}
                      className="studio-btn"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      <span>Retry step</span>
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRetryOrDismiss(activeCardForDetail.id, "cancel")}
                    className="studio-btn-quiet"
                  >
                    Dismiss
                  </button>
                </div>
                <Link href={`/studio/${activeCardForDetail.id}`} className="studio-btn-primary">
                  <Clapperboard className="h-4 w-4" />
                  <span>{needsIntervention ? "Fix in Production Studio" : "Open Production Studio"}</span>
                </Link>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

export default function CommandCenterPage() {
  return (
    <Suspense fallback={<div className="text-[13px] text-studio-muted p-6">Loading Command Center...</div>}>
      <CommandCenterContent />
    </Suspense>
  );
}
