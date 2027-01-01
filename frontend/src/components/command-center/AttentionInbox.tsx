"use client";

import React from "react";
import Link from "next/link";
import { Film, FileText, Lightbulb, RefreshCw } from "lucide-react";
import { AuthorizedImage } from "@/components/media/AuthorizedMedia";
import { SearchInput } from "@/components/ui/SearchInput";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { InboxSkeleton } from "@/components/ui/Skeleton";
import {
  formatDurationShort,
  formatRelativeTime,
  getIdeaSourcePlain,
  getPlainStatus,
} from "@/lib/status";
import type { InboxCard, SuggestedIdeaItem } from "@/lib/types";

export type InboxTab = "finished" | "scripts" | "progress" | "ideas";

interface AttentionInboxProps {
  tab: InboxTab;
  onTabChange: (tab: InboxTab) => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  scriptsCount: number;
  finishedCount: number;
  progressCount: number;
  ideasCount: number;
  visibleCards: InboxCard[];
  visibleIdeas: SuggestedIdeaItem[];
  selectedCardId: string | null;
  selectedIdeaId: string | null;
  onSelectCard: (id: string) => void;
  onSelectIdea: (id: string) => void;
  onRefresh: () => void;
  loading?: boolean;
}

export function AttentionInbox({
  tab,
  onTabChange,
  searchQuery,
  onSearchChange,
  scriptsCount,
  finishedCount,
  progressCount,
  ideasCount,
  visibleCards,
  visibleIdeas,
  selectedCardId,
  selectedIdeaId,
  onSelectCard,
  onSelectIdea,
  onRefresh,
  loading = false,
}: AttentionInboxProps) {
  const tabs: Array<{ id: InboxTab; label: string; count: number }> = [
    { id: "finished", label: "Ready to Review", count: finishedCount },
    { id: "scripts", label: "Scripts", count: scriptsCount },
    { id: "progress", label: "In Progress", count: progressCount },
    { id: "ideas", label: "Topic Ideas", count: ideasCount },
  ];

  return (
    <section className="studio-card flex flex-col overflow-hidden">
      <div className="p-4 border-b border-studio-border space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-semibold text-studio-text">Needs Your Attention</h2>
            <p className="text-[12px] text-studio-subtle mt-0.5">
              Preview finished cuts, approve scripts, or jump into active edits.
            </p>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            aria-label="Refresh attention inbox"
            className="studio-btn-quiet !py-1 !px-2 text-[11px]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Attention queue filters">
          {tabs.map((t) => {
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onTabChange(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-[8px] border px-2.5 py-1.5 text-[12px] font-medium transition-colors ${
                  active
                    ? "bg-[#7C6AE6]/18 border-[#7C6AE6]/45 text-studio-text"
                    : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-studio-text"
                }`}
              >
                <span>{t.label}</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold leading-none tabular-nums ${
                    active ? "bg-[#7C6AE6] text-white" : "bg-studio-elevated text-studio-subtle"
                  }`}
                >
                  {t.count}
                </span>
              </button>
            );
          })}
        </div>

        <SearchInput
          value={searchQuery}
          onChange={onSearchChange}
          placeholder="Filter queue..."
          ariaLabel="Filter attention inbox"
          compact
        />
      </div>

      <div className="p-3 space-y-2 max-h-[540px] overflow-y-auto">
        {loading ? (
          <InboxSkeleton />
        ) : tab === "ideas" ? (
          visibleIdeas.length === 0 ? (
            <EmptyState
              compact
              icon={<Lightbulb className="h-5 w-5" />}
              title="No topic ideas queued"
              description="Use the auto-create bar above or discover niche ideas in Editorial."
              action={
                <Link href="/planner" className="studio-btn text-[12px]">
                  Open Editorial
                </Link>
              }
            />
          ) : (
            visibleIdeas.map((idea) => {
              const sourceMeta = getIdeaSourcePlain(idea.source_type);
              const active = selectedIdeaId === idea.id;
              return (
                <button
                  key={idea.id}
                  type="button"
                  onClick={() => onSelectIdea(idea.id)}
                  className={`w-full text-left rounded-[9px] border p-3 flex items-start gap-3 transition-colors ${
                    active
                      ? "bg-studio-elevated border-[#7C6AE6]/60"
                      : "bg-studio-panel2/60 border-studio-border hover:border-studio-borderStrong"
                  }`}
                >
                  <div className="h-14 w-9 rounded-[6px] bg-studio-bg border border-studio-border shrink-0 flex items-center justify-center text-[#B6AAFF]">
                    <Lightbulb className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <StatusBadge tone={sourceMeta.tone}>{sourceMeta.label}</StatusBadge>
                      {idea.audience_interest_score != null && (
                        <span className="text-[11px] font-medium text-studio-emerald tabular-nums">
                          {Math.round(idea.audience_interest_score)}% fit
                        </span>
                      )}
                    </div>
                    <div className="text-[13px] font-semibold text-studio-text truncate">{idea.title}</div>
                    <p className="text-[12px] text-studio-muted line-clamp-2">
                      {idea.editorial_angle || idea.topic}
                    </p>
                  </div>
                </button>
              );
            })
          )
        ) : visibleCards.length === 0 ? (
          <EmptyState
            compact
            icon={tab === "finished" ? <Film className="h-5 w-5" /> : <FileText className="h-5 w-5" />}
            title="Nothing waiting here"
            description="Create a new video above and it will land right here for quick review."
          />
        ) : (
          visibleCards.map((card) => {
            const plain = getPlainStatus(card.state, {
              pausedReason: card.paused_reason,
              isScriptTab: tab === "scripts",
            });
            const active = selectedCardId === card.id;
            const estSec = card.actual_duration_sec || card.script?.estimated_duration_sec;
            const isWide = card.output_format === "longform_16x9";
            return (
              <button
                key={card.id}
                type="button"
                onClick={() => onSelectCard(card.id)}
                className={`w-full text-left rounded-[9px] border p-3 flex items-start gap-3 transition-colors ${
                  active
                    ? "bg-studio-elevated border-[#7C6AE6]/60"
                    : "bg-studio-panel2/60 border-studio-border hover:border-studio-borderStrong"
                }`}
              >
                <div
                  className={`rounded-[6px] overflow-hidden border border-studio-border bg-studio-bg shrink-0 flex items-center justify-center ${
                    isWide ? "h-12 w-20" : "h-16 w-10"
                  }`}
                >
                  {card.thumbnail_asset_id ? (
                    <AuthorizedImage
                      assetId={card.thumbnail_asset_id}
                      alt={card.title}
                      className="w-full h-full object-cover"
                    />
                  ) : card.final_video_asset_id ? (
                    <Film className="h-4 w-4 text-studio-emerald" />
                  ) : (
                    <FileText className="h-4 w-4 text-[#B6AAFF]" />
                  )}
                </div>

                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <StatusBadge tone={plain.tone} dot={tab === "progress"} pulse={tab === "progress"}>
                        {plain.label}
                      </StatusBadge>
                      <span className="text-[10px] font-mono text-studio-subtle px-1.5 py-0.5 rounded bg-studio-bg border border-studio-border">
                        {isWide ? "16:9" : "9:16"}
                      </span>
                    </div>
                    <span className="text-[11px] text-studio-subtle shrink-0">
                      {formatRelativeTime(card.updated_at)}
                    </span>
                  </div>
                  <div className="text-[13px] font-semibold text-studio-text truncate">{card.title}</div>
                  <p className="text-[12px] text-studio-muted line-clamp-1">{card.working_topic}</p>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-studio-subtle">
                    <span className="text-studio-sky">
                      {card.sources.length} {card.sources.length === 1 ? "source" : "sources"}
                    </span>
                    {estSec ? <span>· {formatDurationShort(estSec)}</span> : null}
                    {card.originality_score != null ? (
                      <span className="text-studio-emerald">
                        · {Math.round(card.originality_score)}/100 orig.
                      </span>
                    ) : null}
                  </div>
                </div>
              </button>
            );
          })
        )}
      </div>
    </section>
  );
}
