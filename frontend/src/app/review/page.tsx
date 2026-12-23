"use client";

import React, { useEffect, useState } from "react";
import { CalendarClock, CheckCircle2, Globe, RotateCcw, Save, ShieldAlert, UploadCloud, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";

interface CaptionSegment {
  start: number;
  end: number;
  text: string;
}

export default function ReviewQueuePage() {
  const [queue, setQueue] = useState<Array<Record<string, any>>>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [captions, setCaptions] = useState<CaptionSegment[]>([]);
  const [ytTitle, setYtTitle] = useState("");
  const [ytDesc, setYtDesc] = useState("");
  const [ytTags, setYtTags] = useState("");
  const [notes, setNotes] = useState("");
  const [scheduledPublishAt, setScheduledPublishAt] = useState("");
  const [syntheticMedia, setSyntheticMedia] = useState(true);
  const [madeForKids, setMadeForKids] = useState(false);
  const [sponsorship, setSponsorship] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const loadQueue = () => {
    apiRequest<Array<Record<string, any>>>("/api/v1/reviews/queue")
      .then((rows) => {
        setQueue(rows);
        if (rows[0] && !selectedId) {
          setSelectedId(rows[0].id);
        }
      })
      .catch(() => null);
  };

  useEffect(() => {
    loadQueue();
  }, []);

  const loadDetail = (id: string) => {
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
  };

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    loadDetail(selectedId);
  }, [selectedId]);

  const handleSaveMetadata = async () => {
    if (!selectedId) return;
    setErrMsg(null);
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
      setMsg("Metadata and disclosure settings saved.");
      loadDetail(selectedId);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to save metadata.");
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
      setMsg("Captions saved. Click Rebuild Edit if you want to burn updated captions into a new MP4.");
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to update captions.");
    }
  };

  const handleRebuildEdit = async () => {
    if (!selectedId) return;
    await apiRequest(`/api/v1/productions/${selectedId}/rebuild-edit`, { method: "POST" });
    setMsg("Queued video re-assembly with updated assets/captions.");
    loadQueue();
  };

  const handleStageOne = async (
    decision: "approved" | "revision_requested" | "rejected",
    revisionStage = "SCRIPT_DEVELOPMENT"
  ) => {
    if (!selectedId) return;
    setMsg(null);
    setErrMsg(null);
    try {
      const res = await apiRequest<{ state: string }>(`/api/v1/reviews/${selectedId}/stage-one`, {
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
      setMsg(`Stage 1 recorded (${decision}). New state: ${res.state}`);
      loadQueue();
      loadDetail(selectedId);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Stage 1 review failed.");
    }
  };

  const handleUploadPrivate = async () => {
    if (!selectedId) return;
    setErrMsg(null);
    try {
      await apiRequest(`/api/v1/youtube/productions/${selectedId}/upload-private`, { method: "POST" });
      setMsg("Uploaded to YouTube as PRIVATE.");
      loadQueue();
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Private upload failed.");
    }
  };

  const handleApproveAndUploadPrivate = async () => {
    if (!selectedId) return;
    setMsg(null);
    setErrMsg(null);
    try {
      await apiRequest(`/api/v1/reviews/${selectedId}/stage-one`, {
        method: "POST",
        body: JSON.stringify({
          decision: "approved",
          notes,
          contains_synthetic_media: syntheticMedia,
          made_for_kids: madeForKids,
          sponsorship_disclosure: sponsorship,
        }),
      });
      await apiRequest(`/api/v1/youtube/productions/${selectedId}/upload-private`, { method: "POST" });
      await apiRequest(`/api/v1/youtube/productions/${selectedId}/poll-processing`, { method: "POST" }).catch(() => null);
      setMsg("Approved and uploaded privately to YouTube. Verify YouTube processing before publishing publicly.");
      loadQueue();
      loadDetail(selectedId);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Approve & private upload failed.");
      loadQueue();
      loadDetail(selectedId);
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
      setMsg("Cover thumbnail updated.");
      loadDetail(selectedId);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to select thumbnail.");
    }
  };

  const handleStageTwoPublish = async (useSchedule = false) => {
    if (!selectedId) return;
    setErrMsg(null);
    try {
      let publishAtIso: string | null = null;
      if (useSchedule) {
        if (!scheduledPublishAt) {
          setErrMsg("Choose a future date and time before scheduling.");
          return;
        }
        const dt = new Date(scheduledPublishAt);
        if (Number.isNaN(dt.getTime()) || dt.getTime() <= Date.now() + 60_000) {
          setErrMsg("Scheduled time must be at least 1 minute in the future.");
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
      setMsg(
        publishAtIso
          ? `Stage 2 approved & scheduled on YouTube for ${new Date(publishAtIso).toLocaleString()}.`
          : "Stage 2 approved & published publicly on YouTube."
      );
      setScheduledPublishAt("");
      loadQueue();
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Stage 2 publish failed.");
    }
  };

  const prod = detail?.production;
  const qa = detail?.quality_reports?.[0];
  const activeScript = detail?.scripts?.[0];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Supervised Review Queue</h1>
        <p className="text-sm text-slate-400">
          Mandatory Stage 1 (Production Approval) and Stage 2 (Public Publication Approval) gates.
        </p>
      </div>

      {msg && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
          {msg}
        </div>
      )}
      {errMsg && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
          {errMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="rounded-xl border border-studio-border bg-studio-surface p-4 space-y-2">
          <h2 className="text-xs font-semibold uppercase text-slate-400">Awaiting Owner Action</h2>
          {queue.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">No productions awaiting review.</p>
          ) : (
            queue.map((item) => (
              <button
                key={item.id}
                onClick={() => setSelectedId(item.id)}
                className={`w-full text-left p-3 rounded-lg border transition-colors ${
                  selectedId === item.id
                    ? "border-studio-accent bg-studio-elevated"
                    : "border-studio-border bg-studio-bg"
                }`}
              >
                <div className="text-sm font-medium text-white">{item.title}</div>
                <div className="text-[11px] font-mono text-amber-300 mt-1">{item.state}</div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-2 rounded-xl border border-studio-border bg-studio-surface p-6 space-y-6">
          {!prod ? (
            <p className="text-sm text-slate-500">Select an item from the review queue to inspect.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-semibold text-white">{prod.title}</h2>
                  <p className="text-xs text-slate-400">
                    State: <span className="font-mono text-amber-300">{prod.state}</span> • Originality:{" "}
                    {prod.originality_score ?? "—"}/100 • Est. Cost: ${Number(prod.estimated_cost_usd).toFixed(4)}
                  </p>
                </div>
              </div>

              {/* Video & Smart Thumbnail Picker */}
              <div className="flex flex-wrap gap-6 items-start">
                {prod.final_video_asset_id && (
                  <AuthorizedVideo
                    assetId={prod.final_video_asset_id}
                    className="w-52 aspect-[9/16] rounded-lg border border-studio-border bg-black"
                  />
                )}
                {detail?.candidate_thumbnails?.length > 0 ? (
                  <div className="space-y-2 flex-1 min-w-[240px]">
                    <div className="text-xs font-medium text-slate-300">
                      Smart Thumbnail Picker ({detail.candidate_thumbnails.length} options — click to select)
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      {detail.candidate_thumbnails.map((thumb: any) => {
                        const labelMap: Record<string, string> = {
                          bold_cover_variant: "Bold Cover",
                          frame_20pct: "20% Frame",
                          frame_50pct: "50% Frame",
                          frame_75pct: "75% Frame",
                        };
                        return (
                          <button
                            key={thumb.id}
                            type="button"
                            onClick={() => handleSelectThumbnail(thumb.id)}
                            className={`text-left rounded-lg overflow-hidden border-2 transition-all ${
                              thumb.is_selected
                                ? "border-studio-accent ring-2 ring-studio-accent/40"
                                : "border-studio-border hover:border-slate-500"
                            }`}
                          >
                            <AuthorizedImage
                              assetId={thumb.id}
                              alt={labelMap[thumb.model] || thumb.model}
                              className="w-full aspect-[9/16] object-cover bg-black"
                            />
                            <div className="px-2 py-1 text-[10px] font-mono text-slate-200 bg-studio-bg flex items-center justify-between">
                              <span>{labelMap[thumb.model] || thumb.model}</span>
                              {thumb.is_selected && <span className="text-emerald-400">ACTIVE</span>}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  prod.thumbnail_asset_id && (
                    <div className="space-y-1">
                      <div className="text-xs text-slate-400">Cover Thumbnail</div>
                      <AuthorizedImage
                        assetId={prod.thumbnail_asset_id}
                        alt="Short thumbnail"
                        className="w-36 aspect-[9/16] object-cover rounded-lg border border-studio-border"
                      />
                    </div>
                  )
                )}
              </div>

              {/* Automated QA & YouTube Policy/Music Risk Report */}
              {qa && (
                <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-white">
                      Automated QA Report: {qa.overall_passed ? "PASS" : "ISSUES FOUND"}
                    </span>
                    {qa.compliance_checks?.policy_risk && (
                      <span
                        className={`px-2 py-0.5 rounded font-mono text-[11px] ${
                          qa.compliance_checks.policy_risk.overall_risk === "high"
                            ? "bg-red-500/20 text-red-300"
                            : qa.compliance_checks.policy_risk.overall_risk === "medium"
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-emerald-500/20 text-emerald-300"
                        }`}
                      >
                        POLICY RISK: {String(qa.compliance_checks.policy_risk.overall_risk).toUpperCase()}
                      </span>
                    )}
                  </div>
                  <p className="text-slate-400">{qa.advisory_notice}</p>
                  {qa.compliance_checks?.policy_risk?.disclaimer && (
                    <p className="text-[11px] text-slate-500">{qa.compliance_checks.policy_risk.disclaimer}</p>
                  )}
                  {qa.issues?.length > 0 && <div className="text-red-300">Issues: {qa.issues.join(" | ")}</div>}
                  {qa.warnings?.length > 0 && <div className="text-amber-300">Warnings: {qa.warnings.join(" | ")}</div>}
                </div>
              )}

              {/* Script, Sources & Asset Licences */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                <div className="rounded-lg border border-studio-border bg-studio-bg p-3 space-y-1 max-h-48 overflow-y-auto">
                  <div className="font-semibold text-white uppercase">Narration Script</div>
                  <p className="text-slate-300">{activeScript?.full_narration || "No script found."}</p>
                </div>
                <div className="rounded-lg border border-studio-border bg-studio-bg p-3 space-y-1 max-h-48 overflow-y-auto">
                  <div className="font-semibold text-white uppercase">Asset Rights & Licences</div>
                  {(detail.assets || []).map((a: any) => (
                    <div key={a.id} className="text-slate-300">
                      <span className="font-mono text-sky-300">{a.asset_type}</span>:{" "}
                      {a.rights ? `${a.rights.source_type} (${a.rights.license_name})` : "Rights record"}
                    </div>
                  ))}
                </div>
              </div>

              {/* Editable YouTube Metadata & Disclosures */}
              <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-white uppercase">YouTube Metadata & Disclosures</span>
                  <button
                    type="button"
                    onClick={handleSaveMetadata}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-studio-elevated border border-studio-border text-xs text-slate-200"
                  >
                    <Save className="h-3 w-3" />
                    Save Metadata
                  </button>
                </div>
                <input
                  value={ytTitle}
                  onChange={(e) => setYtTitle(e.target.value)}
                  placeholder="YouTube Title (max 100 chars)"
                  className="w-full rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
                />
                <textarea
                  rows={2}
                  value={ytDesc}
                  onChange={(e) => setYtDesc(e.target.value)}
                  placeholder="YouTube Description"
                  className="w-full rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
                />
                <input
                  value={ytTags}
                  onChange={(e) => setYtTags(e.target.value)}
                  placeholder="Comma-separated tags"
                  className="w-full rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
                />
                <div className="space-y-1.5 text-xs pt-1">
                  <label className="flex items-center gap-2 text-slate-200">
                    <input type="checkbox" checked={syntheticMedia} onChange={(e) => setSyntheticMedia(e.target.checked)} />
                    Declare <code className="font-mono">status.containsSyntheticMedia</code> on YouTube
                  </label>
                  <label className="flex items-center gap-2 text-slate-200">
                    <input type="checkbox" checked={madeForKids} onChange={(e) => setMadeForKids(e.target.checked)} />
                    Made for Kids (<code className="font-mono">selfDeclaredMadeForKids</code>)
                  </label>
                  <label className="flex items-center gap-2 text-slate-200">
                    <input type="checkbox" checked={sponsorship} onChange={(e) => setSponsorship(e.target.checked)} />
                    Contains paid promotion / sponsorship disclosure
                  </label>
                </div>
              </div>

              {/* Editable Captions */}
              {captions.length > 0 && (
                <div className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-white uppercase">Synchronized Captions</span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={handleSaveCaptions}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-studio-elevated border border-studio-border text-xs text-slate-200"
                      >
                        <Save className="h-3 w-3" />
                        Save Captions
                      </button>
                      <button
                        type="button"
                        onClick={handleRebuildEdit}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-studio-border text-xs text-sky-300"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Rebuild Edit
                      </button>
                    </div>
                  </div>
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {captions.map((seg, idx) => (
                      <div key={idx} className="flex items-center gap-2 text-xs">
                        <span className="font-mono text-slate-500 w-24 shrink-0">
                          {seg.start.toFixed(1)}s–{seg.end.toFixed(1)}s
                        </span>
                        <input
                          value={seg.text}
                          onChange={(e) => {
                            const next = [...captions];
                            next[idx] = { ...seg, text: e.target.value };
                            setCaptions(next);
                          }}
                          className="flex-1 rounded border border-studio-border bg-studio-surface px-2 py-1 text-xs text-white"
                        />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Owner review notes or revision instructions..."
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white"
              />

              <div className="flex flex-wrap gap-3">
                {prod.state === "AWAITING_PRODUCTION_APPROVAL" && (
                  <>
                    <button
                      onClick={handleApproveAndUploadPrivate}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                    >
                      <UploadCloud className="h-4 w-4" />
                      OK to Upload (Private Check)
                    </button>
                    <button
                      onClick={() => handleStageOne("approved")}
                      className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-xs text-emerald-300"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      Approve Only
                    </button>
                    <button
                      onClick={() => handleStageOne("revision_requested", "AUDIO_PRODUCTION")}
                      className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-amber-500/40 bg-amber-500/10 text-xs text-amber-300"
                    >
                      Replace Audio
                    </button>
                    <button
                      onClick={() => handleStageOne("revision_requested", "SCRIPT_DEVELOPMENT")}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
                    >
                      <ShieldAlert className="h-4 w-4" />
                      Request Revisions
                    </button>
                    <button
                      onClick={() => handleStageOne("rejected")}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-600/80 hover:bg-red-500 text-xs font-medium text-white"
                    >
                      <XCircle className="h-4 w-4" />
                      Reject
                    </button>
                  </>
                )}

                {prod.state === "APPROVED_FOR_UPLOAD" && (
                  <button
                    onClick={handleUploadPrivate}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
                  >
                    <UploadCloud className="h-4 w-4" />
                    Upload Privately to YouTube
                  </button>
                )}

                {prod.state === "AWAITING_PUBLICATION_APPROVAL" && (
                  <div className="w-full rounded-lg border border-studio-border bg-studio-bg p-3 flex flex-wrap items-center gap-3">
                    <button
                      onClick={() => handleStageTwoPublish(false)}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-studio-accent hover:bg-red-500 text-xs font-medium text-white"
                    >
                      <Globe className="h-4 w-4" />
                      Stage 2: Publish Immediately
                    </button>
                    <div className="flex flex-wrap items-center gap-2 ml-auto">
                      <input
                        type="datetime-local"
                        value={scheduledPublishAt}
                        onChange={(e) => setScheduledPublishAt(e.target.value)}
                        aria-label="Scheduled publish slot"
                        className="rounded border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
                      />
                      <button
                        onClick={() => handleStageTwoPublish(true)}
                        className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white"
                      >
                        <CalendarClock className="h-4 w-4" />
                        Schedule Peak Slot
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
