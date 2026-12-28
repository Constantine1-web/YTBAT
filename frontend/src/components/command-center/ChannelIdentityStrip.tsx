"use client";

import React from "react";
import Link from "next/link";
import { Box, RefreshCw, Youtube } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { Button } from "@/components/ui/Button";
import { formatRelativeTime } from "@/lib/status";
import type { ChannelProfile } from "@/lib/types";

interface ChannelIdentityStripProps {
  channel: ChannelProfile | null;
  youtubeConn: {
    connected?: boolean;
    channel_title?: string | null;
    updated_at?: string | null;
  } | null;
  scheduleCfg: {
    enabled?: boolean;
    target_script_buffer?: number;
    current_script_buffer?: number;
  } | null;
  busy?: boolean;
  onSwitchNiche: () => void;
  onToggleBuffer: () => void;
}

export function ChannelIdentityStrip({
  channel,
  youtubeConn,
  scheduleCfg,
  busy = false,
  onSwitchNiche,
  onToggleBuffer,
}: ChannelIdentityStripProps) {
  const connected = Boolean(youtubeConn?.connected || channel?.youtube_channel_id);
  const displayName = channel?.channel_name || youtubeConn?.channel_title || "Configure your channel";
  const handle = channel?.channel_handle || (connected ? youtubeConn?.channel_title : null);
  const targetBuf = scheduleCfg?.target_script_buffer ?? 2;
  const curBuf = scheduleCfg?.current_script_buffer ?? 0;
  const isVoxel = `${channel?.niche || ""} ${channel?.visual_style_guide || ""}`.toLowerCase().includes("voxel");

  return (
    <section className="studio-card p-4 sm:px-5 flex flex-wrap items-center justify-between gap-4 border-studio-borderStrong">
      <div className="flex items-center gap-3.5 min-w-0">
        <div className="h-11 w-11 rounded-[10px] bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-[16px] font-display font-bold text-studio-accent shrink-0">
          {displayName.slice(0, 1).toUpperCase()}
        </div>
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-[15px] font-display font-semibold text-studio-text truncate">{displayName}</h2>
            {handle && <span className="text-[12px] text-studio-subtle truncate">{handle}</span>}
            {isVoxel && (
              <StatusBadge tone="blue" dot>
                <Box className="h-3 w-3" />
                Voxel Animation
              </StatusBadge>
            )}
            {connected ? (
              <StatusBadge tone="green" dot>
                <Youtube className="h-3 w-3" />
                Connected
              </StatusBadge>
            ) : (
              <Link href="/review" className="hover:opacity-85 transition-opacity">
                <StatusBadge tone="yellow" dot>
                  Connect YouTube
                </StatusBadge>
              </Link>
            )}
            {channel?.niche && <StatusBadge tone="purple">{channel.niche}</StatusBadge>}
          </div>
          <p className="text-[12px] text-studio-muted">
            {youtubeConn?.updated_at
              ? `Last synced ${formatRelativeTime(youtubeConn.updated_at)}`
              : "Local studio ready"}
            {channel?.default_duration_target_sec
              ? ` · Target ~${channel.default_duration_target_sec}s`
              : ""}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" onClick={onSwitchNiche} icon={<RefreshCw className="h-3.5 w-3.5 text-studio-accent" />}>
          Switch Niche / Style
        </Button>

        {scheduleCfg && (
          <div className="flex items-center gap-3 rounded-[8px] border border-studio-border bg-studio-panel2 px-3 py-1.5">
            <div className="text-left leading-tight">
              <div className="text-[12px] font-medium text-studio-text">Hands-Free Buffer</div>
              <div className="text-[11px] text-studio-subtle">
                {scheduleCfg.enabled
                  ? `Keeps ${targetBuf} vetted scripts ready (${curBuf}/${targetBuf})`
                  : "Paused · Manual pitching"}
              </div>
            </div>
            <SwitchToggle
              checked={Boolean(scheduleCfg.enabled)}
              disabled={busy}
              ariaLabel="Toggle Hands-Free Buffer"
              onChange={onToggleBuffer}
            />
          </div>
        )}
      </div>
    </section>
  );
}
