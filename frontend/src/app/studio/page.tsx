"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronDown, Clapperboard, Film, FolderOpen, RefreshCw, RotateCcw, Search, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage } from "@/components/media/AuthorizedMedia";
import { useToast } from "@/components/ui/ToastProvider";
import { formatRelativeTime, getBadgeClasses, getPlainStatus } from "@/lib/status";
import type { Production } from "@/lib/types";

type StudioFilter = "all" | "ready" | "running" | "attention";

export default function ProductionStudioIndexPage() {
  const { showToast } = useToast();
  const [productions, setProductions] = useState<Production[]>([]);
  const [jobs, setJobs] = useState<Array<Record<string, unknown>>>([]);
  const [filter, setFilter] = useState<StudioFilter>("all");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<Production[]>("/api/v1/productions")
      .then((rows) => {
        setProductions(rows);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load productions."));
    apiRequest<Array<Record<string, unknown>>>("/api/v1/jobs").then(setJobs).catch(() => null);
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const handleRetry = async (id: string) => {
    await apiRequest(`/api/v1/productions/${id}/retry`, { method: "POST" });
    showToast("Retry started for this Short.", "success");
    load();
  };

  const handleCancel = async (id: string) => {
    await apiRequest(`/api/v1/productions/${id}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: "Dismissed from Production Studio" }),
    });
    showToast("Short archived.");
    load();
  };

  const visibleProductions = productions.filter((p) => {
    if (p.state === "CANCELLED") return false;
    if (filter === "ready" && !["AWAITING_PRODUCTION_APPROVAL", "AWAITING_PUBLICATION_APPROVAL", "PUBLISHED"].includes(p.state)) {
      return false;
    }
    if (
      filter === "running" &&
      !["IDEA_CREATED", "RESEARCHING", "EDITORIAL_EVALUATION", "SCRIPT_DEVELOPMENT", "STORYBOARD_GENERATION", "MEDIA_GENERATION", "AUDIO_PRODUCTION", "VIDEO_EDITING", "QUALITY_ASSURANCE", "YOUTUBE_PROCESSING"].includes(
        p.state
      )
    ) {
      return false;
    }
    if (filter === "attention" && !["AWAITING_OWNER_ACTION", "FAILED", "PAUSED", "BUDGET_EXCEEDED"].includes(p.state)) {
      return false;
    }
    const q = search.trim().toLowerCase();
    if (q && !`${p.title} ${p.working_topic}`.toLowerCase().includes(q)) return false;
    return true;
  });

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Visual &amp; audio editor
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">Production Studio</h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Open any Short to preview scenes side-by-side, swap visuals, refine captions, and tune audio before export.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Link href="/library" className="studio-btn">
            <FolderOpen className="h-3.5 w-3.5" />
            <span>Media Vault</span>
          </Link>
          <button type="button" onClick={load} className="studio-btn">
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>
          <Link href="/?pitch=1" className="studio-btn-primary">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Pitch next Short</span>
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8]">
          {error}
        </div>
      )}

      {/* Filter & Project Grid */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                { id: "all", label: "All Shorts" },
                { id: "ready", label: "Ready / Live" },
                { id: "running", label: "Producing" },
                { id: "attention", label: "Attention needed" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`rounded-full border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  filter === tab.id
                    ? "bg-[#211B3A] border-[#8A6CFF]/50 text-white"
                    : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="h-3.5 w-3.5 text-studio-subtle absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search Shorts..."
              className="studio-input pl-8 py-1.5 text-[12px]"
            />
          </div>
        </div>

        {visibleProductions.length === 0 ? (
          <div className="rounded-[12px] border border-dashed border-studio-border py-12 text-center space-y-2">
            <Clapperboard className="h-8 w-8 text-studio-subtle mx-auto" />
            <p className="text-[13px] font-medium text-studio-text">No Shorts match this view yet</p>
            <p className="text-[12px] text-studio-muted">
              Pitch a new topic in <Link href="/" className="text-[#C7B8FF] underline">Command Center</Link> to start assembling your next Short.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {visibleProductions.map((p) => {
              const plain = getPlainStatus(p.state, { pausedReason: p.paused_reason });
              const needsRetry = p.state === "FAILED" || p.state === "PAUSED" || p.state === "BUDGET_EXCEEDED";
              return (
                <div
                  key={p.id}
                  className="studio-subcard p-3.5 flex gap-3.5 hover:border-[#49426A] transition-all"
                >
                  <Link
                    href={`/studio/${p.id}`}
                    className="w-[74px] h-[126px] rounded-[12px] overflow-hidden bg-black border border-studio-border shrink-0"
                  >
                    {p.thumbnail_asset_id ? (
                      <AuthorizedImage assetId={p.thumbnail_asset_id} alt={p.title} className="w-full h-full object-cover" />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-[#241D44] to-[#12111D]">
                        <Film className="h-5 w-5 text-[#C7B8FF]" />
                      </div>
                    )}
                  </Link>

                  <div className="flex-1 min-w-0 flex flex-col justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(plain.tone)}`}>
                          {plain.label}
                        </span>
                        <span className="text-[10px] text-studio-subtle">{formatRelativeTime(p.updated_at)}</span>
                      </div>

                      <Link
                        href={`/studio/${p.id}`}
                        className="block text-[14px] font-semibold text-studio-text hover:text-[#C7B8FF] line-clamp-2 leading-snug pt-0.5"
                      >
                        {p.title}
                      </Link>
                      <p className="text-[11px] text-studio-muted line-clamp-2">{p.working_topic}</p>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <Link href={`/studio/${p.id}`} className="studio-btn-primary text-[11px] py-1.5 px-3">
                        <Clapperboard className="h-3 w-3" />
                        <span>Open editor</span>
                      </Link>
                      {needsRetry && (
                        <button type="button" onClick={() => handleRetry(p.id)} className="studio-btn text-[11px] py-1.5 px-2.5">
                          <RotateCcw className="h-3 w-3" />
                          <span>Retry</span>
                        </button>
                      )}
                      {p.state !== "PUBLISHED" && (
                        <button
                          type="button"
                          onClick={() => handleCancel(p.id)}
                          aria-label={`Archive ${p.title}`}
                          className="p-1.5 rounded-lg text-studio-subtle hover:text-[#FF9AA8]"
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

      {/* Advanced Technical Background Queue Drawer */}
      <details className="studio-card p-4">
        <summary className="cursor-pointer flex items-center justify-between text-[12px] font-medium text-studio-muted hover:text-studio-text">
          <span className="inline-flex items-center gap-1.5">
            <ChevronDown className="h-3.5 w-3.5" />
            <span>Advanced · Technical background tasks ({jobs.length})</span>
          </span>
          <span className="text-[11px] text-studio-subtle">Queue status &amp; attempts</span>
        </summary>

        <div className="mt-3 space-y-2 max-h-64 overflow-y-auto">
          {jobs.length === 0 ? (
            <p className="text-[12px] text-studio-subtle py-2">No background tasks queued right now.</p>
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
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses(
                    j.status === "completed" ? "green" : j.status === "failed" ? "red" : "purple"
                  )}`}
                >
                  {String(j.status)}
                </span>
              </div>
            ))
          )}
        </div>
      </details>
    </div>
  );
}
