"use client";

import React from "react";
import { Bookmark, BookmarkCheck, Clapperboard, Play, XCircle } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Button } from "@/components/ui/Button";
import { getIdeaSourcePlain } from "@/lib/status";
import type { ContentIdea } from "@/lib/types";

interface IdeaCardProps {
  idea: ContentIdea;
  saved: boolean;
  busy: boolean;
  onStart: (ideaId: string, autopilot: boolean) => void;
  onToggleSave: (ideaId: string) => void;
  onDismiss: (ideaId: string) => void;
}

export function IdeaCard({
  idea,
  saved,
  busy,
  onStart,
  onToggleSave,
  onDismiss,
}: IdeaCardProps) {
  const sourceMeta = getIdeaSourcePlain(idea.source_type);
  const brief = (idea.brief || {}) as Record<string, unknown>;
  const suggestedHook =
    (typeof brief.escalation_hook === "string" && brief.escalation_hook) ||
    (typeof brief.suggested_hook === "string" && brief.suggested_hook) ||
    idea.editorial_angle ||
    null;
  const isDismissed = idea.status === "rejected";
  const isActiveProd = idea.status === "in_production" || idea.status === "produced";

  return (
    <article className="studio-card flex flex-col justify-between overflow-hidden hover:border-studio-borderStrong transition-colors">
      <div className="p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <StatusBadge tone={sourceMeta.tone}>{sourceMeta.label}</StatusBadge>
            {isActiveProd && <StatusBadge tone="purple">In Production</StatusBadge>}
          </div>
          {idea.audience_interest_score != null && (
            <StatusBadge tone="green">{Math.round(idea.audience_interest_score)}% fit</StatusBadge>
          )}
        </div>

        <div className="space-y-1.5">
          <h3 className="text-[15px] font-semibold text-studio-text leading-snug">{idea.title}</h3>
          <p className="text-[12px] text-studio-muted leading-relaxed line-clamp-3">{idea.topic}</p>
        </div>

        {suggestedHook && (
          <div className="rounded-[8px] border border-studio-border bg-studio-panel2 px-3 py-2 space-y-0.5">
            <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
              Suggested angle &amp; hook
            </div>
            <p className="text-[12px] text-studio-text/90 line-clamp-2">{suggestedHook}</p>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 text-[11px] text-studio-subtle">
          {idea.originality_score != null && (
            <span>Originality: {Math.round(idea.originality_score)}/100</span>
          )}
          {typeof brief.source_video_title === "string" && (
            <span className="truncate max-w-full">From &ldquo;{brief.source_video_title}&rdquo;</span>
          )}
        </div>
      </div>

      <div className="px-4 py-3 border-t border-studio-border bg-studio-panel2/40 flex flex-wrap items-center justify-between gap-2">
        {!isDismissed ? (
          <>
            <div className="flex items-center gap-1.5">
              <Button
                variant="primary"
                size="sm"
                disabled={busy}
                onClick={() => onStart(idea.id, true)}
                icon={<Play className="h-3 w-3" />}
              >
                Start Production
              </Button>
              <button
                type="button"
                disabled={busy}
                onClick={() => onStart(idea.id, false)}
                title="Open manually in Production Studio"
                aria-label={`Open ${idea.title} in Production Studio`}
                className="studio-btn-quiet !p-1.5"
              >
                <Clapperboard className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => onToggleSave(idea.id)}
                aria-label={saved ? `Remove ${idea.title} from saved ideas` : `Save ${idea.title}`}
                title={saved ? "Saved" : "Save Idea"}
                className={`p-1.5 rounded-[6px] transition-colors ${
                  saved
                    ? "text-studio-accent bg-[#9B83FF]/12"
                    : "text-studio-subtle hover:text-studio-text hover:bg-studio-elevated"
                }`}
              >
                {saved ? <BookmarkCheck className="h-4 w-4" /> : <Bookmark className="h-4 w-4" />}
              </button>
              <button
                type="button"
                onClick={() => onDismiss(idea.id)}
                aria-label={`Dismiss ${idea.title}`}
                title="Dismiss"
                className="p-1.5 rounded-[6px] text-studio-subtle hover:text-studio-danger hover:bg-studio-elevated transition-colors"
              >
                <XCircle className="h-4 w-4" />
              </button>
            </div>
          </>
        ) : (
          <span className="text-[11px] text-studio-subtle">
            Dismissed{idea.rejection_reason ? ` · ${idea.rejection_reason}` : ""}
          </span>
        )}
      </div>
    </article>
  );
}
