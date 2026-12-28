"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronDown, Clapperboard, Film, FolderOpen, RefreshCw, RotateCcw, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage } from "@/components/media/AuthorizedMedia";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { SearchInput } from "@/components/ui/SearchInput";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { CardSkeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import { formatDurationShort, formatRelativeTime, getPlainStatus } from "@/lib/status";
import type { Production } from "@/lib/types";

type StudioFilter = "all" | "ready" | "running" | "attention";

export default function ProductionStudioIndexPage() {
  const { showToast } = useToast();
  const [productions, setProductions] = useState<Production[]>([]);
  const [jobs, setJobs] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<StudioFilter>("all");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<Production[]>("/api/v1/productions")
      .then((rows) => {
        setProductions(rows);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load productions."))
      .finally(() => setLoading(false));
    apiRequest<Array<Record<string, unknown>>>("/api/v1/jobs").then(setJobs).catch(() => null);
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, []);

  const handleRetry = async (id: string) => {
    try {
      await apiRequest(`/api/v1/productions/${id}/retry`, { method: "POST" });
      showToast("Retry started for this Short.", "success");
      load();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Retry failed.", "error");
    }
  };

  const handleCancel = async (id: string) => {
    try {
      await apiRequest(`/api/v1/productions/${id}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Archived from Production Studio" }),
      });
      showToast("Short archived.");
      load();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not archive Short.", "error");
    }
  };

  const visibleProductions = productions.filter((p) => {
    if (p.state === "CANCELLED") return false;
    if (
      filter === "ready" &&
      !["AWAITING_PRODUCTION_APPROVAL", "AWAITING_PUBLICATION_APPROVAL", "SCHEDULED", "PUBLISHED"].includes(p.state)
    ) {
      return false;
    }
    if (
      filter === "running" &&
      ![
        "IDEA_CREATED",
        "RESEARCHING",
        "EDITORIAL_EVALUATION",
        "SCRIPT_DEVELOPMENT",
        "STORYBOARD_GENERATION",
        "MEDIA_GENERATION",
        "AUDIO_PRODUCTION",
        "VIDEO_EDITING",
        "QUALITY_ASSURANCE",
        "YOUTUBE_PROCESSING",
      ].includes(p.state)
    ) {
      return false;
    }
    if (
      filter === "attention" &&
      !["AWAITING_OWNER_ACTION", "FAILED", "PAUSED", "BUDGET_EXCEEDED"].includes(p.state)
    ) {
      return false;
    }
    const q = search.trim().toLowerCase();
    if (q && !`${p.title} ${p.working_topic}`.toLowerCase().includes(q)) return false;
    return true;
  });

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Production Studio"
        title="Edit & refine your Shorts"
        subtitle="Open any project to inspect scenes, compare visual match scores, adjust captions, tune audio, and render the final 9:16 cut."
        actions={
          <>
            <Link href="/library" className="studio-btn text-[12px]">
              <FolderOpen className="h-3.5 w-3.5" />
              <span>Media Vault</span>
            </Link>
            <Button size="sm" onClick={load} icon={<RefreshCw className="h-3.5 w-3.5" />}>
              Refresh
            </Button>
            <Link href="/?pitch=1" className="studio-btn-primary text-[12px]">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Create New Short</span>
            </Link>
          </>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} onDismiss={() => setError(null)} />}

      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Studio project filters">
            {(
              [
                { id: "all", label: "All Shorts" },
                { id: "ready", label: "Ready / Live" },
                { id: "running", label: "Producing" },
                { id: "attention", label: "Attention Needed" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={filter === tab.id}
                onClick={() => setFilter(tab.id)}
                className={`rounded-[8px] border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  filter === tab.id
                    ? "bg-[#9B83FF]/14 border-[#9B83FF]/40 text-studio-text"
                    : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-studio-text"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search Shorts..."
            ariaLabel="Search studio projects"
            compact
            className="w-full sm:w-64"
          />
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <CardSkeleton lines={3} />
            <CardSkeleton lines={3} />
            <CardSkeleton lines={3} />
          </div>
        ) : visibleProductions.length === 0 ? (
          <EmptyState
            icon={<Clapperboard className="h-5 w-5" />}
            title="No Shorts match this view"
            description="Create a new Short from Overview to start building scenes, voiceover, and captions."
            action={
              <Link href="/?pitch=1" className="studio-btn-primary text-[12px]">
                <Sparkles className="h-3.5 w-3.5" />
                <span>Create New Short</span>
              </Link>
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {visibleProductions.map((p) => {
              const plain = getPlainStatus(p.state, { pausedReason: p.paused_reason });
              const needsRetry =
                p.state === "FAILED" || p.state === "PAUSED" || p.state === "BUDGET_EXCEEDED";
              return (
                <div
                  key={p.id}
                  className="studio-subcard p-3.5 flex gap-3.5 hover:border-studio-borderStrong transition-colors"
                >
                  <Link
                    href={`/studio/${p.id}`}
                    className="w-[72px] h-[126px] rounded-[8px] overflow-hidden bg-studio-bg border border-studio-border shrink-0"
                  >
                    {p.thumbnail_asset_id ? (
                      <AuthorizedImage
                        assetId={p.thumbnail_asset_id}
                        alt={p.title}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-studio-subtle">
                        <Film className="h-5 w-5" />
                      </div>
                    )}
                  </Link>

                  <div className="flex-1 min-w-0 flex flex-col justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <StatusBadge tone={plain.tone}>{plain.label}</StatusBadge>
                        <span className="text-[11px] text-studio-subtle shrink-0">
                          {formatRelativeTime(p.updated_at)}
                        </span>
                      </div>
                      <Link
                        href={`/studio/${p.id}`}
                        className="block text-[14px] font-semibold text-studio-text hover:text-studio-accent line-clamp-2 leading-snug pt-0.5"
                      >
                        {p.title}
                      </Link>
                      <p className="text-[12px] text-studio-muted line-clamp-1">{p.working_topic}</p>
                      <div className="text-[11px] text-studio-subtle">
                        Target {formatDurationShort(p.actual_duration_sec || p.target_duration_sec)}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <Link href={`/studio/${p.id}`} className="studio-btn-primary !py-1.5 !px-3 text-[12px]">
                        <Clapperboard className="h-3 w-3" />
                        <span>Open Editor</span>
                      </Link>
                      {needsRetry && (
                        <Button size="sm" onClick={() => handleRetry(p.id)} icon={<RotateCcw className="h-3 w-3" />}>
                          Retry
                        </Button>
                      )}
                      {p.state !== "PUBLISHED" && (
                        <button
                          type="button"
                          onClick={() => handleCancel(p.id)}
                          aria-label={`Archive ${p.title}`}
                          className="p-1.5 rounded-[6px] text-studio-subtle hover:text-studio-danger hover:bg-studio-elevated"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <details className="studio-card px-5 py-3.5">
        <summary className="cursor-pointer inline-flex items-center gap-2 text-[12px] font-medium text-studio-muted hover:text-studio-text">
          <ChevronDown className="h-3.5 w-3.5" />
          <span>Advanced · Background job queue ({jobs.length})</span>
        </summary>
        <div className="mt-3 space-y-2 max-h-64 overflow-y-auto">
          {jobs.length === 0 ? (
            <p className="text-[12px] text-studio-subtle py-2">No background tasks queued.</p>
          ) : (
            jobs.map((j) => (
              <div
                key={String(j.id)}
                className="studio-subcard px-3 py-2 flex items-center justify-between text-[11px] font-mono"
              >
                <div>
                  <span className="text-studio-text">{String(j.job_type)}</span>
                  <span className="text-studio-subtle ml-2">
                    attempts {String(j.attempt_count)}/{String(j.max_attempts)}
                  </span>
                </div>
                <StatusBadge
                  tone={j.status === "completed" ? "green" : j.status === "failed" ? "red" : "purple"}
                >
                  {String(j.status)}
                </StatusBadge>
              </div>
            ))
          )}
        </div>
      </details>
    </div>
  );
}
