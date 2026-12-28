"use client";

import React from "react";
import { CalendarClock, ExternalLink, Globe, Lock, RefreshCw } from "lucide-react";
import { AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { getPlainStatus } from "@/lib/status";
import type { PeakSlot } from "@/lib/types";

interface StageTwoReleasePanelProps {
  prod: Record<string, any>;
  ytTitle: string;
  latestUpload: Record<string, any> | null;
  peakSlots: PeakSlot[];
  selectedSlotIdx: number;
  onSelectSlot: (idx: number, dtInput: string) => void;
  scheduledPublishAt: string;
  onScheduledChange: (val: string) => void;
  onPollProcessing: (productionId: string) => void;
  onPublish: (useSchedule: boolean) => void;
  busy: boolean;
}

export function StageTwoReleasePanel({
  prod,
  ytTitle,
  latestUpload,
  peakSlots,
  selectedSlotIdx,
  onSelectSlot,
  scheduledPublishAt,
  onScheduledChange,
  onPollProcessing,
  onPublish,
  busy,
}: StageTwoReleasePanelProps) {
  const stageTwoUnlocked =
    prod.state === "AWAITING_PUBLICATION_APPROVAL" || prod.state === "PUBLISHED";
  const isPublished = prod.state === "PUBLISHED";
  const plain = getPlainStatus(prod.state);
  const localTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
      {/* Left: Processed YouTube Preview & Status */}
      <section className="xl:col-span-6 studio-card p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">
              {isPublished ? "Live on YouTube" : "Stage 2 · Processed YouTube Verification"}
            </h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              {stageTwoUnlocked
                ? "YouTube finished processing. Inspect the uploaded version before releasing publicly."
                : "Public release stays locked until YouTube completes private processing."}
            </p>
          </div>
          <StatusBadge tone={isPublished ? "green" : stageTwoUnlocked ? "purple" : "yellow"} dot>
            {plain.label}
          </StatusBadge>
        </div>

        <div className="flex flex-col sm:flex-row gap-4 items-center sm:items-start">
          {prod.final_video_asset_id && (
            <div className="w-[148px] shrink-0 aspect-[9/16] rounded-[16px] overflow-hidden border-[4px] border-studio-borderStrong bg-black">
              <AuthorizedVideo
                assetId={prod.final_video_asset_id}
                className="w-full h-full object-contain bg-black"
              />
            </div>
          )}

          <div className="flex-1 min-w-0 w-full space-y-3">
            <div className="text-[15px] font-semibold text-studio-text">{ytTitle || prod.title}</div>
            <div className="studio-subcard divide-y divide-studio-border text-[12px]">
              <div className="px-3 py-2 flex justify-between gap-2">
                <span className="text-studio-muted">Visibility</span>
                <span className="text-studio-text font-medium capitalize">
                  {latestUpload?.privacy_status || "private"}
                </span>
              </div>
              <div className="px-3 py-2 flex justify-between gap-2">
                <span className="text-studio-muted">Processing</span>
                <span className="text-studio-text font-medium capitalize">
                  {latestUpload?.processing_status || "pending"}
                </span>
              </div>
              <div className="px-3 py-2 flex justify-between gap-2">
                <span className="text-studio-muted">Synthetic disclosure</span>
                <span className="text-studio-text font-medium">
                  {prod.contains_synthetic_media ? "Declared" : "Not declared"}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              {latestUpload?.youtube_url && (
                <a
                  href={latestUpload.youtube_url}
                  target="_blank"
                  rel="noreferrer"
                  className="studio-btn !py-1.5 !px-3 text-[12px]"
                >
                  <span>Watch on YouTube</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
              {latestUpload?.studio_url && (
                <a
                  href={latestUpload.studio_url}
                  target="_blank"
                  rel="noreferrer"
                  className="studio-btn !py-1.5 !px-3 text-[12px]"
                >
                  <span>YouTube Studio Checks</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
              {latestUpload && latestUpload.processing_status !== "succeeded" && (
                <Button
                  size="sm"
                  onClick={() => onPollProcessing(prod.id)}
                  icon={<RefreshCw className="h-3 w-3" />}
                >
                  Check Processing Status
                </Button>
              )}
            </div>

            {!stageTwoUnlocked && (
              <div className="rounded-[8px] border border-[#F0BD70]/25 bg-[#F0BD70]/10 px-3 py-2 text-[11px] text-studio-amber flex items-center gap-2">
                <Lock className="h-3.5 w-3.5 shrink-0" />
                <span>Release buttons unlock automatically once YouTube processing succeeds.</span>
              </div>
            )}

            {stageTwoUnlocked && !isPublished && (
              <Button
                variant="primary"
                loading={busy}
                onClick={() => onPublish(false)}
                icon={<Globe className="h-4 w-4" />}
              >
                Publish Publicly Now
              </Button>
            )}
          </div>
        </div>
      </section>

      {/* Right: Recommended Release Slots & Scheduling */}
      <section className="xl:col-span-6 studio-card p-5 space-y-4">
        <div>
          <h2 className="text-[16px] font-semibold text-studio-text">Schedule Drop Time</h2>
          <p className="text-[12px] text-studio-muted mt-0.5">
            Recommended windows based on channel history and peak viewer activity. Your local timezone:{" "}
            <strong className="text-studio-text">{localTz}</strong>.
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
                  onClick={() => onSelectSlot(idx, slot.datetime_local_input || "")}
                  className={`w-full text-left studio-subcard p-3 flex items-center justify-between gap-3 transition-colors ${
                    active
                      ? "border-studio-accent/60 bg-studio-elevated"
                      : "hover:border-studio-borderStrong"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="text-[13px] font-semibold text-studio-text">{slot.label}</div>
                    <div className="text-[11px] text-studio-muted mt-0.5">{slot.reason}</div>
                  </div>
                  <StatusBadge tone={idx === 0 ? "green" : "blue"}>Score {slot.score}</StatusBadge>
                </button>
              );
            })}
          </div>
        )}

        <div className="space-y-2 pt-2 border-t border-studio-border">
          <label className="block text-[11px] font-medium text-studio-subtle">
            Manual release date &amp; time ({localTz})
          </label>
          <div className="flex flex-col sm:flex-row gap-2.5">
            <input
              type="datetime-local"
              value={scheduledPublishAt}
              onChange={(e) => onScheduledChange(e.target.value)}
              aria-label="Scheduled drop date and time"
              className="studio-input flex-1"
            />
            <Button
              variant="primary"
              loading={busy}
              disabled={!stageTwoUnlocked || isPublished}
              onClick={() => onPublish(true)}
              icon={<CalendarClock className="h-4 w-4" />}
              className="shrink-0"
            >
              Schedule Drop Time
            </Button>
          </div>
        </div>
      </section>
    </div>
  );
}
