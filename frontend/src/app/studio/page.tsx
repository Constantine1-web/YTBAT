"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Circle,
  Clapperboard,
  Clock,
  Film,
  FolderOpen,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedImage } from "@/components/media/AuthorizedMedia";
import { ProductionProgressBar } from "@/components/studio/ProductionProgressBar";
import { SearchInput } from "@/components/ui/SearchInput";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { useToast } from "@/components/ui/ToastProvider";
import { formatDurationShort, formatRelativeTime, getPlainStatus } from "@/lib/status";
import type { Production } from "@/lib/types";

type GroupKey = "review" | "producing" | "attention" | "published";

const GROUP_META: Record<GroupKey, { label: string; icon: React.ComponentType<{ className?: string }>; tone: string }> = {
  review: { label: "In Review", icon: Clock, tone: "text-[#2CE5A0]" },
  producing: { label: "Producing Now", icon: Loader2, tone: "text-[#60A5FA]" },
  attention: { label: "Needs Attention", icon: Circle, tone: "text-[#F59E0B]" },
  published: { label: "Scheduled & Live", icon: CheckCircle2, tone: "text-[#A1A1AA]" },
};

function classifyProduction(state: string): GroupKey {
  if (
    state === "AWAITING_PRODUCTION_APPROVAL" ||
    state === "AWAITING_PUBLICATION_APPROVAL" ||
    state === "APPROVED_FOR_UPLOAD" ||
    state === "UPLOADED_AS_PRIVATE" ||
    state === "YOUTUBE_PROCESSING" ||
    state === "PUBLICATION_APPROVED"
  ) {
    return "review";
  }
  if (
    [
      "IDEA_CREATED",
      "RESEARCHING",
      "EDITORIAL_EVALUATION",
      "SCRIPT_DEVELOPMENT",
      "STORYBOARD_GENERATION",
      "MEDIA_GENERATION",
      "AUDIO_PRODUCTION",
      "VIDEO_EDITING",
      "QUALITY_ASSURANCE",
    ].includes(state)
  ) {
    return "producing";
  }
  if (state === "PUBLISHED" || state === "SCHEDULED") return "published";
  return "attention";
}

