"use client";

import React, { useState } from "react";
import Link from "next/link";
import { CheckCircle2, ExternalLink, Lock, ShieldCheck, Upload, Youtube } from "lucide-react";
import { apiRequest, notifyStudioRefresh } from "@/lib/api";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { useToast } from "@/components/ui/ToastProvider";

interface InlineReviewDrawerProps {
  open: boolean;
  onClose: () => void;
  production: Record<string, any>;
  detail: Record<string, any>;
  onUpdated: () => void;
}

export function InlineReviewDrawer({
  open,
  onClose,
  production,
  detail,
  onUpdated,
}: InlineReviewDrawerProps) {
  const { showToast } = useToast();
  const [title, setTitle] = useState(production.proposed_youtube_title || production.title || "");
  const [description, setDescription] = useState(production.proposed_youtube_description || "");
  const [synthetic, setSynthetic] = useState(Boolean(production.contains_synthetic_media));
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);

  const qa = detail.latest_quality_report || detail.quality_report;
  const isStageOne = production.state === "AWAITING_PRODUCTION_APPROVAL";
  const isStageTwo = production.state === "AWAITING_PUBLICATION_APPROVAL";
  const isUploaded =
    production.state === "UPLOADED_AS_PRIVATE" ||
    production.state === "YOUTUBE_PROCESSING" ||
    production.state === "APPROVED_FOR_UPLOAD";
  const isPublished = production.state === "PUBLISHED";

  const handleStageOneApprove = async () => {
    setBusy(true);
    try {
      await apiRequest(`/api/v1/productions/${production.id}/metadata`, {
        method: "PATCH",
        body: JSON.stringify({
          proposed_youtube_title: title.trim() || production.title,
          proposed_youtube_description: description.trim(),
          contains_synthetic_media: synthetic,
        }),
      }).catch(() => null);

      await apiRequest(`/api/v1/reviews/${production.id}/stage-one`, {
        method: "POST",
        body: JSON.stringify({
          decision: "approved",
          notes: notes.trim() || "Approved inside Editor",
          contains_synthetic_media: synthetic,
        }),
      });
      await apiRequest(`/api/v1/youtube/productions/${production.id}/upload-private`, {
        method: "POST",
      });
      notifyStudioRefresh();
      showToast("Approved & uploaded privately to YouTube!", "success");
      onUpdated();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Approval / private upload failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStageOneReject = async () => {
    setBusy(true);
    try {
      await apiRequest(`/api/v1/reviews/${production.id}/stage-one`, {
        method: "POST",
        body: JSON.stringify({
          decision: "revision_requested",
          revision_target_stage: "VIDEO_EDITING",
          notes: notes.trim() || "Requested revision from Editor",
        }),
      });
      notifyStudioRefresh();
      showToast("Sent back for revision.", "success");
      onUpdated();
      onClose();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not request revision.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStageTwoPublish = async () => {
    setBusy(true);
    try {
      await apiRequest(`/api/v1/reviews/${production.id}/stage-two`, {
        method: "POST",
        body: JSON.stringify({
          decision: "approved",
          notes: notes.trim() || "Explicit public publish approval from Editor",
        }),
      });
      await apiRequest(`/api/v1/youtube/productions/${production.id}/publish`, {
        method: "POST",
      });
      notifyStudioRefresh();
      showToast("Your Short is now live on YouTube!", "success");
      onUpdated();
      onClose();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Public publish failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Review & Publish to YouTube"
      subtitle="Mandatory two-stage safety gate: private upload first, then explicit public release."
      maxWidthClass="max-w-lg"
    >
      <div className="space-y-4">
        <div className="rounded-[6px] border border-[#242429] bg-[#141417] p-3 flex items-center justify-between gap-2 text-[12px]">
          <div className="flex items-center gap-2 text-[#F5F5F7]">
            <ShieldCheck className="h-4 w-4 text-[#2CE5A0]" />
            <span>YouTube Safety Gate</span>
          </div>
          <StatusBadge tone={isPublished ? "green" : isStageTwo ? "yellow" : isStageOne ? "blue" : "neutral"}>
            {isPublished
              ? "Live on YouTube"
              : isStageTwo
                ? "Stage 2: Ready to Go Live"
                : isStageOne
                  ? "Stage 1: Final Review"
                  : isUploaded
                    ? "Processing on YouTube"
                    : "Finish render first"}
          </StatusBadge>
        </div>

        {qa && (
          <div className="rounded-[6px] border border-[#242429] bg-[#141417] p-3 space-y-1 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-[#A1A1AA]">QA Check</span>
              <span className={qa.passed ? "text-[#2CE5A0] font-medium" : "text-[#F59E0B] font-medium"}>
                {qa.passed ? "Passed" : "Needs attention"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[#A1A1AA]">Production Cost</span>
              <span className="font-mono text-[#F5F5F7]">
                ${Number(production.estimated_cost_usd || 0).toFixed(2)}
              </span>
            </div>
          </div>
        )}

        <div className="space-y-2.5">
          <div className="space-y-1">
            <label className="text-[11px] font-medium text-[#A1A1AA]">YouTube Title</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="studio-input"
              maxLength={100}
            />
          </div>
          <div className="space-y-1">
            <label className="text-[11px] font-medium text-[#A1A1AA]">Description</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="studio-input resize-none"
            />
          </div>
          <label className="flex items-center gap-2 text-[12px] text-[#F5F5F7] cursor-pointer">
            <input
              type="checkbox"
              checked={synthetic}
              onChange={(e) => setSynthetic(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#F5F5F7]"
            />
            <span>Disclose synthetic / AI-generated visuals (`containsSyntheticMedia`)</span>
          </label>
          <div className="space-y-1">
            <label className="text-[11px] font-medium text-[#A1A1AA]">Review note (optional)</label>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Looks clean, pacing works well..."
              className="studio-input"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-[#242429]">
          <Link href="/review" onClick={onClose} className="text-[11px] text-[#A1A1AA] hover:text-[#F5F5F7] flex items-center gap-1">
            Open full Review Queue
            <ExternalLink className="h-3 w-3" />
          </Link>

          <div className="flex items-center gap-2">
            {isStageOne && (
              <>
                <Button size="sm" variant="ghost" loading={busy} onClick={handleStageOneReject}>
                  Request Revision
                </Button>
                <Button size="sm" variant="primary" loading={busy} onClick={handleStageOneApprove}>
                  <Upload className="h-3.5 w-3.5" />
                  Approve &amp; Upload Privately
                </Button>
              </>
            )}

            {isStageTwo && (
              <Button size="sm" variant="primary" loading={busy} onClick={handleStageTwoPublish}>
                <Youtube className="h-3.5 w-3.5" />
                Publish Publicly Now
              </Button>
            )}

            {isPublished && production.published_url && (
              <a
                href={production.published_url}
                target="_blank"
                rel="noreferrer"
                className="studio-btn-primary text-[12px]"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Watch on YouTube
              </a>
            )}

            {!isStageOne && !isStageTwo && !isPublished && (
              <span className="inline-flex items-center gap-1.5 text-[11px] text-[#71717A]">
                <Lock className="h-3 w-3" />
                Public publish locked until review stage
              </span>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}
