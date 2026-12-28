"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Box, Clapperboard, Film, Lock, ShieldCheck, Volume2 } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { SwitchNicheModal } from "@/components/layout/SwitchNicheModal";
import { ChannelIdentityStrip } from "@/components/command-center/ChannelIdentityStrip";
import { QuickPitchPanel } from "@/components/command-center/QuickPitchPanel";
import { ActiveProductionsBar } from "@/components/command-center/ActiveProductionsBar";
import { AttentionInbox, type InboxTab } from "@/components/command-center/AttentionInbox";
import { InboxDetailPanel } from "@/components/command-center/InboxDetailPanel";
import { useToast } from "@/components/ui/ToastProvider";
import type { AutopilotInbox, ChannelProfile, InboxCard } from "@/lib/types";

function CommandCenterContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const [inbox, setInbox] = useState<AutopilotInbox | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [ytConn, setYtConn] = useState<Record<string, any> | null>(null);
  const [scheduleCfg, setScheduleCfg] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [tab, setTab] = useState<InboxTab>("scripts");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedIdeaId, setSelectedIdeaId] = useState<string | null>(null);
  const [seedTheme, setSeedTheme] = useState("");
  const [nicheModalOpen, setNicheModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(() => {
    apiRequest<Record<string, any>>("/api/v1/autopilot/schedule").then(setScheduleCfg).catch(() => null);
    apiRequest<ChannelProfile | null>("/api/v1/channel").then(setChannel).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/youtube/connection").then(setYtConn).catch(() => null);
    apiRequest<AutopilotInbox>("/api/v1/autopilot/inbox")
      .then((data) => {
        setInbox(data);
        setAuthError(null);
        setLoading(false);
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
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, 6000);
    return () => clearInterval(timer);
  }, [loadAll]);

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
          ? `Hands-Free Buffer is ON (${updated.target_script_buffer} scripts ready).`
          : "Hands-Free Buffer paused.",
        "success"
      );
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not update Hands-Free Buffer.";
      setErr(msg);
      showToast(msg, "error");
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
      setTab("progress");
      setSelectedId(res.production_id);
      loadAll();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Failed to pitch Short.";
      setErr(msg);
      showToast(msg, "error");
    } finally {
      setBusy(false);
    }
  }, [loadAll, seedTheme, showToast]);

  useEffect(() => {
    if (searchParams.get("pitch") === "1" && inbox && !busy) {
      router.replace("/");
      handlePitchNext();
    }
  }, [searchParams, inbox, busy, router, handlePitchNext]);

  const scriptsList = inbox?.scripts_to_approve || [];
  const finishedList = [...(inbox?.ready_for_upload || []), ...(inbox?.youtube_review || [])];
  const progressList = [...(inbox?.active_pipelines || []), ...(inbox?.attention_needed || [])];
  const ideasList = inbox?.suggested_ideas || [];

  const allCards: InboxCard[] = [
    ...scriptsList,
    ...finishedList,
    ...progressList,
  ];
  const selectedCard = allCards.find((c) => c.id === selectedId) || null;
  const selectedIdea = ideasList.find((i) => i.id === selectedIdeaId) || ideasList[0] || null;

  const q = searchQuery.trim().toLowerCase();
  const visibleCards = (
    tab === "scripts" ? scriptsList : tab === "finished" ? finishedList : tab === "progress" ? progressList : []
  ).filter((c) => !q || `${c.title} ${c.working_topic}`.toLowerCase().includes(q));

  const visibleIdeas = ideasList.filter(
    (idea) => !q || `${idea.title} ${idea.topic} ${idea.editorial_angle || ""}`.toLowerCase().includes(q)
  );

  const activeCardForDetail = (() => {
    if (tab === "ideas") return null;
    if (selectedCard && visibleCards.some((c) => c.id === selectedCard.id)) return selectedCard;
    return visibleCards[0] || selectedCard;
  })();

  const handleApproveScript = async (fields: {
    title: string;
    hook: string;
    context: string;
    development: string;
    supporting_facts: string;
    conclusion: string;
  }) => {
    if (!activeCardForDetail) return;
    setBusy(true);
    setErr(null);
    try {
      await apiRequest(`/api/v1/productions/${activeCardForDetail.id}/approve-script`, {
        method: "POST",
        body: JSON.stringify({
          title: fields.title,
          proposed_youtube_title: fields.title,
          hook: fields.hook,
          context: fields.context,
          development: fields.development,
          supporting_facts: fields.supporting_facts,
          conclusion: fields.conclusion,
          use_mock: false,
        }),
      });
      showToast("Script approved. Production is underway.", "success");
      setTab("progress");
      loadAll();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not approve script.";
      setErr(msg);
      showToast(msg, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleQuickUploadPrivate = async (cardId: string) => {
    setBusy(true);
    setErr(null);
    try {
      await apiRequest(`/api/v1/reviews/${cardId}/stage-one`, {
        method: "POST",
        body: JSON.stringify({ decision: "approved", notes: "Approved from Command Center" }),
      });
      await apiRequest(`/api/v1/youtube/productions/${cardId}/upload-private`, { method: "POST" });
      showToast("Uploaded privately to YouTube. Complete Stage 2 Go-Live in Review Queue.", "success");
      loadAll();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Private upload failed.";
      setErr(msg);
      showToast(msg, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStartIdea = async (ideaId: string) => {
    setBusy(true);
    setErr(null);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true&use_mock=false`,
        { method: "POST" }
      );
      showToast("Started research and script writing.", "success");
      setTab("progress");
      setSelectedId(res.production_id);
      loadAll();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not start idea.";
      setErr(msg);
      showToast(msg, "error");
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
        showToast("Retry started.", "success");
      } else {
        await apiRequest(`/api/v1/productions/${cardId}/cancel`, {
          method: "POST",
          body: JSON.stringify({ reason: "Dismissed from Command Center" }),
        });
        showToast("Short archived from your inbox.");
      }
      loadAll();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Action failed.";
      setErr(msg);
      showToast(msg, "error");
    } finally {
      setBusy(false);
    }
  };

  if (authError && !inbox) {
    return (
      <div className="max-w-5xl mx-auto py-4 sm:py-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
          <section className="lg:col-span-7 studio-card p-6 sm:p-8 flex flex-col justify-between gap-6 border-studio-borderStrong">
            <div className="space-y-3">
              <div className="inline-flex items-center gap-2 rounded-full border border-studio-accent/35 bg-studio-accent/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.1em] text-studio-accent">
                <Clapperboard className="h-3.5 w-3.5" />
                <span>YTBAT // 2.0 Voxel &amp; Shorts Studio</span>
              </div>
              <h1 className="text-[28px] sm:text-[32px] font-display font-bold tracking-tight text-studio-text leading-tight">
                AI Voxel Animation &amp; Automated Shorts Control Room
              </h1>
              <p className="text-[13px] text-studio-muted leading-relaxed">
                Generate 3D isometric voxel scenes from your scripts, animate them into 9:16 Shorts with synced captions and procedural SFX, and publish safely.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {[
                { icon: Box, title: "Voxel Image Gen", desc: "Isometric 3D block dioramas" },
                { icon: Film, title: "9:16 Animation", desc: "Motion sweeps & transitions" },
                { icon: Volume2, title: "Narration & SFX", desc: "Voice, music ducking & pops" },
                { icon: ShieldCheck, title: "2-Stage Publish", desc: "Human gate before going live" },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.title} className="studio-subcard p-3 space-y-1">
                    <Icon className="h-4 w-4 text-studio-accent" />
                    <div className="text-[12px] font-semibold text-studio-text">{item.title}</div>
                    <div className="text-[11px] text-studio-muted">{item.desc}</div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="lg:col-span-5 studio-card p-7 flex flex-col justify-center text-center space-y-5 border-studio-borderStrong">
            <div className="h-12 w-12 mx-auto rounded-[12px] bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-studio-accent">
              <Lock className="h-6 w-6" />
            </div>
            <div className="space-y-2">
              <h2 className="text-[20px] font-display font-bold text-studio-text">Sign in to YTBAT Studio</h2>
              <p className="text-[13px] text-studio-muted leading-relaxed">
                Your single-owner studio is protected. Sign in to review scripts, preview renders, and publish safely.
              </p>
            </div>
            <Link href="/login" className="studio-btn-primary w-full py-2.5 text-[13px]">
              Sign in to Studio
            </Link>
          </section>
        </div>
      </div>
    );
  }

  const pendingTotal = scriptsList.length + (inbox?.ready_for_upload?.length || 0);
  const todayLabel = new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Command Center"
        meta={todayLabel}
        title="Your Shorts desk"
        subtitle="Review vetted scripts, inspect finished cuts, and keep your channel moving with human-supervised publishing."
        actions={
          <StatusBadge tone={pendingTotal > 0 ? "yellow" : "green"} dot size="sm">
            {pendingTotal > 0 ? `${pendingTotal} waiting for review` : "Inbox clear"}
          </StatusBadge>
        }
      />

      {err && <ErrorBanner message={err} onDismiss={() => setErr(null)} />}

      <ChannelIdentityStrip
        channel={channel}
        youtubeConn={ytConn}
        scheduleCfg={scheduleCfg}
        busy={busy}
        onSwitchNiche={() => setNicheModalOpen(true)}
        onToggleBuffer={handleToggleBuffer}
      />

      <QuickPitchPanel
        seedTheme={seedTheme}
        onSeedThemeChange={setSeedTheme}
        onPitch={handlePitchNext}
        busy={busy}
        niche={channel?.niche || inbox?.channel?.niche}
      />

      {/* 4-Tile Studio KPI Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3" aria-label="Studio queue summary">
        {[
          { label: "Scripts Ready", value: scriptsList.length, tone: "text-studio-accent", hint: "Waiting for approval" },
          { label: "Animating / Active", value: progressList.length, tone: "text-studio-sky", hint: "Running in pipeline" },
          { label: "Ready to Review", value: finishedList.length, tone: "text-studio-emerald", hint: "Stage 1 & 2 queue" },
          { label: "Topic Ideas", value: ideasList.length, tone: "text-studio-amber", hint: "Drafts ready to pitch" },
        ].map((kpi) => (
          <div key={kpi.label} className="studio-card px-4 py-3 flex items-center justify-between gap-2">
            <div>
              <div className="text-[11px] font-medium text-studio-muted">{kpi.label}</div>
              <div className="text-[10px] text-studio-subtle">{kpi.hint}</div>
            </div>
            <div className={`text-[24px] font-display font-bold tabular-nums ${kpi.tone}`}>{kpi.value}</div>
          </div>
        ))}
      </section>

      <ActiveProductionsBar
        items={inbox?.active_pipelines || []}
        selectedId={activeCardForDetail?.id || null}
        onSelect={(id) => {
          setTab("progress");
          setSelectedId(id);
        }}
      />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-5">
          <AttentionInbox
            tab={tab}
            onTabChange={setTab}
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
            scriptsCount={scriptsList.length}
            finishedCount={finishedList.length}
            progressCount={progressList.length}
            ideasCount={ideasList.length}
            visibleCards={visibleCards}
            visibleIdeas={visibleIdeas}
            selectedCardId={activeCardForDetail?.id || null}
            selectedIdeaId={selectedIdea?.id || null}
            onSelectCard={setSelectedId}
            onSelectIdea={setSelectedIdeaId}
            onRefresh={loadAll}
            loading={loading}
          />
        </div>
        <div className="xl:col-span-7">
          <InboxDetailPanel
            tab={tab}
            selectedIdea={selectedIdea}
            activeCard={activeCardForDetail}
            channelNiche={channel?.niche || inbox?.channel?.niche}
            busy={busy}
            onApproveScript={handleApproveScript}
            onStartIdea={handleStartIdea}
            onQuickUploadPrivate={handleQuickUploadPrivate}
            onRetryOrDismiss={handleRetryOrDismiss}
          />
        </div>
      </div>

      <SwitchNicheModal
        open={nicheModalOpen}
        onClose={() => setNicheModalOpen(false)}
        onSwitched={loadAll}
      />
    </div>
  );
}

export default function CommandCenterPage() {
  return (
    <Suspense fallback={<div className="text-[13px] text-studio-muted p-4">Loading Command Center...</div>}>
      <CommandCenterContent />
    </Suspense>
  );
}