export default function ProjectsListPage() {
  const { showToast } = useToast();
  const [productions, setProductions] = useState<Production[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<"all" | GroupKey>("all");
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<Production[]>("/api/v1/productions")
      .then((rows) => {
        setProductions(rows.filter((p) => p.state !== "CANCELLED"));
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load projects."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    const t = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, 12000);
    return () => clearInterval(t);
  }, []);

  const handleRetry = async (id: string) => {
    try {
      await apiRequest(`/api/v1/productions/${id}/retry`, { method: "POST" });
      showToast("Retry started.", "success");
      load();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Retry failed.", "error");
    }
  };

  const handleArchive = async (id: string) => {
    try {
      await apiRequest(`/api/v1/productions/${id}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Archived from Projects" }),
      });
      showToast("Short archived.");
      load();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not archive Short.", "error");
    }
  };

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    const map: Record<GroupKey, Production[]> = {
      review: [],
      producing: [],
      attention: [],
      published: [],
    };
    for (const p of productions) {
      const g = classifyProduction(p.state);
      if (filter !== "all" && g !== filter) continue;
      if (q && !`${p.title} ${p.working_topic}`.toLowerCase().includes(q)) continue;
      map[g].push(p);
    }
    return map;
  }, [productions, search, filter]);

  const totalVisible =
    grouped.review.length + grouped.producing.length + grouped.attention.length + grouped.published.length;

  return (
    <div className="max-w-[1280px] mx-auto space-y-5">
      {/* Linear-style crisp header */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#242429]">
        <div className="flex items-center gap-3">
          <h1 className="text-[18px] font-semibold tracking-tight text-[#F5F5F7]">Projects</h1>
          <span className="text-[12px] font-mono text-[#71717A]">{totalVisible}</span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Filter Shorts..."
            ariaLabel="Filter Shorts"
            compact
            className="w-52"
          />
          <Link href="/library" className="studio-btn text-[12px]">
            <FolderOpen className="h-3.5 w-3.5" />
            <span>Media Vault</span>
          </Link>
          <button type="button" onClick={load} className="studio-btn text-[12px]">
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-new-short"))}
            className="studio-btn-primary text-[12px]"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New Short</span>
          </button>
        </div>
      </div>

      {/* Hairline filter strip */}
      <div className="flex flex-wrap items-center gap-1.5">
        {(
          [
            { id: "all", label: "All" },
            { id: "review", label: "In Review" },
            { id: "producing", label: "Producing" },
            { id: "attention", label: "Needs Attention" },
            { id: "published", label: "Live" },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setFilter(tab.id)}
            className={`rounded-[5px] border px-2.5 py-1 text-[12px] font-medium transition-colors ${
              filter === tab.id
                ? "border-[#F5F5F7]/35 bg-[#1F1F26] text-[#F5F5F7]"
                : "border-[#242429] bg-transparent text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#18181D]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} onDismiss={() => setError(null)} />}

      {loading ? (
        <div className="divide-y divide-[#242429] rounded-[8px] border border-[#242429] bg-[#141417]">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-14 px-4 flex items-center gap-3 animate-pulse">
              <div className="h-9 w-6 rounded bg-[#23232A]" />
              <div className="h-3 w-64 rounded bg-[#23232A]" />
            </div>
          ))}
        </div>
      ) : totalVisible === 0 ? (
        <div className="rounded-[8px] border border-[#242429] bg-[#141417] py-14 px-6 text-center space-y-3">
          <Clapperboard className="h-6 w-6 mx-auto text-[#71717A]" />
          <div className="text-[14px] font-medium text-[#F5F5F7]">No Shorts here yet</div>
          <p className="text-[12px] text-[#71717A] max-w-sm mx-auto">
            Create your first Short and watch it move straight from topic to final review inside the Editor.
          </p>
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-new-short"))}
            className="studio-btn-primary text-[12px]"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Create New Short</span>
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {(["review", "producing", "attention", "published"] as GroupKey[]).map((key) => {
            const rows = grouped[key];
            if (rows.length === 0) return null;
            const meta = GROUP_META[key];
            const Icon = meta.icon;
            return (
              <section key={key} className="rounded-[8px] border border-[#242429] bg-[#141417] overflow-hidden">
                <div className="px-4 py-2 border-b border-[#242429] bg-[#18181D] flex items-center gap-2 text-[12px] font-medium text-[#F5F5F7]">
                  <Icon className={`h-3.5 w-3.5 ${meta.tone} ${key === "producing" ? "animate-spin" : ""}`} />
                  <span>{meta.label}</span>
                  <span className="font-mono text-[11px] text-[#71717A]">{rows.length}</span>
                </div>

                <div className="divide-y divide-[#242429]">
                  {rows.map((p) => {
                    const plain = getPlainStatus(p.state, { pausedReason: p.paused_reason });
                    const needsRetry =
                      p.state === "FAILED" || p.state === "PAUSED" || p.state === "BUDGET_EXCEEDED";
                    return (
                      <div
                        key={p.id}
                        className="px-4 py-2.5 flex items-center gap-3 hover:bg-[#1B1B20] transition-colors group"
                      >
                        <Link
                          href={`/studio/${p.id}`}
                          className="h-10 w-6 rounded-[3px] overflow-hidden bg-[#0E0E10] border border-[#2C2C34] shrink-0"
                        >
                          {p.thumbnail_asset_id ? (
                            <AuthorizedImage
                              assetId={p.thumbnail_asset_id}
                              alt={p.title}
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            <div className="w-full h-full flex items-center justify-center text-[#52525B]">
                              <Film className="h-3 w-3" />
                            </div>
                          )}
                        </Link>

                        <Link href={`/studio/${p.id}`} className="flex-1 min-w-0">
                          <div className="text-[13px] font-medium text-[#F5F5F7] truncate group-hover:text-white">
                            {p.title}
                          </div>
                          <div className="text-[11px] text-[#71717A] truncate">{p.working_topic}</div>
                        </Link>

                        {p.pipeline_progress?.is_active ? (
                          <div className="hidden md:block w-48 shrink-0">
                            <ProductionProgressBar variant="compact" progress={p.pipeline_progress} />
                          </div>
                        ) : (
                          <span className="hidden md:inline-flex items-center rounded-full border border-[#2C2C34] bg-[#18181D] px-2 py-0.5 text-[11px] text-[#A1A1AA] whitespace-nowrap">
                            {plain.label}
                          </span>
                        )}

                        <span className="hidden sm:inline font-mono text-[11px] text-[#71717A] w-12 text-right">
                          {formatDurationShort(p.actual_duration_sec || p.target_duration_sec)}
                        </span>

                        <span className="hidden lg:inline font-mono text-[11px] text-[#71717A] w-12 text-right">
                          ${Number(p.estimated_cost_usd || 0).toFixed(2)}
                        </span>

                        <span className="hidden xl:inline text-[11px] text-[#71717A] w-20 text-right whitespace-nowrap">
                          {formatRelativeTime(p.updated_at)}
                        </span>

                        <div className="flex items-center gap-1 shrink-0">
                          {needsRetry && (
                            <button
                              type="button"
                              onClick={() => handleRetry(p.id)}
                              title="Retry"
                              className="p-1.5 rounded-[5px] text-[#F59E0B] hover:bg-[#23232A]"
                            >
                              <RotateCcw className="h-3.5 w-3.5" />
                            </button>
                          )}
                          <Link
                            href={`/studio/${p.id}`}
                            className="studio-btn !py-1 !px-2.5 text-[11px]"
                          >
                            Edit
                          </Link>
                          {p.state !== "PUBLISHED" && (
                            <button
                              type="button"
                              onClick={() => handleArchive(p.id)}
                              title="Archive"
                              aria-label={`Archive ${p.title}`}
                              className="p-1.5 rounded-[5px] text-[#71717A] hover:text-[#EF4444] hover:bg-[#23232A]"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
