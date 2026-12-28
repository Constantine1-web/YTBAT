"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  Clapperboard,
  ExternalLink,
  Eye,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { formatDurationShort, formatVerifiedCurrency, getPlainStatus } from "@/lib/status";
import type { InboxCard, SuggestedIdeaItem } from "@/lib/types";
import type { InboxTab } from "./AttentionInbox";

interface InboxDetailPanelProps {
  tab: InboxTab;
  selectedIdea: SuggestedIdeaItem | null;
  activeCard: InboxCard | null;
  channelNiche?: string | null;
  busy: boolean;
  onApproveScript: (fields: {
    title: string;
    hook: string;
    context: string;
    development: string;
    supporting_facts: string;
    conclusion: string;
  }) => void;
  onStartIdea: (ideaId: string) => void;
  onQuickUploadPrivate: (cardId: string) => void;
  onRetryOrDismiss: (cardId: string, action: "retry" | "cancel") => void;
}

export function InboxDetailPanel({
  tab,
  selectedIdea,
  activeCard,
  channelNiche,
  busy,
  onApproveScript,
  onStartIdea,
  onQuickUploadPrivate,
  onRetryOrDismiss,
}: InboxDetailPanelProps) {
  const [editTitle, setEditTitle] = useState("");
  const [editHook, setEditHook] = useState("");
  const [editContext, setEditContext] = useState("");
  const [editDevelopment, setEditDevelopment] = useState("");
  const [editFacts, setEditFacts] = useState("");
  const [editConclusion, setEditConclusion] = useState("");
  const [loadedId, setLoadedId] = useState<string | null>(null);
  const [showSafeZone, setShowSafeZone] = useState(false);

  // Lazy-fetch real visual-to-narration match summary for finished previews
  const [matchSummary, setMatchSummary] = useState<{
    avgScore: number | null;
    flaggedCount: number;
    fallbackCount: number;
    qaPassed: boolean | null;
    policyRisk: string | null;
  } | null>(null);

  useEffect(() => {
    if (!activeCard || activeCard.id === loadedId) return;
    setEditTitle(activeCard.proposed_youtube_title || activeCard.title || "");
    setEditHook(activeCard.script?.hook || "");
    setEditContext(activeCard.script?.context || "");
    setEditDevelopment(activeCard.script?.development || "");
    setEditFacts(activeCard.script?.supporting_facts || "");
    setEditConclusion(activeCard.script?.conclusion || "");
    setLoadedId(activeCard.id);
  }, [activeCard, loadedId]);

  useEffect(() => {
    if (!activeCard?.final_video_asset_id) {
      setMatchSummary(null);
      return;
    }
    let cancelled = false;
    apiRequest<Record<string, any>>(`/api/v1/productions/${activeCard.id}`)
      .then((d) => {
        if (cancelled) return;
        const scenes: Array<Record<string, any>> = d.storyboard?.scenes || [];
        const scores = scenes
          .map((s) => s.visual_alignment?.match_score)
          .filter((n): n is number => typeof n === "number");
        const flagged = scenes.filter(
          (s) => s.visual_alignment && s.visual_alignment.aligned === false
        ).length;
        const qa = d.quality_reports?.[0];
        setMatchSummary({
          avgScore: scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null,
          flaggedCount: flagged,
          fallbackCount: Number(d.media_summary?.counts?.degraded_fallback_card || 0),
          qaPassed: qa ? Boolean(qa.overall_passed) : null,
          policyRisk: qa?.compliance_checks?.policy_risk?.overall_risk || null,
        });
      })
      .catch(() => {
        if (!cancelled) setMatchSummary(null);
      });
    return () => {
      cancelled = true;
    };
  }, [activeCard?.id, activeCard?.final_video_asset_id]);

  // Topic Idea detail view
  if (tab === "ideas" && selectedIdea) {
    return (
      <section className="studio-card flex flex-col overflow-hidden min-h-[540px]">
        <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <StatusBadge tone="blue">Topic Idea</StatusBadge>
            <h2 className="text-[18px] font-semibold text-studio-text pt-1">{selectedIdea.title}</h2>
            <p className="text-[13px] text-studio-muted">{selectedIdea.topic}</p>
          </div>
          {selectedIdea.audience_interest_score != null && (
            <StatusBadge tone="green">{Math.round(selectedIdea.audience_interest_score)}% channel fit</StatusBadge>
          )}
        </div>

        <div className="p-5 space-y-4 flex-1">
          {selectedIdea.editorial_angle && (
            <div className="studio-subcard p-4 space-y-1">
              <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
                Recommended editorial angle
              </div>
              <p className="text-[13px] text-studio-text leading-relaxed">{selectedIdea.editorial_angle}</p>
            </div>
          )}
          <div className="studio-subcard p-4 space-y-1.5">
            <div className="text-[13px] font-semibold text-studio-text">What happens next</div>
            <p className="text-[12px] text-studio-muted leading-relaxed">
              Starting this topic gathers credible research sources, verifies originality against past uploads, drafts a spoken script, and pauses right here in Scripts to Approve.
            </p>
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-studio-border bg-studio-panel2/50 flex flex-wrap items-center justify-between gap-3">
          <Link href="/planner" className="studio-btn-quiet">
            Explore all topics
          </Link>
          <Button
            variant="primary"
            loading={busy}
            onClick={() => onStartIdea(selectedIdea.id)}
            icon={<Sparkles className="h-4 w-4" />}
          >
            Draft Script &amp; Sources
          </Button>
        </div>
      </section>
    );
  }

  if (!activeCard) {
    return (
      <section className="studio-card min-h-[540px] flex items-center justify-center p-8">
        <EmptyState
          icon={<Clapperboard className="h-5 w-5" />}
          title="Select an item to review"
          description="Pick a script, finished Short, or active job from the Attention Inbox — or click Pitch Next Short above to start something new."
        />
      </section>
    );
  }

  const plain = getPlainStatus(activeCard.state, {
    pausedReason: activeCard.paused_reason,
    isScriptTab:
      tab === "scripts" ||
      (activeCard.has_script && activeCard.state === "AWAITING_OWNER_ACTION"),
  });

  const isScriptReady =
    activeCard.has_script &&
    (activeCard.state === "AWAITING_OWNER_ACTION" ||
      activeCard.state === "SCRIPT_DEVELOPMENT");

  const isFinishedPreview =
    Boolean(activeCard.final_video_asset_id) &&
    (activeCard.state === "AWAITING_PRODUCTION_APPROVAL" ||
      activeCard.state === "AWAITING_PUBLICATION_APPROVAL" ||
      activeCard.state === "UPLOADED_AS_PRIVATE" ||
      activeCard.state === "SCHEDULED" ||
      activeCard.state === "PUBLISHED");

  const canRetry =
    activeCard.state === "FAILED" ||
    activeCard.state === "PAUSED" ||
    activeCard.state === "BUDGET_EXCEEDED" ||
    (activeCard.state === "AWAITING_OWNER_ACTION" && !activeCard.has_script);

  const canDismiss = activeCard.state !== "PUBLISHED" && activeCard.state !== "CANCELLED";

  // SCRIPT APPROVAL VIEW
  if (isScriptReady) {
    return (
      <section className="studio-card flex flex-col overflow-hidden min-h-[540px]">
        <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 min-w-0">
            <StatusBadge tone={plain.tone} dot>
              {plain.label}
            </StatusBadge>
            <h2 className="text-[18px] font-semibold text-studio-text pt-1 truncate">{activeCard.title}</h2>
            <p className="text-[12px] text-studio-muted">
              Est. {formatDurationShort(activeCard.script?.estimated_duration_sec ?? 52)}
              {channelNiche ? ` · ${channelNiche}` : ""} · {activeCard.sources.length} sources attached
            </p>
          </div>
          <Link href={`/studio/${activeCard.id}`} className="studio-btn !py-1.5 !px-3 text-[12px] shrink-0">
            <Clapperboard className="h-3.5 w-3.5" />
            <span>Open in Editor</span>
          </Link>
        </div>

        <div className="p-5 space-y-3.5 flex-1 overflow-y-auto max-h-[580px]">
          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
              Editable title
            </label>
            <input
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              className="studio-input font-medium"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
              Opening hook · first 3 seconds
            </label>
            <textarea
              rows={2}
              value={editHook}
              onChange={(e) => setEditHook(e.target.value)}
              className="studio-input resize-y"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                Context
              </label>
              <textarea
                rows={3}
                value={editContext}
                onChange={(e) => setEditContext(e.target.value)}
                className="studio-input resize-y"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
                Script body
              </label>
              <textarea
                rows={3}
                value={editDevelopment}
                onChange={(e) => setEditDevelopment(e.target.value)}
                className="studio-input resize-y"
              />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
              Facts &amp; sources checked ({activeCard.sources.length})
            </label>
            <div className="studio-subcard p-3 space-y-2">
              <textarea
                rows={2}
                value={editFacts}
                onChange={(e) => setEditFacts(e.target.value)}
                className="studio-input text-[12px]"
              />
              {activeCard.sources.length === 0 ? (
                <p className="text-[12px] text-studio-subtle">No external source URLs saved for this draft.</p>
              ) : (
                <div className="space-y-1.5 pt-1">
                  {activeCard.sources.map((src) => (
                    <div key={src.id} className="flex items-center justify-between gap-2 text-[12px]">
                      <span className="flex items-center gap-2 text-studio-text min-w-0">
                        <Check className="h-3.5 w-3.5 text-studio-emerald shrink-0" />
                        <span className="truncate">{src.title}</span>
                      </span>
                      {src.url && (
                        <a
                          href={src.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[11px] text-studio-accent hover:underline shrink-0 inline-flex items-center gap-1"
                        >
                          Source
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle mb-1.5">
              Conclusion
            </label>
            <textarea
              rows={2}
              value={editConclusion}
              onChange={(e) => setEditConclusion(e.target.value)}
              className="studio-input resize-y"
            />
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-studio-border bg-studio-panel2/50 flex flex-wrap items-center justify-between gap-3">
          <span className="inline-flex items-center gap-1.5 text-[12px] text-studio-muted">
            <ShieldCheck className="h-4 w-4 text-studio-emerald" />
            <span>
              {activeCard.originality_score != null
                ? `Originality ${Math.round(activeCard.originality_score)}/100`
                : "Ready for editorial review"}
            </span>
          </span>
          <Button
            variant="primary"
            loading={busy}
            onClick={() =>
              onApproveScript({
                title: editTitle,
                hook: editHook,
                context: editContext,
                development: editDevelopment,
                supporting_facts: editFacts,
                conclusion: editConclusion,
              })
            }
            icon={<Sparkles className="h-4 w-4" />}
          >
            Approve Script &amp; Auto-Produce
          </Button>
        </div>
      </section>
    );
  }

  // FINISHED SHORT PREVIEW
  if (isFinishedPreview && activeCard.final_video_asset_id) {
    const costVal = activeCard.actual_cost_usd ?? activeCard.estimated_cost_usd;
    return (
      <section className="studio-card flex flex-col overflow-hidden min-h-[540px]">
        <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 min-w-0">
            <StatusBadge tone={plain.tone} dot>
              {plain.label}
            </StatusBadge>
            <h2 className="text-[18px] font-semibold text-studio-text pt-1 truncate">{activeCard.title}</h2>
            <p className="text-[12px] text-studio-muted">
              9:16 Short · {formatDurationShort(activeCard.actual_duration_sec)} · Ready for supervised review
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              onClick={() => setShowSafeZone((v) => !v)}
              icon={<Eye className="h-3.5 w-3.5" />}
            >
              {showSafeZone ? "Hide Safe Zone" : "Safe Zone"}
            </Button>
            <Link href={`/studio/${activeCard.id}`} className="studio-btn !py-1.5 !px-3 text-[12px]">
              <Clapperboard className="h-3.5 w-3.5" />
              <span>Open in Editor</span>
            </Link>
          </div>
        </div>

        <div className="p-5 flex-1 flex flex-col lg:flex-row items-center lg:items-start gap-6">
          <div className="relative w-[224px] shrink-0 aspect-[9/16] rounded-[18px] overflow-hidden border-[4px] border-studio-borderStrong bg-black">
            <AuthorizedVideo
              assetId={activeCard.final_video_asset_id}
              className="w-full h-full object-contain bg-black"
            />
            {showSafeZone && (
              <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-2.5 text-[9px] font-medium text-white/80">
                <div className="rounded bg-black/60 px-2 py-0.5 self-center border border-white/15">
                  Shorts top safe area
                </div>
                <div className="space-y-1">
                  <div className="ml-auto w-8 text-center rounded bg-black/60 py-1 border border-white/15">
                    UI
                  </div>
                  <div className="rounded bg-[#F17E8F]/20 border border-dashed border-[#F17E8F]/70 px-2 py-1 text-center text-[#F17E8F]">
                    Channel &amp; caption overlay zone
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="flex-1 min-w-0 w-full space-y-4">
            <div className="space-y-1">
              <StatusBadge tone={matchSummary?.qaPassed === false ? "yellow" : "green"} dot>
                {matchSummary?.qaPassed === false ? "Review warnings below" : "Quality & policy check ready"}
              </StatusBadge>
              <p className="text-[13px] text-studio-muted pt-1 leading-relaxed">
                Preview the cut, check visual-to-narration match and safe zones, then send it through Stage 1 private upload.
              </p>
            </div>

            <div className="studio-subcard divide-y divide-studio-border text-[12px]">
              <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Visual-to-narration match</span>
                <span
                  className={`font-medium ${
                    matchSummary?.avgScore == null
                      ? "text-studio-subtle"
                      : matchSummary.avgScore >= 75
                        ? "text-studio-emerald"
                        : "text-studio-amber"
                  }`}
                >
                  {matchSummary?.avgScore != null
                    ? `${matchSummary.avgScore}% avg${matchSummary.flaggedCount ? ` · ${matchSummary.flaggedCount} flagged` : ""}`
                    : "Not scored"}
                </span>
              </div>
              <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Policy safety</span>
                <span className="font-medium text-studio-text capitalize">
                  {matchSummary?.policyRisk || "Pending check"}
                </span>
              </div>
              <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Originality score</span>
                <span className="font-medium text-studio-emerald">
                  {activeCard.originality_score != null ? `${Math.round(activeCard.originality_score)}/100` : "—"}
                </span>
              </div>
              <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Music &amp; assets</span>
                <span className="font-medium text-studio-text">
                  {activeCard.music_asset_id ? "Licensed track linked" : "No music linked"}
                </span>
              </div>
              <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                <span className="text-studio-muted">Production cost</span>
                <span className="font-medium text-studio-emerald">
                  {formatVerifiedCurrency(costVal, costVal != null)}
                </span>
              </div>
            </div>

            {matchSummary && matchSummary.fallbackCount > 0 && (
              <div className="rounded-[8px] border border-[#F0BD70]/30 bg-[#F0BD70]/10 p-3 text-[12px] text-studio-amber flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  {matchSummary.fallbackCount} scene(s) used editorial title cards instead of video/photo visuals.{" "}
                  <Link href={`/studio/${activeCard.id}`} className="underline text-studio-text">
                    Swap in Editor
                  </Link>
                </span>
              </div>
            )}
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-studio-border bg-studio-panel2/50 flex flex-wrap items-center justify-between gap-3">
          <span className="text-[12px] text-studio-muted">
            Public release always requires a separate Stage 2 approval.
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/review" className="studio-btn text-[12px]">
              Review &amp; Send to YouTube
            </Link>
            {activeCard.state === "AWAITING_PRODUCTION_APPROVAL" && (
              <Button
                variant="primary"
                loading={busy}
                onClick={() => onQuickUploadPrivate(activeCard.id)}
                icon={<UploadCloud className="h-4 w-4" />}
              >
                Approve &amp; Upload Privately
              </Button>
            )}
            {activeCard.published_url && (
              <a
                href={activeCard.published_url}
                target="_blank"
                rel="noreferrer"
                className="studio-btn-primary text-[12px]"
              >
                <span>Watch on YouTube</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        </div>
      </section>
    );
  }

  // IN PROGRESS / ATTENTION NEEDED
  return (
    <section className="studio-card flex flex-col overflow-hidden min-h-[540px]">
      <div className="p-5 border-b border-studio-border flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <StatusBadge tone={plain.tone} dot>
            {plain.label}
          </StatusBadge>
          <h2 className="text-[18px] font-semibold text-studio-text pt-1 truncate">{activeCard.title}</h2>
          <p className="text-[12px] text-studio-muted">{activeCard.working_topic}</p>
        </div>
        <Link href={`/studio/${activeCard.id}`} className="studio-btn !py-1.5 !px-3 text-[12px]">
          <Clapperboard className="h-3.5 w-3.5" />
          <span>Open in Editor</span>
        </Link>
      </div>

      <div className="p-5 space-y-4 flex-1">
        <div className="studio-subcard p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-semibold text-studio-text">Current step</span>
            <span className="text-[12px] text-studio-accent font-medium">{plain.progressPct}%</span>
          </div>
          <div className="h-1.5 w-full rounded-full bg-studio-elevated overflow-hidden">
            <div
              className="h-full rounded-full bg-studio-accent transition-all duration-500"
              style={{ width: `${plain.progressPct}%` }}
            />
          </div>
          <p className="text-[12px] text-studio-muted">{plain.hint}</p>

          <div className="divide-y divide-studio-border text-[12px] pt-1">
            {[
              { label: "Researching facts & writing script", done: activeCard.has_script },
              { label: "Planning storyboard & finding visuals", done: activeCard.has_storyboard },
              { label: "Preparing narration, music & captions", done: Boolean(activeCard.final_video_asset_id) },
              { label: "Rendering video & running quality checks", done: Boolean(activeCard.final_video_asset_id) },
            ].map((row) => (
              <div key={row.label} className="py-2 flex items-center justify-between gap-2">
                <span className="text-studio-muted">{row.label}</span>
                <span className={row.done ? "text-studio-emerald font-medium" : "text-studio-subtle"}>
                  {row.done ? (
                    <span className="inline-flex items-center gap-1">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Done
                    </span>
                  ) : (
                    "Pending"
                  )}
                </span>
              </div>
            ))}
          </div>
        </div>

        {canRetry && (
          <div className="rounded-[10px] border border-[#F0BD70]/30 bg-[#F0BD70]/10 p-4 space-y-2">
            <div className="flex items-center gap-2 text-[13px] font-semibold text-studio-amber">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>Paused for your attention</span>
            </div>
            <p className="text-[12px] text-studio-muted leading-relaxed">
              Retry this step right here or open Production Studio to inspect individual scenes and inputs.
            </p>
            {(activeCard.last_error || activeCard.paused_reason) && (
              <details className="pt-1">
                <summary className="cursor-pointer inline-flex items-center gap-1 text-[11px] text-studio-amber hover:text-studio-text">
                  <ChevronDown className="h-3 w-3" />
                  <span>Technical details</span>
                </summary>
                <pre className="mt-2 rounded-[8px] bg-studio-bg border border-studio-border p-2.5 text-[11px] font-mono text-studio-muted whitespace-pre-wrap break-words">
                  {activeCard.last_error || activeCard.paused_reason}
                </pre>
              </details>
            )}
          </div>
        )}
      </div>

      <div className="px-5 py-3.5 border-t border-studio-border bg-studio-panel2/50 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {canRetry && (
            <Button
              size="sm"
              loading={busy}
              onClick={() => onRetryOrDismiss(activeCard.id, "retry")}
              icon={<RotateCcw className="h-3.5 w-3.5" />}
            >
              Retry
            </Button>
          )}
          {canDismiss && (
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => onRetryOrDismiss(activeCard.id, "cancel")}
            >
              Dismiss
            </Button>
          )}
        </div>
        <Link href={`/studio/${activeCard.id}`} className="studio-btn-primary text-[12px]">
          <Clapperboard className="h-3.5 w-3.5" />
          <span>Open Production Studio</span>
        </Link>
      </div>
    </section>
  );
}
