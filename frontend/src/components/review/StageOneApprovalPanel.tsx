"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  RotateCcw,
  Save,
  ShieldAlert,
  UploadCloud,
} from "lucide-react";
import { AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { formatVerifiedCurrency, getMusicLicenseInfo } from "@/lib/status";
import { analyzeProductionConsistency } from "@/lib/consistency";
import type { ChannelProfile, MusicTrackItem } from "@/lib/types";

interface StageOneApprovalPanelProps {
  detail: Record<string, any>;
  channel?: ChannelProfile | null;
  captions: Array<{ start: number; end: number; text: string }>;
  onCaptionsChange: (next: Array<{ start: number; end: number; text: string }>) => void;
  onSaveCaptions: () => void;
  onRebuildEdit: () => void;
  onSelectThumbnail: (id: string) => void;
  ytTitle: string;
  ytDesc: string;
  ytTags: string;
  notes: string;
  syntheticMedia: boolean;
  madeForKids: boolean;
  sponsorship: boolean;
  onChangeField: (
    field: "title" | "desc" | "tags" | "notes" | "synthetic" | "kids" | "sponsor",
    val: string | boolean
  ) => void;
  onSaveMetadata: () => void;
  onSubmitDecision: (
    decision: "approved" | "revision_requested" | "rejected",
    revisionStage?: string,
    andUploadPrivate?: boolean
  ) => void;
  onRetryUploadOnly: () => void;
  busy: boolean;
}

export function StageOneApprovalPanel({
  detail,
  channel,
  captions,
  onCaptionsChange,
  onSaveCaptions,
  onRebuildEdit,
  onSelectThumbnail,
  ytTitle,
  ytDesc,
  ytTags,
  notes,
  syntheticMedia,
  madeForKids,
  sponsorship,
  onChangeField,
  onSaveMetadata,
  onSubmitDecision,
  onRetryUploadOnly,
  busy,
}: StageOneApprovalPanelProps) {
  const [showSafeZone, setShowSafeZone] = useState(false);
  const [evidenceTab, setEvidenceTab] = useState<"script" | "sources" | "captions" | "audit">("script");
  const [revisionTarget, setRevisionTarget] = useState("SCRIPT_DEVELOPMENT");

  const prod = detail.production;
  const qa = detail.quality_reports?.[0];
  const activeScript = detail.scripts?.[0];
  const mediaSummary = detail.media_summary || {};
  const fallbackCount = Number(mediaSummary.counts?.degraded_fallback_card || 0);
  const policyRisk = String(qa?.compliance_checks?.policy_risk?.overall_risk || "low").toLowerCase();
  const contentIdRisk = String(qa?.compliance_checks?.content_id_risk || policyRisk).toLowerCase();
  const costVal = prod.actual_cost_usd ?? prod.estimated_cost_usd;
  const scenes: Array<Record<string, any>> = detail.storyboard?.scenes || [];
  const consistency = analyzeProductionConsistency(scenes, channel, prod.working_topic || "");
  const syncTone =
    consistency.overallScore === null
      ? "neutral"
      : consistency.overallScore >= 78
        ? "green"
        : consistency.overallScore >= 60
          ? "yellow"
          : "red";

  const coverLabels: Record<string, string> = {
    bold_cover_variant: "Bold Cover",
    frame_20pct: "Opening",
    frame_50pct: "Midpoint",
    frame_75pct: "Payoff",
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      {/* Left: 9:16 Preview + Quality/Policy/Rights + 4 Cover Options + Evidence */}
      <section className="xl:col-span-6 studio-card overflow-hidden">
        <div className="p-5 flex flex-col sm:flex-row gap-5 items-center sm:items-start border-b border-studio-border">
          <div className="space-y-2 shrink-0 flex flex-col items-center">
            <div className="relative w-[178px] aspect-[9/16] rounded-[18px] overflow-hidden border-[4px] border-studio-borderStrong bg-black">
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
                <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-2 text-[8px] font-medium text-white/85">
                  <span className="self-center rounded bg-black/60 px-1.5 py-0.5 border border-white/15">
                    Top safe area
                  </span>
                  <span className="rounded bg-[#F17E8F]/20 border border-dashed border-[#F17E8F]/70 px-1.5 py-1 text-center text-[#F17E8F]">
                    Channel &amp; title overlay zone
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
              <span>{showSafeZone ? "Hide Safe Zone" : "Check Safe Zone"}</span>
            </button>
          </div>

          <div className="flex-1 min-w-0 w-full space-y-3">
            <StatusBadge
              tone={qa?.overall_passed === false || policyRisk === "high" ? "yellow" : "green"}
              dot
            >
              {qa?.overall_passed === false ? "Review warnings before upload" : "Quality & policy ready"}
            </StatusBadge>
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">{prod.title}</h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                {prod.actual_duration_sec ? `${Math.round(prod.actual_duration_sec)}s` : "9:16 Short"} · 1080 × 1920 · Cost{" "}
                <strong className="text-studio-emerald">
                  {formatVerifiedCurrency(costVal, costVal != null)}
                </strong>
              </p>
            </div>

            <div className="studio-subcard divide-y divide-studio-border text-[12px]">
              <div className="px-3.5 py-2 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Technical QA</span>
                <StatusBadge tone={qa?.overall_passed === false ? "red" : "green"}>
                  {qa?.overall_passed === false ? "Check issues" : "Passed"}
                </StatusBadge>
              </div>
              <div className="px-3.5 py-2 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Originality &amp; Script Sync</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-medium text-studio-emerald tabular-nums">
                    {prod.originality_score != null ? `${Math.round(prod.originality_score)}/100` : "—"}
                  </span>
                  <StatusBadge tone={syncTone}>
                    {consistency.overallScore !== null
                      ? `${consistency.overallScore}% sync`
                      : consistency.rubric.label}
                  </StatusBadge>
                </div>
              </div>
              <div className="px-3.5 py-2 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Copyright &amp; Music License</span>
                <StatusBadge
                  tone={contentIdRisk === "high" ? "red" : contentIdRisk === "medium" ? "yellow" : "green"}
                >
                  <CheckCircle2 className="h-3 w-3" />
                  {contentIdRisk === "low" ? "Cleared" : `${contentIdRisk} risk`}
                </StatusBadge>
              </div>
              <div className="px-3.5 py-2 flex items-center justify-between gap-2">
                <span className="text-studio-muted">YouTube Policy Pre-Scan</span>
                <StatusBadge
                  tone={policyRisk === "high" ? "red" : policyRisk === "medium" ? "yellow" : "green"}
                >
                  {policyRisk === "low" ? "Clear" : `Check (${policyRisk})`}
                </StatusBadge>
              </div>
            </div>

            {fallbackCount > 0 && (
              <div className="rounded-[8px] border border-[#F0BD70]/30 bg-[#F0BD70]/10 p-3 text-[11px] text-studio-amber flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  {fallbackCount} scene(s) used editorial fallback cards.{" "}
                  <Link href={`/studio/${prod.id}`} className="underline text-studio-text">
                    Replace in Studio
                  </Link>
                </span>
              </div>
            )}
          </div>
        </div>

        {/* 4 Cover Options */}
        <div className="p-5 border-b border-studio-border space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-[13px] font-semibold text-studio-text">Choose cover frame</h3>
              <p className="text-[11px] text-studio-muted">Select one of the extracted frames or bold cover.</p>
            </div>
            <span className="text-[11px] text-studio-subtle">
              {detail?.candidate_thumbnails?.length || 0} option(s)
            </span>
          </div>

          {detail?.candidate_thumbnails?.length > 0 ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              {detail.candidate_thumbnails.slice(0, 4).map((thumb: any) => (
                <button
                  key={thumb.id}
                  type="button"
                  onClick={() => onSelectThumbnail(thumb.id)}
                  className={`text-left rounded-[8px] overflow-hidden border-2 transition-colors ${
                    thumb.is_selected
                      ? "border-studio-accent"
                      : "border-studio-border hover:border-studio-borderStrong"
                  }`}
                >
                  <AuthorizedImage
                    assetId={thumb.id}
                    alt={coverLabels[thumb.model] || "Cover option"}
                    className="w-full aspect-[9/16] object-cover bg-black"
                  />
                  <div className="px-2 py-1.5 bg-studio-panel2 text-[10px] font-medium flex items-center justify-between">
                    <span className="text-studio-text truncate">{coverLabels[thumb.model] || "Frame"}</span>
                    {thumb.is_selected && <span className="text-studio-emerald">Active</span>}
                  </div>
                </button>
              ))}
            </div>
          ) : prod.thumbnail_asset_id ? (
            <AuthorizedImage
              assetId={prod.thumbnail_asset_id}
              alt="Cover preview"
              className="w-24 aspect-[9/16] rounded-[8px] border border-studio-border object-cover"
            />
          ) : null}
        </div>

        {/* Script, Sources, Captions & Licensing Proof */}
        <div className="p-4 space-y-3 bg-studio-panel2/30">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  { id: "script", label: "Script & Licenses" },
                  { id: "sources", label: `Sources (${detail?.sources?.length || 0})` },
                  { id: "captions", label: `Captions (${captions.length})` },
                  { id: "audit", label: "Decisions" },
                ] as const
              ).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setEvidenceTab(t.id)}
                  className={`rounded-[6px] border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    evidenceTab === t.id
                      ? "bg-studio-elevated border-studio-borderStrong text-studio-text"
                      : "border-studio-border text-studio-muted hover:text-studio-text"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <Link href={`/studio/${prod.id}`} className="text-[11px] text-studio-accent hover:underline">
              Edit in Studio →
            </Link>
          </div>

          <div className="studio-subcard p-3.5 max-h-52 overflow-y-auto text-[12px] space-y-2">
            {evidenceTab === "script" && (
              <>
                <p className="text-studio-text leading-relaxed">
                  {activeScript?.full_narration || "No script available."}
                </p>
                <div className="pt-2 border-t border-studio-border space-y-1.5 text-[11px]">
                  {(detail?.assets || []).map((a: any) => {
                    const info = getMusicLicenseInfo(a as MusicTrackItem);
                    return (
                      <div key={a.id} className="flex items-center justify-between gap-2">
                        <span className="truncate text-studio-muted">
                          {String(a.storage_key || a.asset_type).split("/").pop()}
                        </span>
                        <span className={info.requiresAttribution ? "text-studio-amber shrink-0" : "text-studio-emerald shrink-0"}>
                          {info.licenseName}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
            {evidenceTab === "sources" && (
              <div className="space-y-1.5">
                {(detail?.sources || []).length === 0 ? (
                  <p className="text-studio-subtle">No research sources attached.</p>
                ) : (
                  detail.sources.map((s: any) => (
                    <div key={s.id} className="flex items-center justify-between gap-2">
                      <span className="text-studio-text truncate">{s.title}</span>
                      {s.url && (
                        <a href={s.url} target="_blank" rel="noreferrer" className="text-studio-accent hover:underline shrink-0">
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
                          className="studio-input !py-1 !text-[11px]"
                        />
                      </div>
                    ))}
                    <div className="flex gap-2 pt-1">
                      <Button size="sm" onClick={onSaveCaptions} icon={<Save className="h-3 w-3" />}>
                        Save Captions
                      </Button>
                      <Button size="sm" onClick={onRebuildEdit} icon={<RotateCcw className="h-3 w-3" />}>
                        Re-render Video
                      </Button>
                    </div>
                  </>
                )}
              </div>
            )}
            {evidenceTab === "audit" && (
              <div className="space-y-1.5 text-[11px] text-studio-muted">
                {(detail?.approvals || []).length === 0 ? (
                  <p className="text-studio-subtle">No prior approval decisions yet.</p>
                ) : (
                  detail.approvals.map((ap: any) => (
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

      {/* Right: Metadata, Disclosures & Stage 1 Actions */}
      <section className="xl:col-span-6 studio-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">YouTube Metadata &amp; Disclosures</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Stage 1 uploads as <strong>Private</strong>. It will never publish publicly from this step.
            </p>
          </div>
          <Button size="sm" disabled={busy} onClick={onSaveMetadata} icon={<Save className="h-3.5 w-3.5" />}>
            Save
          </Button>
        </div>

        <div className="space-y-3">
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Video title</label>
            <input
              value={ytTitle}
              onChange={(e) => onChangeField("title", e.target.value)}
              className="studio-input"
            />
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Description</label>
            <textarea
              rows={4}
              value={ytDesc}
              onChange={(e) => onChangeField("desc", e.target.value)}
              className="studio-input"
            />
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Tags</label>
            <input
              value={ytTags}
              onChange={(e) => onChangeField("tags", e.target.value)}
              placeholder="Comma-separated tags"
              className="studio-input"
            />
          </div>
        </div>

        <div className="studio-subcard divide-y divide-studio-border px-4">
          <div className="py-3 flex items-center justify-between gap-4">
            <div>
              <div className="text-[13px] font-medium text-studio-text">Synthetic / AI content disclosure</div>
              <div className="text-[11px] text-studio-muted">
                Enable when realistic altered or AI-generated scenes could appear real to viewers.
              </div>
            </div>
            <SwitchToggle
              checked={syntheticMedia}
              ariaLabel="Synthetic or AI content disclosure"
              onChange={() => onChangeField("synthetic", !syntheticMedia)}
            />
          </div>

          <div className="py-2.5 flex flex-wrap items-center justify-between gap-3 text-[12px]">
            <span className="text-studio-muted">Audience &amp; sponsorship</span>
            <div className="flex flex-wrap gap-4">
              <label className="flex items-center gap-1.5 text-studio-muted">
                <input
                  type="checkbox"
                  checked={madeForKids}
                  onChange={(e) => onChangeField("kids", e.target.checked)}
                  className="accent-[#F5F5F7]"
                />
                <span>Made for kids</span>
              </label>
              <label className="flex items-center gap-1.5 text-studio-muted">
                <input
                  type="checkbox"
                  checked={sponsorship}
                  onChange={(e) => onChangeField("sponsor", e.target.checked)}
                  className="accent-[#F5F5F7]"
                />
                <span>Paid sponsorship</span>
              </label>
            </div>
          </div>
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">
            Review or revision notes (optional)
          </label>
          <input
            value={notes}
            onChange={(e) => onChangeField("notes", e.target.value)}
            placeholder="Record notes for audit log or revision instructions..."
            className="studio-input"
          />
        </div>

        {prod.state === "AWAITING_PRODUCTION_APPROVAL" && (
          <div className="space-y-3 pt-2 border-t border-studio-border">
            <Button
              variant="primary"
              size="lg"
              loading={busy}
              onClick={() => onSubmitDecision("approved", revisionTarget, true)}
              icon={<UploadCloud className="h-4 w-4" />}
              className="w-full"
            >
              Approve &amp; Upload Privately to YouTube
            </Button>

            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Revision target stage"
                value={revisionTarget}
                onChange={(e) => setRevisionTarget(e.target.value)}
                className="studio-input w-auto !py-1.5 !text-[12px] flex-1 min-w-[160px]"
              >
                <option value="SCRIPT_DEVELOPMENT">Revise Script</option>
                <option value="STORYBOARD_GENERATION">Revise Storyboard</option>
                <option value="MEDIA_GENERATION">Revise Visuals</option>
                <option value="AUDIO_PRODUCTION">Revise Audio</option>
                <option value="VIDEO_EDITING">Re-edit Video</option>
              </select>
              <Button
                size="sm"
                disabled={busy}
                onClick={() => onSubmitDecision("revision_requested", revisionTarget)}
                icon={<ShieldAlert className="h-3.5 w-3.5 text-studio-amber" />}
              >
                Request Revision
              </Button>
              <Button
                variant="danger"
                size="sm"
                disabled={busy}
                onClick={() => onSubmitDecision("rejected")}
              >
                Reject
              </Button>
            </div>
          </div>
        )}

        {prod.state === "APPROVED_FOR_UPLOAD" && (
          <Button
            variant="primary"
            loading={busy}
            onClick={onRetryUploadOnly}
            icon={<UploadCloud className="h-4 w-4" />}
            className="w-full"
          >
            Upload Privately to YouTube
          </Button>
        )}
      </section>
    </div>
  );
}
