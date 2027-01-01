"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Check, CheckCircle2, Clapperboard, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { YouTubeConnectionBar } from "@/components/review/YouTubeConnectionBar";
import { StageOneApprovalPanel } from "@/components/review/StageOneApprovalPanel";
import { StageTwoReleasePanel } from "@/components/review/StageTwoReleasePanel";
import { PublishInsightsTabs } from "@/components/review/PublishInsightsTabs";
import { useToast } from "@/components/ui/ToastProvider";
import { getPlainStatus } from "@/lib/status";
import type { ChannelProfile, PeakSlot } from "@/lib/types";

interface CaptionSegment {
  start: number;
  end: number;
  text: string;
}

export function UnifiedReviewPublish({
  oauthReturnPath = "/review",
}: {
  oauthReturnPath?: "/review" | "/publishing";
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const [queue, setQueue] = useState<Array<Record<string, any>>>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [captions, setCaptions] = useState<CaptionSegment[]>([]);

  const [ytTitle, setYtTitle] = useState("");
  const [ytDesc, setYtDesc] = useState("");
  const [ytTags, setYtTags] = useState("");
  const [notes, setNotes] = useState("");
  const [syntheticMedia, setSyntheticMedia] = useState(true);
  const [madeForKids, setMadeForKids] = useState(false);
  const [sponsorship, setSponsorship] = useState(false);

  const [peakSlots, setPeakSlots] = useState<PeakSlot[]>([]);
  const [selectedSlotIdx, setSelectedSlotIdx] = useState(0);
  const [scheduledPublishAt, setScheduledPublishAt] = useState("");

  const [conn, setConn] = useState<Record<string, any> | null>(null);
  const [analysis, setAnalysis] = useState<Record<string, any> | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);

  const [busy, setBusy] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [applyingNiche, setApplyingNiche] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const loadWorkspace = useCallback(() => {
    apiRequest<Array<Record<string, any>>>("/api/v1/reviews/queue")
      .then((rows) => {
        setQueue(rows);
        setSelectedId((prev) =>
          prev && rows.some((r) => r.id === prev) ? prev : rows[0]?.id ?? null
        );
      })
      .catch(() => null);
    apiRequest<PeakSlot[]>("/api/v1/analytics/peak-slots?count=4").then(setPeakSlots).catch(() => null);
    apiRequest<ChannelProfile | null>("/api/v1/channel").then(setChannel).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/youtube/connection?verify=true")
      .then((data) => {
        setConn(data);
        if (data?.latest_analysis) setAnalysis(data.latest_analysis);
      })
      .catch(() => null);
  }, []);

  // OAuth callback handling
  useEffect(() => {
    const code = searchParams.get("oauth_code");
    const state = searchParams.get("oauth_state");
    const oauthErr = searchParams.get("oauth_error");
    if (oauthErr) {
      setErrMsg(`YouTube OAuth declined or failed: ${oauthErr}`);
      router.replace(oauthReturnPath);
      return;
    }
    if (code) {
      if (!state) {
        setErrMsg("OAuth callback missing security verification state. Reconnect YouTube Channel.");
        router.replace(oauthReturnPath);
        return;
      }
      apiRequest<{ channel_title?: string; channel_id?: string; analysis?: Record<string, any> | null }>(
        "/api/v1/youtube/oauth/callback",
        {
          method: "POST",
          body: JSON.stringify({ code, state }),
        }
      )
        .then((res) => {
          if (res.analysis) setAnalysis(res.analysis);
          showToast(`Connected YouTube channel: ${res.channel_title || res.channel_id}`, "success");
          router.replace(oauthReturnPath);
          loadWorkspace();
        })
        .catch((err) => {
          setErrMsg(err instanceof Error ? err.message : "OAuth exchange failed.");
          router.replace(oauthReturnPath);
        });
      return;
    }
    loadWorkspace();
  }, [searchParams, router, oauthReturnPath, loadWorkspace, showToast]);

  const loadDetail = useCallback((id: string) => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${id}`).then((d) => {
      setDetail(d);
      setSyntheticMedia(Boolean(d.production.contains_synthetic_media));
      setMadeForKids(Boolean(d.production.made_for_kids));
      setSponsorship(Boolean(d.production.sponsorship_disclosure));
      setYtTitle(d.production.proposed_youtube_title || d.production.title || "");
      setYtDesc(d.production.proposed_youtube_description || "");
      setYtTags((d.production.proposed_tags || []).join(", "));
    });
    apiRequest<{ segments: CaptionSegment[] }>(`/api/v1/productions/${id}/captions`)
      .then((c) => setCaptions(c.segments || []))
      .catch(() => setCaptions([]));
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  useEffect(() => {
    if (peakSlots.length > 0 && !scheduledPublishAt) {
      setScheduledPublishAt(peakSlots[0]?.datetime_local_input || "");
    }
  }, [peakSlots, scheduledPublishAt]);

  const handleConnectYouTube = async () => {
    setErrMsg(null);
    try {
      const res = await apiRequest<{ authorization_url: string }>("/api/v1/youtube/oauth/start");
      window.location.href = res.authorization_url;
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "OAuth start failed.");
    }
  };

  const handleAnalyzeChannel = async () => {
    setAnalyzing(true);
    setErrMsg(null);
    try {
      const res = await apiRequest<Record<string, any>>("/api/v1/youtube/analyze-channel", { method: "POST" });
      setAnalysis(res);
      showToast(`Channel analyzed. Detected niche: "${res.detected_niche}".`, "success");
      loadWorkspace();
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Channel analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleApplyNiche = async (preset: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => {
    setApplyingNiche(true);
    try {
      await apiRequest("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({
          ...preset,
          channel_name: analysis?.youtube_channel_title || conn?.channel_title || undefined,
          youtube_channel_id: analysis?.youtube_channel_id || conn?.channel_id || undefined,
          youtube_channel_title: analysis?.youtube_channel_title || conn?.channel_title || undefined,
        }),
      });
      showToast(`Updated channel niche to "${preset.niche}".`, "success");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to apply niche.");
    } finally {
      setApplyingNiche(false);
    }
  };

  const handleSaveMetadata = async () => {
    if (!selectedId) return;
    setBusy(true);
    try {
      await apiRequest(`/api/v1/productions/${selectedId}/metadata`, {
        method: "PATCH",
        body: JSON.stringify({
          proposed_youtube_title: ytTitle,
          proposed_youtube_description: ytDesc,
          proposed_tags: ytTags.split(",").map((t) => t.trim()).filter(Boolean),
          contains_synthetic_media: syntheticMedia,
          made_for_kids: madeForKids,
          sponsorship_disclosure: sponsorship,
        }),
      });
      showToast("Metadata saved.", "success");
      loadDetail(selectedId);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to save metadata.");
    } finally {
      setBusy(false);
    }
  };

  const handleStageOne = async (
    decision: "approved" | "revision_requested" | "rejected",
    revisionStage = "SCRIPT_DEVELOPMENT",
    andUploadPrivate = false
  ) => {
    if (!selectedId) return;
    setBusy(true);
    setErrMsg(null);
    try {
      if (andUploadPrivate) {
        await apiRequest(`/api/v1/productions/${selectedId}/metadata`, {
          method: "PATCH",
          body: JSON.stringify({
            proposed_youtube_title: ytTitle,
            proposed_youtube_description: ytDesc,
            proposed_tags: ytTags.split(",").map((t) => t.trim()).filter(Boolean),
            contains_synthetic_media: syntheticMedia,
            made_for_kids: madeForKids,
            sponsorship_disclosure: sponsorship,
          }),
        }).catch(() => null);
      }
      await apiRequest(`/api/v1/reviews/${selectedId}/stage-one`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          notes,
          revision_target_stage: revisionStage,
          contains_synthetic_media: syntheticMedia,
          made_for_kids: madeForKids,
          sponsorship_disclosure: sponsorship,
        }),
      });
      if (andUploadPrivate) {
        await apiRequest(`/api/v1/youtube/productions/${selectedId}/upload-private`, { method: "POST" });
        await apiRequest(`/api/v1/youtube/productions/${selectedId}/poll-processing`, { method: "POST" }).catch(() => null);
        showToast("Uploaded privately to YouTube. Complete Stage 2 release once processing succeeds.", "success");
      } else {
        showToast(
          decision === "revision_requested"
            ? "Revision requested and queued."
            : decision === "rejected"
              ? "Short rejected and archived."
              : "Stage 1 approved.",
          "success"
        );
      }
      loadWorkspace();
      loadDetail(selectedId);
    } catch (e) {
      const m = e instanceof Error ? e.message : "Stage 1 action failed.";
      setErrMsg(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStageTwo = async (useSchedule: boolean) => {
    if (!selectedId) return;
    setBusy(true);
    setErrMsg(null);
    try {
      let publishAtIso: string | null = null;
      if (useSchedule) {
        if (!scheduledPublishAt) {
          setErrMsg("Choose a future drop time first.");
          setBusy(false);
          return;
        }
        const dt = new Date(scheduledPublishAt);
        if (Number.isNaN(dt.getTime()) || dt.getTime() <= Date.now() + 60_000) {
          setErrMsg("Scheduled time must be at least 1 minute in the future.");
          setBusy(false);
          return;
        }
        publishAtIso = dt.toISOString();
      }
      await apiRequest(`/api/v1/reviews/${selectedId}/stage-two`, {
        method: "POST",
        body: JSON.stringify({
          decision: "approved",
          notes: publishAtIso ? `${notes ? notes + " | " : ""}Scheduled for ${publishAtIso}` : notes,
        }),
      });
      await apiRequest(`/api/v1/youtube/productions/${selectedId}/publish`, {
        method: "POST",
        body: JSON.stringify(publishAtIso ? { publish_at: publishAtIso } : {}),
      });
      showToast(
        publishAtIso
          ? `Scheduled for ${new Date(publishAtIso).toLocaleString()}.`
          : "Your Short is now live on YouTube.",
        "success"
      );
      loadWorkspace();
      loadDetail(selectedId);
    } catch (e) {
      const m = e instanceof Error ? e.message : "Stage 2 release failed.";
      setErrMsg(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handlePollProcessing = async (productionId: string) => {
    try {
      await apiRequest(`/api/v1/youtube/productions/${productionId}/poll-processing`, { method: "POST" });
      showToast("Checked latest YouTube processing status.");
      loadWorkspace();
      if (selectedId === productionId) loadDetail(productionId);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Status check failed.", "error");
    }
  };

  const prod = detail?.production;
  const activeScript = detail?.scripts?.[0];
  const latestUpload = detail?.youtube_uploads?.[0] || null;
  const isOwnerCheckpoint = prod?.state === "AWAITING_OWNER_ACTION";
  const isStageTwo = Boolean(
    prod &&
      [
        "AWAITING_PUBLICATION_APPROVAL",
        "UPLOADED_AS_PRIVATE",
        "YOUTUBE_PROCESSING",
        "PUBLICATION_APPROVED",
        "SCHEDULED",
        "PUBLISHED",
      ].includes(prod.state)
  );
  const stageTwoUnlocked =
    prod?.state === "AWAITING_PUBLICATION_APPROVAL" || prod?.state === "PUBLISHED";

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Publish & Insights"
        title="Mandatory two-stage publishing gate"
        subtitle="Approve final cuts for private YouTube upload first, then explicitly release or schedule once YouTube processing completes."
        actions={
          <StatusBadge tone={queue.length > 0 ? "yellow" : "green"} dot size="sm">
            {queue.length > 0 ? `${queue.length} awaiting review` : "Queue clear"}
          </StatusBadge>
        }
      />

      <PublishInsightsTabs />

      {errMsg && <ErrorBanner message={errMsg} onDismiss={() => setErrMsg(null)} />}

      <YouTubeConnectionBar
        conn={conn}
        analysis={analysis}
        analyzing={analyzing}
        applyingNiche={applyingNiche}
        onConnect={handleConnectYouTube}
        onAnalyze={handleAnalyzeChannel}
        onApplyNiche={handleApplyNiche}
      />

      {/* 2-Stage Gate Banner */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div
          className={`studio-card p-4 flex items-center gap-3.5 ${
            !isStageTwo ? "border-[#7C6AE6]/55" : "border-[#4DD4A2]/35"
          }`}
        >
          <div
            className={`h-8 w-8 rounded-full flex items-center justify-center text-[13px] font-bold shrink-0 ${
              isStageTwo
                ? "bg-[#4DD4A2]/15 text-studio-emerald"
                : "bg-[#7C6AE6] text-white"
            }`}
          >
            {isStageTwo ? <Check className="h-4 w-4" /> : "1"}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-studio-text">Stage 1 · Private Upload Approval</div>
            <div className="text-[11px] text-studio-muted">Cover, metadata, disclosures, Content-ID &amp; licenses.</div>
          </div>
          <StatusBadge tone={isStageTwo ? "green" : "purple"}>
            {isStageTwo ? "Complete" : "Current"}
          </StatusBadge>
        </div>

        <div
          className={`studio-card p-4 flex items-center gap-3.5 ${
            stageTwoUnlocked ? "border-[#7C6AE6]/55" : ""
          }`}
        >
          <div
            className={`h-8 w-8 rounded-full flex items-center justify-center text-[13px] font-bold shrink-0 ${
              stageTwoUnlocked
                ? "bg-[#7C6AE6] text-white"
                : "bg-studio-elevated text-studio-subtle"
            }`}
          >
            2
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-studio-text">Stage 2 · Public Release Approval</div>
            <div className="text-[11px] text-studio-muted">Unlocks only after YouTube processing finishes.</div>
          </div>
          <StatusBadge tone={prod?.state === "PUBLISHED" ? "green" : stageTwoUnlocked ? "purple" : "neutral"}>
            {prod?.state === "PUBLISHED"
              ? "Live"
              : stageTwoUnlocked
                ? "Unlocked"
                : isStageTwo
                  ? "Processing"
                  : "Locked"}
          </StatusBadge>
        </div>
      </div>

      {/* Queue Selector Pills */}
      {queue.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
            Queue ({queue.length}):
          </span>
          {queue.map((item) => {
            const plain = getPlainStatus(item.state, { pausedReason: item.paused_reason });
            const active = selectedId === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedId(item.id)}
                className={`rounded-[8px] border px-3 py-1.5 text-[12px] font-medium transition-colors flex items-center gap-2 ${
                  active
                    ? "bg-studio-elevated border-studio-accent/60 text-studio-text"
                    : "bg-studio-surface border-studio-border text-studio-muted hover:text-studio-text"
                }`}
              >
                <span className="max-w-[200px] truncate">{item.title}</span>
                <StatusBadge tone={plain.tone}>{plain.label}</StatusBadge>
              </button>
            );
          })}
        </div>
      )}

      {!prod ? (
        <EmptyState
          icon={<CheckCircle2 className="h-5 w-5 text-studio-emerald" />}
          title="All caught up"
          description="No Shorts are currently waiting for Stage 1 or Stage 2 approval. Pitch a new Short from Overview or inspect your schedule in Publishing Calendar."
          action={
            <Link href="/publishing" className="studio-btn text-[12px]">
              View Publishing Calendar
            </Link>
          }
        />
      ) : isOwnerCheckpoint ? (
        <section className="studio-card p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <StatusBadge tone="purple">
                {getPlainStatus(prod.state, { pausedReason: prod.paused_reason }).label}
              </StatusBadge>
              <h2 className="text-[18px] font-semibold text-studio-text pt-1">{prod.title}</h2>
              <p className="text-[12px] text-studio-muted">
                Paused for your early editorial check before rendering.
              </p>
            </div>
            <Link href={`/studio/${prod.id}`} className="studio-btn text-[12px]">
              <Clapperboard className="h-3.5 w-3.5" />
              <span>Open in Studio</span>
            </Link>
          </div>
          {activeScript && (
            <div className="studio-subcard p-4 text-[13px] text-studio-muted leading-relaxed">
              {activeScript.full_narration}
            </div>
          )}
          <div className="flex flex-wrap gap-2.5">
            {detail?.storyboard ? (
              <Button
                variant="primary"
                loading={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await apiRequest(`/api/v1/productions/${selectedId}/approve-storyboard?use_mock=false`, {
                      method: "POST",
                    });
                    showToast("Storyboard approved. Production resumed.", "success");
                    loadWorkspace();
                  } finally {
                    setBusy(false);
                  }
                }}
                icon={<CheckCircle2 className="h-4 w-4" />}
              >
                Approve Storyboard &amp; Produce
              </Button>
            ) : (
              <Button
                variant="primary"
                loading={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await apiRequest(`/api/v1/productions/${selectedId}/approve-script`, {
                      method: "POST",
                      body: JSON.stringify({ use_mock: false }),
                    });
                    showToast("Script approved. Production resumed.", "success");
                    loadWorkspace();
                  } finally {
                    setBusy(false);
                  }
                }}
                icon={<Sparkles className="h-4 w-4" />}
              >
                Approve Script &amp; Auto-Produce
              </Button>
            )}
            <Button
              variant="danger"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await apiRequest(`/api/v1/productions/${selectedId}/cancel`, {
                    method: "POST",
                    body: JSON.stringify({ reason: notes || "Cancelled from Review Queue" }),
                  });
                  showToast("Short archived.");
                  loadWorkspace();
                } finally {
                  setBusy(false);
                }
              }}
              icon={<XCircle className="h-4 w-4" />}
            >
              Archive
            </Button>
          </div>
        </section>
      ) : isStageTwo ? (
        <StageTwoReleasePanel
          prod={prod}
          ytTitle={ytTitle}
          latestUpload={latestUpload}
          peakSlots={peakSlots}
          selectedSlotIdx={selectedSlotIdx}
          onSelectSlot={(idx, dt) => {
            setSelectedSlotIdx(idx);
            setScheduledPublishAt(dt);
          }}
          scheduledPublishAt={scheduledPublishAt}
          onScheduledChange={setScheduledPublishAt}
          onPollProcessing={handlePollProcessing}
          onPublish={handleStageTwo}
          busy={busy}
        />
      ) : (
        <StageOneApprovalPanel
          detail={detail!}
          channel={channel}
          captions={captions}
          onCaptionsChange={setCaptions}
          onSaveCaptions={async () => {
            if (!selectedId) return;
            await apiRequest(`/api/v1/productions/${selectedId}/captions`, {
              method: "PUT",
              body: JSON.stringify({ segments: captions }),
            });
            showToast("Captions updated.", "success");
          }}
          onRebuildEdit={async () => {
            if (!selectedId) return;
            await apiRequest(`/api/v1/productions/${selectedId}/rebuild-edit`, { method: "POST" });
            showToast("Re-rendering video with updated captions.", "success");
            loadWorkspace();
          }}
          onSelectThumbnail={async (thumbId) => {
            if (!selectedId) return;
            await apiRequest(`/api/v1/productions/${selectedId}/thumbnail`, {
              method: "PATCH",
              body: JSON.stringify({ thumbnail_asset_id: thumbId }),
            });
            showToast("Cover frame updated.", "success");
            loadDetail(selectedId);
          }}
          ytTitle={ytTitle}
          ytDesc={ytDesc}
          ytTags={ytTags}
          notes={notes}
          syntheticMedia={syntheticMedia}
          madeForKids={madeForKids}
          sponsorship={sponsorship}
          onChangeField={(field, val) => {
            if (field === "title") setYtTitle(String(val));
            if (field === "desc") setYtDesc(String(val));
            if (field === "tags") setYtTags(String(val));
            if (field === "notes") setNotes(String(val));
            if (field === "synthetic") setSyntheticMedia(Boolean(val));
            if (field === "kids") setMadeForKids(Boolean(val));
            if (field === "sponsor") setSponsorship(Boolean(val));
          }}
          onSaveMetadata={handleSaveMetadata}
          onSubmitDecision={handleStageOne}
          onRetryUploadOnly={async () => {
            if (!selectedId) return;
            setBusy(true);
            try {
              await apiRequest(`/api/v1/youtube/productions/${selectedId}/upload-private`, {
                method: "POST",
              });
              showToast("Uploaded privately to YouTube.", "success");
              loadWorkspace();
              loadDetail(selectedId);
            } catch (e) {
              setErrMsg(e instanceof Error ? e.message : "Upload failed.");
            } finally {
              setBusy(false);
            }
          }}
          busy={busy}
        />
      )}
    </div>
  );
}
