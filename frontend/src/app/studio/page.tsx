"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clapperboard, Film, RefreshCw, RotateCcw, Search, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage } from "@/components/media/AuthorizedMedia";
import type { Production } from "@/lib/types";

type StudioFilter = "all" | "ready" | "running" | "attention";

export default function ProductionStudioIndexPage() {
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
    load();
  };

  const handleCancel = async (id: string) => {
    await apiRequest(`/api/v1/productions/${id}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: "Cancelled from Production Studio list" }),
    });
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
    if (q && !`${p.title} ${p.working_topic} ${p.state}`.toLowerCase().includes(q)) return false;
    return true;
  });

  return (
    <div className="max-w-[1600px] mx-auto space-y-4">
      {error && (
        <div className="p-3 rounded-xl border border-red-500/40 bg-red-500/10 text-xs text-red-300">{error}</div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* LEFT PANE: VISUAL PRODUCTION CARDS BIN (NovaCut Grid) */}
        <section className="xl:col-span-8 rounded-2xl border border-studio-border bg-studio-surface flex flex-col overflow-hidden">
          <div className="p-4 border-b border-studio-border/80 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h1 className="text-base font-semibold text-white">Production Studio Workbench</h1>
                <p className="text-[11px] text-slate-400">
                  Open any Short to inspect its filmstrip timeline, waveforms, scenes, scripts &amp; effects.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={load}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-studio-border bg-studio-bg text-xs text-slate-200 hover:border-violet-400/50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Refresh
                </button>
                <Link
                  href="/?pitch=1"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-md shadow-violet-500/20"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Pitch Short
                </Link>
              </div>
            </div>

            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search Shorts by title or state..."
                className="w-full rounded-lg border border-studio-border bg-studio-bg pl-8 pr-3 py-1.5 text-xs text-white focus:border-studio-accent focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-4 text-xs border-b border-studio-border/50 pb-1.5">
              {(
                [
                  { id: "all", label: "All Projects" },
                  { id: "ready", label: "Finished / Ready" },
                  { id: "running", label: "Auto-Producing" },
                  { id: "attention", label: "Needs Action / Retry" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilter(tab.id)}
                  className={`pb-2 -mb-[7px] border-b-2 transition-colors ${
                    filter === tab.id
                      ? "border-studio-accent text-violet-300 font-semibold"
                      : "border-transparent text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[640px] overflow-y-auto">
            {visibleProductions.length === 0 ? (
              <div className="md:col-span-2 py-12 text-center text-xs text-slate-500">
                No active productions match this filter.
              </div>
            ) : (
              visibleProductions.map((p) => (
                <div
                  key={p.id}
                  className="rounded-xl border border-studio-border bg-studio-bg hover:border-violet-400/50 transition-all overflow-hidden flex gap-3 p-3"
                >
                  <Link
                    href={`/studio/${p.id}`}
                    className="w-16 h-24 rounded-lg overflow-hidden bg-black border border-studio-border shrink-0"
                  >
                    {p.thumbnail_asset_id ? (
                      <AuthorizedImage assetId={p.thumbnail_asset_id} alt={p.title} className="w-full h-full object-cover" />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-violet-900/50 to-studio-surface">
                        <Film className="h-5 w-5 text-violet-300" />
                      </div>
                    )}
                  </Link>

                  <div className="flex-1 min-w-0 flex flex-col justify-between gap-2">
                    <div>
                      <Link
                        href={`/studio/${p.id}`}
                        className="text-sm font-medium text-white hover:text-violet-300 line-clamp-1"
                      >
                        {p.title}
                      </Link>
                      <div className="text-[11px] text-slate-400 line-clamp-1">{p.working_topic}</div>
                      <div className="flex flex-wrap items-center gap-2 mt-1.5">
                        <span className="px-2 py-0.5 rounded bg-studio-elevated border border-studio-border text-[10px] font-mono text-violet-200">
                          {p.state}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400">
                          Score: {p.originality_score ?? "—"} • ${Number(p.estimated_cost_usd).toFixed(2)}
                        </span>
                      </div>
                      {p.last_error && <div className="text-[10px] text-red-400 font-mono truncate mt-1">{p.last_error}</div>}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <Link
                        href={`/studio/${p.id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-studio-accent hover:bg-violet-500 text-[11px] font-medium text-white"
                      >
                        <Clapperboard className="h-3 w-3" />
                        Open Timeline
                      </Link>
                      {(p.state === "FAILED" || p.state === "PAUSED" || p.state === "BUDGET_EXCEEDED") && (
                        <button
                          onClick={() => handleRetry(p.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-amber-600 text-[11px] text-white"
                        >
                          <RotateCcw className="h-3 w-3" /> Retry
                        </button>
                      )}
                      {p.state !== "PUBLISHED" && (
                        <button
                          onClick={() => handleCancel(p.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-red-500/30 bg-red-500/10 text-[11px] text-red-300"
                        >
                          <XCircle className="h-3 w-3" /> Dismiss
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        {/* RIGHT PANE: BACKGROUND WORKER QUEUE MONITOR */}
        <section className="xl:col-span-4 rounded-2xl border border-studio-border bg-[#08070E] flex flex-col overflow-hidden">
          <div className="h-11 px-4 border-b border-studio-border/80 bg-studio-surface/70 flex items-center justify-between">
            <span className="text-xs font-semibold text-white uppercase tracking-wider">Background Job Queue</span>
            <span className="text-[10px] font-mono text-emerald-300">PostgreSQL SKIP LOCKED</span>
          </div>
          <div className="p-4 space-y-2 max-h-[640px] overflow-y-auto">
            {jobs.length === 0 ? (
              <p className="text-xs text-slate-500 py-8 text-center">Worker queue is idle.</p>
            ) : (
              jobs.map((j) => (
                <div
                  key={String(j.id)}
                  className="text-xs font-mono flex items-center justify-between bg-studio-surface border border-studio-border rounded-lg px-3 py-2.5"
                >
                  <div>
                    <div className="text-white">{String(j.job_type)}</div>
                    <div className="text-[10px] text-slate-400">
                      attempts {String(j.attempt_count)}/{String(j.max_attempts)}
                    </div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] ${
                      j.status === "completed"
                        ? "bg-emerald-500/20 text-emerald-300"
                        : j.status === "failed"
                          ? "bg-red-500/20 text-red-300"
                          : "bg-violet-500/20 text-violet-300"
                    }`}
                  >
                    {String(j.status)}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
