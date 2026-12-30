"use client";

import React from "react";
import { Sparkles, Youtube } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface YouTubeConnectionBarProps {
  conn: Record<string, any> | null;
  analysis: Record<string, any> | null;
  analyzing: boolean;
  applyingNiche: boolean;
  onConnect: () => void;
  onAnalyze: () => void;
  onApplyNiche: (preset: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => void;
}

export function YouTubeConnectionBar({
  conn,
  analysis,
  analyzing,
  applyingNiche,
  onConnect,
  onAnalyze,
  onApplyNiche,
}: YouTubeConnectionBarProps) {
  if (!conn?.connected) {
    return (
      <section className="studio-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="h-9 w-9 rounded-[8px] bg-[#F17E8F]/12 border border-[#F17E8F]/25 flex items-center justify-center text-studio-danger shrink-0">
            <Youtube className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="text-[13px] font-semibold text-studio-text">Connect your YouTube channel</div>
            <p className="text-[12px] text-studio-muted">
              Authorize official YouTube Data API access to upload privately, monitor processing, and schedule releases.
            </p>
          </div>
        </div>
        <Button variant="primary" size="sm" onClick={onConnect} icon={<Youtube className="h-3.5 w-3.5" />}>
          Connect YouTube Channel
        </Button>
      </section>
    );
  }

  if (conn.needs_reauth) {
    return (
      <section className="studio-card p-4 border-[#F0BD70]/40 bg-[#F0BD70]/10 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="h-9 w-9 rounded-[8px] bg-[#F0BD70]/15 border border-[#F0BD70]/30 flex items-center justify-center text-[#F0BD70] shrink-0">
            <Youtube className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="text-[13px] font-semibold text-studio-text">
              Reconnect YouTube ({conn.channel_title || conn.channel_id})
            </div>
            <p className="text-[12px] text-studio-muted">
              {conn.auth_error ||
                "Your Google OAuth refresh token expired (7-day Testing mode limit). Reconnect in one click before uploading."}
            </p>
          </div>
        </div>
        <Button variant="primary" size="sm" onClick={onConnect} icon={<Youtube className="h-3.5 w-3.5" />}>
          Reconnect YouTube
        </Button>
      </section>
    );
  }

  return (
    <section className="studio-card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 min-w-0">
          <StatusBadge tone="green" dot>
            YouTube Connected
          </StatusBadge>
          <span className="text-[13px] font-semibold text-studio-text truncate">
            {conn.channel_title || conn.channel_id}
          </span>
        </div>
        <Button
          size="sm"
          loading={analyzing}
          onClick={onAnalyze}
          icon={<Sparkles className="h-3.5 w-3.5 text-studio-accent" />}
        >
          Analyze Channel Niche
        </Button>
      </div>

      {analysis?.detected_niche && (
        <div className="studio-subcard p-3 flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[11px] font-medium text-studio-accent">
              Detected niche ({analysis.analyzed_video_count ?? 0} recent uploads scanned)
            </div>
            <div className="text-[13px] font-semibold text-studio-text">{analysis.detected_niche}</div>
            {analysis.channel_summary && (
              <p className="text-[11px] text-studio-muted mt-0.5 line-clamp-2">{analysis.channel_summary}</p>
            )}
          </div>
          <Button
            variant="primary"
            size="sm"
            loading={applyingNiche}
            onClick={() =>
              onApplyNiche({
                niche: analysis.detected_niche,
                target_audience: analysis.target_audience,
                editorial_direction: analysis.editorial_direction,
                brand_voice_tone: analysis.brand_voice_tone,
              })
            }
          >
            Apply Niche
          </Button>
        </div>
      )}
    </section>
  );
}
