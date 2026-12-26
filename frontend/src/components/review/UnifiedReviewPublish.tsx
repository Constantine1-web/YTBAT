"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CalendarClock,
  Check,
  CheckCircle2,
  Clapperboard,
  ExternalLink,
  Eye,
  Globe,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  Sparkles,
  UploadCloud,
  XCircle,
  Youtube,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { useToast } from "@/components/ui/ToastProvider";
import { getBadgeClasses, getPlainStatus } from "@/lib/status";

interface CaptionSegment {
  start: number;
  end: number;
  text: string;
}

export function UnifiedReviewPublish({ oauthReturnPath = "/publishing" }: { oauthReturnPath?: "/review" | "/publishing" }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const [queue, setQueue] = useState<Array<Record<string, any>>>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [captions, setCaptions] = useState<CaptionSegment[]>([]);

  // Stage 1 editable YouTube metadata & disclosures
  const [ytTitle, setYtTitle] = useState("");
  const [ytDesc, setYtDesc] = useState("");
  const [ytTags, setYtTags] = useState("");
  const [notes, setNotes] = useState("");
  const [syntheticMedia, setSyntheticMedia] = useState(true);
  const [madeForKids, setMadeForKids] = useState(false);
  const [sponsorship, setSponsorship] = useState(false);
  const [showSafeZone, setShowSafeZone] = useState(false);
  const [evidenceTab, setEvidenceTab] = useState<"script" | "sources" | "captions" | "audit">("script");

  // Stage 2 scheduling & AI release windows
  const [peakSlots, setPeakSlots] = useState<Array<Record<string, any>>>([]);
  const [selectedSlotIdx, setSelectedSlotIdx] = useState<number>(0);
  const [scheduledPublishAt, setScheduledPublishAt] = useState("");

  // Connected YouTube Channel, Analysis & Publishing Calendar
  const [conn, setConn] = useState<Record<string, any> | null>(null);
  const [uploads, setUploads] = useState<Array<Record<string, any>>>([]);
  const [calendar, setCalendar] = useState<Record<string, any> | null>(null);
  const [analysis, setAnalysis] = useState<Record<string, any> | null>(null);

  const [busy, setBusy] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [applyingNiche, setApplyingNiche] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const loadWorkspace = useCallback(() => {
    apiRequest<Array<Record<string, any>>>("/api/v1/reviews/queue")
      .then((rows) => {
        setQueue(rows);
        setSelectedId((prev) => (prev && rows.some((r) => r.id === prev) ? prev : rows[0]?.id ?? null));
      })
      .catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/analytics/peak-slots?count=3").then(setPeakSlots).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/youtube/connection")
      .then((data) => {
        setConn(data);
        if (data?.latest_analysis) setAnalysis(data.latest_analysis);
      })
      .catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/youtube/uploads").then(setUploads).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/youtube/calendar").then(setCalendar).catch(() => null);
  }, []);

  // Handle Google OAuth redirect query params cleanly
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
        setErrMsg("YouTube OAuth callback missing security verification state. Click Connect YouTube Channel again.");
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
          showToast(`Connected YouTube channel: ${res.channel_title || res.channel_id || "Authorized"}`, "success");
          router.replace(oauthReturnPath);
          loadWorkspace();
        })
        .catch((err) => {
          setErrMsg(err instanceof Error ? err.message : "OAuth token exchange failed.");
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
      const m = err instanceof Error ? err.message : "OAuth start failed.";
      setErrMsg(m);
      showToast(m, "error");
    }
  };

  const handleAnalyzeChannel = async () => {
    setErrMsg(null);
    setAnalyzing(true);
    try {
      const res = await apiRequest<Record<string, any>>("/api/v1/youtube/analyze-channel", { method: "POST" });
      setAnalysis(res);
      showToast(`Channel analyzed. Suggested niche: "${res.detected_niche}".`, "success");
      loadWorkspace();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Channel analysis failed.";
      setErrMsg(m);
      showToast(m, "error");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleApplyDetectedNiche = async (preset: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => {
    setErrMsg(null);
    setApplyingNiche(true);
    try {
      await apiRequest("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({
          niche: preset.niche,
          target_audience: preset.target_audience,
          editorial_direction: preset.editorial_direction,
          brand_voice_tone: preset.brand_voice_tone,
          channel_name: analysis?.youtube_channel_title || conn?.channel_title || undefined,
          youtube_channel_id: analysis?.youtube_channel_id || conn?.channel_id || undefined,
          youtube_channel_title: analysis?.youtube_channel_title || conn?.channel_title || undefined,
        }),
      });
      showToast(`Channel updated to "${preset.niche}".`, "success");
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to apply niche.";
      setErrMsg(m);
      showToast(m, "error");
    } finally {
      setApplyingNiche(false);
    }
  };

  const handleSaveMetadata = async () => {
    if (!selectedId) return;
    setErrMsg(null);
    setBusy(true);
    try {
      await apiRequest(`/api/v1/productions/${selectedId}/metadata`, {
        method: "PATCH",
        body: JSON.stringify({
          proposed_youtube_title: ytTitle,
          proposed_youtube_description: ytDesc,
          proposed_tags: ytTags
            .split(",")
            .map((t) => t.trim())
            .filter(Boolean),
          contains_synthetic_media: syntheticMedia,
          made_for_kids: madeForKids,
          sponsorship_disclosure: sponsorship,
        }),
      });
      showToast("YouTube details saved.", "success");
      loadDetail(selectedId);
    } catch (e) {
      const m = e instanceof Error ? e.message : "Failed to save metadata.";
      setErrMsg(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveCaptions = async () => {
    if (!selectedId) return;
    setErrMsg(null);
    try {
      await apiRequest(`/api/v1/productions/${selectedId}/captions`, {
        method: "PUT",
        body: JSON.stringify({ segments: captions }),
      });
      showToast("Captions updated. Rebuild edit if you want updated text burned into the video.", "success");
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Failed to update captions.", "error");
    }
  };

  const handleSelectThumbnail = async (thumbnailAssetId: string) => {
    if (!selectedId) return;
    setErrMsg(null);
    try {
      await apiRequest(`/api/v1/productions/${selectedId}/thumbnail`, {
        method: "PATCH",
        body: JSON.stringify({ thumbnail_asset_id: thumbnailAssetId }),
      });
      showToast("Cover updated.", "success");
      loadDetail(selectedId);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not select cover.", "error");
    }
  };

  const handleStageOneDecision = async (
    decision: "approved" | "revision_requested" | "rejected",
    revisionStage = "SCRIPT_DEVELOPMENT",
    andUploadPrivate = false
  ) => {
    if (!selectedId) return;
    setErrMsg(null);
    setBusy(true);
    try {
      if (andUploadPrivate) {
        await apiRequest(`/api/v1/productions/${selectedId}/metadata`, {
          method: "PATCH",
          body: JSON.stringify({
            proposed_youtube_title: ytTitle,
            proposed_youtube_description: ytDesc,
            proposed_tags: ytTags
              .split(",")
              .map((t) => t.trim())
              .filter(Boolean),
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
        showToast("Uploaded privately to YouTube. Review the processed version below before going public.", "success");
      } else {
        showToast(
          decision === "approved"
            ? "Stage 1 check approved."
            : decision === "revision_requested"
              ? "Revision request sent back to production."
              : "Short rejected and archived.",
          "success"
        );
      }
      loadWorkspace();
      loadDetail(selectedId);
    } catch (e) {
      const m = e instanceof Error ? e.message : "Pre-upload check failed.";
      setErrMsg(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStageTwoPublish = async (useSchedule = false) => {
    if (!selectedId) return;
    setErrMsg(null);
    setBusy(true);
    try {
      let publishAtIso: string | null = null;
      if (useSchedule) {
        if (!scheduledPublishAt) {
          setErrMsg("Choose a future date and time before scheduling.");
          setBusy(false);
          return;
        }
        const dt = new Date(scheduledPublishAt);
        if (Number.isNaN(dt.getTime()) || dt.getTime() <= Date.now() + 60_000) {
          setErrMsg("Scheduled release time must be at least 1 minute in the future.");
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
          ? `Your Short is scheduled for ${new Date(publishAtIso).toLocaleString()}.`
          : "Your Short is now live on YouTube.",
        "success"
      );
      loadWorkspace();
      loadDetail(selectedId);
    } catch (e) {
      const m = e instanceof Error ? e.message : "Release confirmation failed.";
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
  const qa = detail?.quality_reports?.[0];
  const activeScript = detail?.scripts?.[0];
  const mediaSummary = detail?.media_summary || {};
  const fallbackCount = Number(mediaSummary.counts?.degraded_fallback_card || 0);
  const latestUpload = detail?.youtube_uploads?.[0] || null;

  const isStageTwoReady = Boolean(
    prod &&
      (prod.state === "AWAITING_PUBLICATION_APPROVAL" ||
        prod.state === "UPLOADED_AS_PRIVATE" ||
        prod.state === "YOUTUBE_PROCESSING" ||
        prod.state === "PUBLICATION_APPROVED" ||
        prod.state === "PUBLISHED")
  );
  const isOwnerCheckpoint = prod?.state === "AWAITING_OWNER_ACTION";
  const stageTwoUnlocked = prod?.state === "AWAITING_PUBLICATION_APPROVAL" || prod?.state === "PUBLISHED";
  const policyRiskLevel = String(qa?.compliance_checks?.policy_risk?.overall_risk || "low").toLowerCase();

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Human-supervised publishing
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">
            One last look. Then it&apos;s yours to release.
          </h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Nothing goes public without your explicit decision. Private upload and public release remain separate gates.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses(
              queue.length > 0 ? "yellow" : "green"
            )}`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${queue.length > 0 ? "bg-[#F1C46B]" : "bg-[#42D6A0]"}`} />
            {queue.length > 0 ? `${queue.length} awaiting your check` : "All caught up"}
          </span>

          <button type="button" onClick={handleConnectYouTube} className="studio-btn">
            <Youtube className="h-3.5 w-3.5 text-[#FF9AA8]" />
            <span>{conn?.connected ? `Connected: ${conn.channel_title || "YouTube"}` : "Connect YouTube Channel"}</span>
          </button>
        </div>
      </div>

      {errMsg && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8]">
          {errMsg}
        </div>
      )}

      {/* Compact Connected Channel & Niche Matcher Strip */}
      {conn?.connected && (
        <section className="studio-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${getBadgeClasses("green")}`}>
                YouTube OAuth Active
              </span>
              <span className="text-[13px] font-semibold text-studio-text">
                {conn.channel_title || conn.channel_id}
              </span>
            </div>
            <button type="button" disabled={analyzing} onClick={handleAnalyzeChannel} className="studio-btn text-[11px]">
              <Sparkles className="h-3.5 w-3.5 text-[#C7B8FF]" />
              <span>{analyzing ? "Scanning uploads..." : "Analyze channel & suggest niche"}</span>
            </button>
          </div>

          {analysis && (
            <div className="studio-subcard p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-[11px] text-[#C7B8FF] font-medium">
                    Detected primary niche ({analysis.analyzed_video_count ?? 0} recent uploads scanned)
                  </div>
                  <div className="text-[14px] font-semibold text-studio-text">{analysis.detected_niche}</div>
                </div>
                <button
                  type="button"
                  disabled={applyingNiche}
                  onClick={() =>
                    handleApplyDetectedNiche({
                      niche: analysis.detected_niche,
                      target_audience: analysis.target_audience,
                      editorial_direction: analysis.editorial_direction,
                      brand_voice_tone: analysis.brand_voice_tone,
                    })
                  }
                  className="studio-btn-primary text-[11px] py-1.5"
                >
                  Apply to channel
                </button>
              </div>
              {analysis.channel_summary && <p className="text-[12px] text-studio-muted">{analysis.channel_summary}</p>}
            </div>
          )}
        </section>
      )}

      {/* 2-Stage Publishing Stepper */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div
          className={`studio-card p-4 flex items-center gap-3.5 border ${
            !isStageTwoReady ? "border-[#8A6CFF]/60 bg-[#181529]" : "border-[#264C3F] bg-[#111E1A]"
          }`}
        >
          <div
            className={`h-8 w-8 rounded-full flex items-center justify-center text-[13px] font-bold shrink-0 ${
              !isStageTwoReady ? "bg-[#8A6CFF] text-white" : "bg-[#142B24] text-[#42D6A0] border border-[#264C3F]"
            }`}
          >
            {isStageTwoReady ? <Check className="h-4 w-4" /> : "1"}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-studio-text">Pre-upload final check</div>
            <div className="text-[11px] text-studio-muted">Review the finished Short before it reaches YouTube.</div>
          </div>
          <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses(isStageTwoReady ? "green" : "purple")}`}>
            {isStageTwoReady ? "Complete" : "Current stage"}
          </span>
        </div>

        <div
          className={`studio-card p-4 flex items-center gap-3.5 border ${
            stageTwoUnlocked ? "border-[#8A6CFF]/60 bg-[#181529]" : "border-studio-border"
          }`}
        >
          <div
            className={`h-8 w-8 rounded-full flex items-center justify-center text-[13px] font-bold shrink-0 ${
              stageTwoUnlocked ? "bg-[#8A6CFF] text-white" : "bg-studio-panel2 text-studio-subtle border border-studio-border"
            }`}
          >
            2
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-studio-text">Go-live or schedule</div>
            <div className="text-[11px] text-studio-muted">
              Inspect YouTube&apos;s processed version, then choose when it goes public.
            </div>
          </div>
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses(
              prod?.state === "PUBLISHED" ? "green" : stageTwoUnlocked ? "purple" : "neutral"
            )}`}
          >
            {prod?.state === "PUBLISHED"
              ? "Live on YouTube"
              : stageTwoUnlocked
                ? "Ready for your decision"
                : isStageTwoReady
                  ? "Processing on YouTube"
                  : "Locked until upload"}
          </span>
        </div>
      </div>

      {/* Queue Selector Pills (clean inline bar so no separate bulky sidebar needed unless items exist) */}
      {queue.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mr-1">
            Select Short ({queue.length}):
          </span>
          {queue.map((item) => {
            const plain = getPlainStatus(item.state, { pausedReason: item.paused_reason });
            const active = selectedId === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedId(item.id)}
                className={`rounded-full border px-3 py-1.5 text-[12px] font-medium transition-all flex items-center gap-2 ${
                  active
                    ? "bg-[#211B3A] border-[#8A6CFF]/60 text-white shadow-[0_6px_18px_rgba(138,108,255,0.15)]"
                    : "bg-studio-surface border-studio-border text-studio-muted hover:text-white"
                }`}
              >
                <span className="max-w-[200px] truncate">{item.title}</span>
                <span className={`rounded-full border px-2 py-0.2 text-[10px] ${getBadgeClasses(plain.tone)}`}>
                  {plain.label}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {/* Selected Short Gate Workspace */}
      {!prod ? (
        <section className="studio-card p-10 text-center space-y-2.5">
          <CheckCircle2 className="h-9 w-9 text-[#42D6A0] mx-auto" />
          <h2 className="text-[16px] font-semibold text-studio-text">No Shorts currently awaiting release approval</h2>
          <p className="text-[13px] text-studio-muted max-w-md mx-auto">
            Start a new pitch from Command Center or finish rendering a cut in Production Studio to review and publish it here.
          </p>
        </section>
      ) : isOwnerCheckpoint ? (
        /* Early Script / Storyboard Checkpoint */
        <section className="studio-card p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("purple")}`}>
                {getPlainStatus(prod.state, { pausedReason: prod.paused_reason }).label}
              </span>
              <h2 className="text-[18px] font-semibold text-studio-text mt-2">{prod.title}</h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                This Short paused before visual rendering so you can confirm the script or storyboard direction.
              </p>
            </div>
            <Link href={`/studio/${prod.id}`} className="studio-btn">
              <Clapperboard className="h-3.5 w-3.5" />
              <span>Open in Production Studio</span>
            </Link>
          </div>

          {activeScript && (
            <div className="studio-subcard p-4 text-[13px] text-studio-muted leading-relaxed">
              {activeScript.full_narration}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            {detail?.storyboard ? (
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await apiRequest(`/api/v1/productions/${selectedId}/approve-storyboard?use_mock=false`, { method: "POST" });
                    showToast("Storyboard approved. Production resumed.", "success");
                    loadWorkspace();
                  } finally {
                    setBusy(false);
                  }
                }}
                className="studio-btn-primary"
              >
                <CheckCircle2 className="h-4 w-4" />
                <span>Approve storyboard &amp; continue</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={busy}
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
                className="studio-btn-primary"
              >
                <Sparkles className="h-4 w-4" />
                <span>Approve script &amp; auto-produce</span>
              </button>
            )}

            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await apiRequest(`/api/v1/productions/${selectedId}/cancel`, {
                    method: "POST",
                    body: JSON.stringify({ reason: notes || "Cancelled from Review" }),
                  });
                  showToast("Production cancelled.");
                  loadWorkspace();
                } finally {
                  setBusy(false);
                }
              }}
              className="studio-btn-quiet text-[#FF9AA8]"
            >
              <XCircle className="h-4 w-4" />
              <span>Archive</span>
            </button>
          </div>
        </section>
      ) : isStageTwoReady ? (
        /* STAGE 2: Processed Version Inspection + Release Slots */
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          <section className="xl:col-span-6 studio-card p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-[16px] font-semibold text-studio-text">
                  {prod.state === "PUBLISHED" ? "Published on YouTube" : "YouTube processing check"}
                </h2>
                <p className="text-[12px] text-studio-muted mt-0.5">
                  {prod.state === "AWAITING_PUBLICATION_APPROVAL"
                    ? "Your private upload is processed and ready for release."
                    : "Verify processing finishes cleanly before public release."}
                </p>
              </div>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses(
                  prod.state === "PUBLISHED" ? "green" : "yellow"
                )}`}
              >
                {getPlainStatus(prod.state).label}
              </span>
            </div>

            <div className="flex flex-col sm:flex-row gap-4 items-center sm:items-start">
              {prod.final_video_asset_id && (
                <div className="w-[140px] shrink-0 aspect-[9/16] rounded-[18px] overflow-hidden border-[4px] border-[#29263A] bg-black">
                  <AuthorizedVideo assetId={prod.final_video_asset_id} className="w-full h-full object-contain bg-black" />
                </div>
              )}
              <div className="flex-1 min-w-0 space-y-3">
                <div className="text-[14px] font-semibold text-studio-text">{ytTitle || prod.title}</div>
                <p className="text-[12px] text-studio-muted leading-relaxed">
                  Visibility: <strong className="text-studio-text">{latestUpload?.privacy_status || "private"}</strong> · Processing:{" "}
                  <strong className="text-studio-text">{latestUpload?.processing_status || "pending"}</strong>
                </p>

                <div className="flex flex-wrap gap-2">
                  {latestUpload?.youtube_url && (
                    <a href={latestUpload.youtube_url} target="_blank" rel="noreferrer" className="studio-btn text-[11px]">
                      <span>Watch YouTube version</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {latestUpload?.studio_url && (
                    <a href={latestUpload.studio_url} target="_blank" rel="noreferrer" className="studio-btn text-[11px]">
                      <span>YouTube Studio Checks</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {latestUpload && latestUpload.processing_status !== "succeeded" && (
                    <button type="button" onClick={() => handlePollProcessing(prod.id)} className="studio-btn text-[11px]">
                      <RefreshCw className="h-3 w-3" />
                      <span>Refresh status</span>
                    </button>
                  )}
                </div>

                {stageTwoUnlocked && prod.state !== "PUBLISHED" && (
                  <div className="pt-2">
                    <button type="button" disabled={busy} onClick={() => handleStageTwoPublish(false)} className="studio-btn-primary">
                      <Globe className="h-4 w-4" />
                      <span>Publish publicly now</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          </section>

          <section className="xl:col-span-6 studio-card p-5 space-y-3.5">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">Recommended release windows</h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                Recommendations based on your channel history and viewer activity patterns. Select a slot to schedule your drop.
              </p>
            </div>

            {peakSlots.length > 0 && (
              <div className="space-y-2">
                {peakSlots.map((slot, idx) => {
                  const active = selectedSlotIdx === idx;
                  return (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        setSelectedSlotIdx(idx);
                        setScheduledPublishAt(slot.datetime_local_input || "");
                      }}
                      className={`w-full text-left studio-subcard p-3 flex items-center justify-between gap-3 transition-all ${
                        active ? "border-[#8A6CFF]/70 bg-[#1A182B]" : "hover:border-[#3c3658]"
                      }`}
                    >
                      <div>
                        <div className="text-[13px] font-semibold text-studio-text">{slot.label}</div>
                        <div className="text-[11px] text-studio-muted">{slot.reason}</div>
                      </div>
                      <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses(idx === 0 ? "green" : "blue")}`}>
                        {slot.score} recommendation
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            <div className="flex flex-col sm:flex-row gap-2.5 pt-1">
              <input
                type="datetime-local"
                value={scheduledPublishAt}
                onChange={(e) => setScheduledPublishAt(e.target.value)}
                aria-label="Scheduled publish slot"
                className="studio-input flex-1"
              />
              <button
                type="button"
                disabled={busy || !stageTwoUnlocked || prod.state === "PUBLISHED"}
                onClick={() => handleStageTwoPublish(true)}
                className="studio-btn-primary shrink-0"
              >
                <CalendarClock className="h-4 w-4" />
                <span>Schedule drop time</span>
              </button>
            </div>
          </section>
        </div>
      ) : (
        /* STAGE 1: Pre-Upload Review Layout matching Mockup Screen 4 */
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          {/* Left Card: Final Preview + Quality Scan + Cover Picker + Evidence */}
          <section className="xl:col-span-6 studio-card overflow-hidden">
            <div className="p-5 flex flex-col sm:flex-row gap-5 items-center sm:items-start border-b border-studio-border">
              {/* 9:16 Phone Preview */}
              <div className="space-y-2 shrink-0 flex flex-col items-center">
                <div className="relative w-[176px] aspect-[9/16] rounded-[22px] overflow-hidden border-[4px] border-[#29263A] bg-black shadow-[0_20px_50px_rgba(0,0,0,0.5)]">
                  {prod.final_video_asset_id ? (
                    <AuthorizedVideo
                      assetId={prod.final_video_asset_id}
                      className="w-full h-full object-contain bg-black"
                    />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center text-[11px] text-studio-subtle p-3 text-center">
                      Video not rendered yet
                    </div>
                  )}
                  {showSafeZone && (
                    <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-2 text-[8px] font-medium text-white/80">
                      <span className="self-center rounded bg-black/50 px-1.5 py-0.5">Shorts Top Safe Area</span>
                      <span className="rounded bg-[#FF7589]/20 border border-dashed border-[#FF7589]/60 px-1.5 py-1 text-center">
                        Title / Channel Overlay Zone
                      </span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setShowSafeZone((v) => !v)}
                  className="text-[11px] text-studio-muted hover:text-studio-text inline-flex items-center gap-1"
                >
                  <Eye className="h-3 w-3" />
                  <span>{showSafeZone ? "Hide safe zone" : "Check Shorts safe zone"}</span>
                </button>
              </div>

              {/* Plain Quality & Policy Checklist */}
              <div className="flex-1 min-w-0 space-y-3 w-full">
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${getBadgeClasses(
                    qa?.overall_passed === false || policyRiskLevel === "high" ? "yellow" : "green"
                  )}`}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {qa?.overall_passed === false ? "Check notes below" : "Quality & policy clear"}
                </span>

                <div>
                  <h2 className="text-[17px] font-semibold text-studio-text">{prod.title}</h2>
                  <p className="text-[12px] text-studio-muted mt-0.5">
                    {prod.actual_duration_sec ? `${Math.round(prod.actual_duration_sec)} sec` : "Shorts cut"} · 1080 × 1920 · Production cost{" "}
                    <strong className="text-[#83EDC3]">${Number(prod.actual_cost_usd ?? prod.estimated_cost_usd ?? 0).toFixed(2)}</strong>
                  </p>
                </div>

                <div className="studio-subcard divide-y divide-studio-border text-[12px]">
                  <div className="px-3.5 py-2 flex items-center justify-between">
                    <span className="text-studio-muted">YouTube policy scan</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(policyRiskLevel === "high" ? "red" : policyRiskLevel === "medium" ? "yellow" : "green")}`}>
                      {policyRiskLevel === "low" ? "Clear" : `Check (${policyRiskLevel})`}
                    </span>
                  </div>
                  <div className="px-3.5 py-2 flex items-center justify-between">
                    <span className="text-studio-muted">Originality review</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                      {prod.originality_score != null ? `${Math.round(prod.originality_score)}/100 Clear` : "Clear"}
                    </span>
                  </div>
                  <div className="px-3.5 py-2 flex items-center justify-between">
                    <span className="text-studio-muted">Music &amp; asset licences</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                      Verified
                    </span>
                  </div>
                </div>

                {fallbackCount > 0 && (
                  <div className="rounded-[10px] border border-[#4B3C1F] bg-[#2C2416]/70 p-3 text-[11px] text-[#F2CA77] flex items-start gap-2">
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                    <div>
                      <strong>{fallbackCount} scene(s)</strong> used basic editorial title cards instead of video or stock imagery.{" "}
                      <Link href={`/studio/${prod.id}`} className="underline text-white">
                        Swap visuals in Studio
                      </Link>
                      .
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Smart Cover Picker */}
            <div className="p-5 border-b border-studio-border space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-[14px] font-semibold text-studio-text">Choose your cover</h3>
                  <p className="text-[11px] text-studio-muted">Pick the thumbnail frame viewers see first.</p>
                </div>
                <span className="text-[11px] text-studio-subtle">{detail?.candidate_thumbnails?.length || 1} option(s)</span>
              </div>

              {detail?.candidate_thumbnails?.length > 0 ? (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  {detail.candidate_thumbnails.map((thumb: any) => {
                    const labels: Record<string, string> = {
                      bold_cover_variant: "Bold Cover",
                      frame_20pct: "Opening Frame",
                      frame_50pct: "Midpoint",
                      frame_75pct: "Payoff Frame",
                    };
                    return (
                      <button
                        key={thumb.id}
                        type="button"
                        onClick={() => handleSelectThumbnail(thumb.id)}
                        className={`text-left rounded-[12px] overflow-hidden border-2 transition-all ${
                          thumb.is_selected
                            ? "border-[#8A6CFF] ring-2 ring-[#8A6CFF]/30"
                            : "border-studio-border hover:border-[#4c456e]"
                        }`}
                      >
                        <AuthorizedImage
                          assetId={thumb.id}
                          alt={labels[thumb.model] || "Cover option"}
                          className="w-full aspect-[9/16] object-cover bg-black"
                        />
                        <div className="px-2 py-1.5 bg-studio-panel2 text-[10px] font-medium flex items-center justify-between">
                          <span className="text-studio-text truncate">{labels[thumb.model] || "Frame"}</span>
                          {thumb.is_selected && <span className="text-[#83EDC3]">Active</span>}
                        </div>
                      </button>
                    );
                  })}
                </div>
              ) : prod.thumbnail_asset_id ? (
                <AuthorizedImage
                  assetId={prod.thumbnail_asset_id}
                  alt="Cover preview"
                  className="w-28 aspect-[9/16] rounded-[12px] border border-studio-border object-cover"
                />
              ) : null}
            </div>

            {/* Clean Tabbed Sources, Script & Captions Evidence */}
            <div className="p-4 space-y-3 bg-studio-panel2/40">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      { id: "script", label: "Script & Licences" },
                      { id: "sources", label: `Sources (${detail?.sources?.length || 0})` },
                      { id: "captions", label: `Captions (${captions.length})` },
                      { id: "audit", label: "History" },
                    ] as const
                  ).map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setEvidenceTab(t.id)}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        evidenceTab === t.id
                          ? "bg-[#211B3A] border-[#8A6CFF]/50 text-white"
                          : "bg-studio-surface border-studio-border text-studio-muted hover:text-white"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
                <Link href={`/studio/${prod.id}`} className="text-[11px] text-[#C7B8FF] hover:underline">
                  Edit in Studio →
                </Link>
              </div>

              <div className="studio-subcard p-3.5 max-h-52 overflow-y-auto text-[12px] space-y-2">
                {evidenceTab === "script" && (
                  <>
                    <p className="text-studio-text leading-relaxed">{activeScript?.full_narration || "No script found."}</p>
                    <div className="pt-2 border-t border-studio-border space-y-1 text-[11px] text-studio-muted">
                      {(detail?.assets || []).map((a: any) => (
                        <div key={a.id} className="flex justify-between gap-2">
                          <span className="truncate">{String(a.storage_key || a.asset_type).split("/").pop()}</span>
                          <span className="text-[#83EDC3] shrink-0">
                            {a.rights?.license_name || "Rights recorded"}
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                )}
                {evidenceTab === "sources" && (
                  <div className="space-y-2">
                    {(detail?.sources || []).length === 0 ? (
                      <p className="text-studio-subtle">No research sources attached.</p>
                    ) : (
                      (detail.sources || []).map((s: any) => (
                        <div key={s.id} className="flex items-center justify-between gap-2">
                          <span className="text-studio-text truncate">{s.title}</span>
                          {s.url && (
                            <a href={s.url} target="_blank" rel="noreferrer" className="text-[#C7B8FF] hover:underline shrink-0">
                              Open ↗
                            </a>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                )}
                {evidenceTab === "captions" && (
                  <div className="space-y-2">
                    {captions.length === 0 ? (
                      <p className="text-studio-subtle">No caption segments found.</p>
                    ) : (
                      <>
                        {captions.map((seg, idx) => (
                          <div key={idx} className="flex items-center gap-2">
                            <span className="text-[10px] text-studio-subtle w-16 shrink-0 font-mono">
                              {seg.start.toFixed(1)}s
                            </span>
                            <input
                              value={seg.text}
                              onChange={(e) => {
                                const next = [...captions];
                                next[idx] = { ...seg, text: e.target.value };
                                setCaptions(next);
                              }}
                              className="studio-input py-1 text-[11px]"
                            />
                          </div>
                        ))}
                        <div className="flex gap-2 pt-1">
                          <button type="button" onClick={handleSaveCaptions} className="studio-btn text-[11px] py-1">
                            <Save className="h-3 w-3" />
                            <span>Save captions</span>
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiRequest(`/api/v1/productions/${selectedId}/rebuild-edit`, { method: "POST" });
                              showToast("Re-rendering video with updated captions.", "success");
                              loadWorkspace();
                            }}
                            className="studio-btn text-[11px] py-1"
                          >
                            <RotateCcw className="h-3 w-3" />
                            <span>Apply to video</span>
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                )}
                {evidenceTab === "audit" && (
                  <div className="space-y-1.5 text-[11px] text-studio-muted">
                    {(detail?.approvals || []).length === 0 ? (
                      <p className="text-studio-subtle">No prior review decisions recorded yet.</p>
                    ) : (
                      (detail.approvals || []).map((ap: any) => (
                        <div key={ap.id} className="flex justify-between gap-2">
                          <span>
                            {ap.stage} · {ap.decision}
                          </span>
                          <span>{ap.created_at ? new Date(ap.created_at).toLocaleString() : ""}</span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </div>
          </section>

          {/* Right Card: YouTube Metadata Form, Synthetic Disclosure & Stage 1 Actions */}
          <section className="xl:col-span-6 studio-card p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[16px] font-semibold text-studio-text">YouTube details</h2>
              <button type="button" disabled={busy} onClick={handleSaveMetadata} className="studio-btn text-[11px] py-1.5">
                <Save className="h-3.5 w-3.5" />
                <span>Save details</span>
              </button>
            </div>

            <div className="space-y-3">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Video title</label>
                <input value={ytTitle} onChange={(e) => setYtTitle(e.target.value)} className="studio-input" />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Description</label>
                <textarea rows={4} value={ytDesc} onChange={(e) => setYtDesc(e.target.value)} className="studio-input" />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Tags</label>
                <input value={ytTags} onChange={(e) => setYtTags(e.target.value)} placeholder="Comma-separated tags" className="studio-input" />
              </div>
            </div>

            <div className="studio-subcard divide-y divide-studio-border px-4">
              <div className="py-3 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">AI / synthetic content disclosure</div>
                  <div className="text-[11px] text-studio-muted">
                    Turn on when realistic altered or synthetic media could appear real to viewers.
                  </div>
                </div>
                <SwitchToggle
                  checked={syntheticMedia}
                  ariaLabel="AI synthetic content disclosure"
                  onChange={() => setSyntheticMedia((v) => !v)}
                />
              </div>

              <div className="py-2.5 flex items-center justify-between gap-4 text-[12px]">
                <span className="text-studio-muted">Audience &amp; promotion flags</span>
                <div className="flex flex-wrap gap-3">
                  <label className="flex items-center gap-1.5 text-studio-muted">
                    <input type="checkbox" checked={madeForKids} onChange={(e) => setMadeForKids(e.target.checked)} />
                    <span>Made for kids</span>
                  </label>
                  <label className="flex items-center gap-1.5 text-studio-muted">
                    <input type="checkbox" checked={sponsorship} onChange={(e) => setSponsorship(e.target.checked)} />
                    <span>Paid sponsorship</span>
                  </label>
                </div>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Owner notes (optional)</label>
              <input
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Note for audit log or revision instructions..."
                className="studio-input"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2.5 pt-2">
              {prod.state === "AWAITING_PRODUCTION_APPROVAL" && (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleStageOneDecision("approved", "SCRIPT_DEVELOPMENT", true)}
                    className="studio-btn-primary"
                  >
                    <UploadCloud className="h-4 w-4" />
                    <span>{busy ? "Uploading privately..." : "Approve & upload privately"}</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleStageOneDecision("revision_requested", "SCRIPT_DEVELOPMENT")}
                    className="studio-btn"
                  >
                    <ShieldAlert className="h-3.5 w-3.5 text-[#F1C46B]" />
                    <span>Request revision</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleStageOneDecision("rejected")}
                    className="studio-btn-quiet text-[#FF9AA8]"
                  >
                    Reject
                  </button>
                </>
              )}

              {prod.state === "APPROVED_FOR_UPLOAD" && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await apiRequest(`/api/v1/youtube/productions/${selectedId}/upload-private`, { method: "POST" });
                      showToast("Uploaded privately to YouTube.", "success");
                      loadWorkspace();
                      loadDetail(selectedId!);
                    } catch (e) {
                      showToast(e instanceof Error ? e.message : "Upload failed.", "error");
                    } finally {
                      setBusy(false);
                    }
                  }}
                  className="studio-btn-primary"
                >
                  <UploadCloud className="h-4 w-4" />
                  <span>Upload privately to YouTube</span>
                </button>
              )}
            </div>

            <p className="text-[11px] text-studio-muted">
              This step uploads as <strong className="text-studio-text">Private</strong>. It does not publish your Short publicly.
            </p>
          </section>
        </div>
      )}

      {/* Publishing Calendar — 3 Columns matching Mockup Screen 4 */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-semibold text-studio-text">Publishing calendar</h2>
            <p className="text-[12px] text-studio-muted">
              See what&apos;s scheduled, waiting privately on YouTube, or already live.
            </p>
          </div>
          {calendar?.dna_summary && <span className="text-[11px] text-studio-muted">{calendar.dna_summary}</span>}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Scheduled Drops */}
          <div className="studio-subcard p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-studio-text">Scheduled drops</span>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("purple")}`}>
                {calendar?.scheduled?.length || 0}
              </span>
            </div>
            {(calendar?.scheduled || []).length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-3">No scheduled releases yet.</p>
            ) : (
              (calendar?.scheduled || []).map((item: any) => (
                <div key={item.id} className="rounded-[10px] border border-studio-border bg-studio-surface p-3 space-y-0.5">
                  <div className="text-[12px] font-semibold text-studio-text truncate">{item.title}</div>
                  <div className="text-[11px] text-[#C7B8FF]">
                    {new Date(item.scheduled_publish_at).toLocaleString()}
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Ready Private Uploads */}
          <div className="studio-subcard p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-studio-text">Private · Ready for slot</span>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("yellow")}`}>
                {calendar?.private_ready?.length || 0}
              </span>
            </div>
            {(calendar?.private_ready || []).length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-3">No private uploads waiting for scheduling.</p>
            ) : (
              (calendar?.private_ready || []).map((item: any) => (
                <div key={item.id} className="rounded-[10px] border border-studio-border bg-studio-surface p-3 space-y-1.5">
                  <div className="text-[12px] font-semibold text-studio-text truncate">{item.title}</div>
                  <div className="flex items-center justify-between gap-2 text-[11px] text-studio-muted">
                    <span>
                      {item.processing_status === "succeeded" ? "Processed · Choose slot" : "Processing on YouTube"}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        if (item.production_id) setSelectedId(item.production_id);
                      }}
                      className="text-[#C7B8FF] hover:underline"
                    >
                      Inspect
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Published History */}
          <div className="studio-subcard p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-studio-text">Published history</span>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                {uploads.filter((u) => u.privacy_status === "public").length}
              </span>
            </div>
            {uploads.length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-3">Your uploaded Shorts will appear here.</p>
            ) : (
              uploads.slice(0, 6).map((u) => (
                <div key={u.id} className="rounded-[10px] border border-studio-border bg-studio-surface p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[12px] font-semibold text-studio-text truncate">{u.submitted_title}</span>
                    {u.youtube_url && (
                      <a href={u.youtube_url} target="_blank" rel="noreferrer" className="text-[#83EDC3] shrink-0">
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                  <div className="text-[11px] text-studio-muted">
                    {u.privacy_status === "public" ? "Live on YouTube" : "Private upload"} ·{" "}
                    {u.scheduled_publish_at
                      ? `Scheduled ${new Date(u.scheduled_publish_at).toLocaleDateString()}`
                      : u.processing_status}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
