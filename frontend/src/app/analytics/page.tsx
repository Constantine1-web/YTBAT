"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowUpDown,
  ChevronDown,
  ExternalLink,
  Flame,
  MessageSquare,
  Play,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { SearchInput } from "@/components/ui/SearchInput";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { PublishInsightsTabs } from "@/components/review/PublishInsightsTabs";
import { useToast } from "@/components/ui/ToastProvider";
import { formatVerifiedCurrency, getPlainStatus } from "@/lib/status";
import type { AlgorithmProfileResponse, AnalyticsVideoRow } from "@/lib/types";

type CommentBucket = "all" | "faq" | "explain" | "unanswered" | "part2" | "debate";
type SortField = "views" | "likes" | "comments" | "avg_view_percentage" | "cost_usd";

function classifyCommentIdea(idea: Record<string, any>): CommentBucket {
  const txt = `${idea.title || ""} ${idea.topic || ""} ${idea.brief?.viewer_question_addressed || ""} ${idea.editorial_angle || ""}`.toLowerCase();
  if (txt.includes("part 2") || txt.includes("sequel") || txt.includes("follow-up")) return "part2";
  if (txt.includes("why") || txt.includes("how") || txt.includes("explain")) return "explain";
  if (txt.includes("wrong") || txt.includes("disagree") || txt.includes("myth") || txt.includes("actually")) return "debate";
  if (txt.includes("?")) return "faq";
  return "unanswered";
}

export default function AnalyticsPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [videos, setVideos] = useState<AnalyticsVideoRow[]>([]);
  const [usage, setUsage] = useState<Record<string, any> | null>(null);
  const [budget, setBudget] = useState<Record<string, any> | null>(null);
  const [insights, setInsights] = useState<Record<string, any> | null>(null);
  const [algoProfile, setAlgoProfile] = useState<AlgorithmProfileResponse | null>(null);
  const [sequelsResult, setSequelsResult] = useState<Record<string, any> | null>(null);

  const [commentTab, setCommentTab] = useState<CommentBucket>("all");
  const [tableSearch, setTableSearch] = useState("");
  const [sortField, setSortField] = useState<SortField>("views");
  const [sortAsc, setSortAsc] = useState(false);
  const [compareA, setCompareA] = useState<string>("");
  const [compareB, setCompareB] = useState<string>("");

  const [miningSequels, setMiningSequels] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<{ videos: AnalyticsVideoRow[] }>("/api/v1/analytics")
      .then((d) => {
        const list = d.videos || [];
        setVideos(list);
        if (list.length >= 2) {
          setCompareA((p) => p || list[0].production_id);
          setCompareB((p) => p || list[1].production_id);
        } else if (list.length === 1) {
          setCompareA((p) => p || list[0].production_id);
        }
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load channel insights."));
    apiRequest<Record<string, any>>("/api/v1/billing/usage").then(setUsage).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/budget").then(setBudget).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/analytics/insights").then(setInsights).catch(() => null);
    apiRequest<AlgorithmProfileResponse>("/api/v1/analytics/algorithm-profile")
      .then(setAlgoProfile)
      .catch(() => null);
  };

  useEffect(() => {
    load();
  }, []);

  const handleSync = async () => {
    setSyncing(true);
    setError(null);
    try {
      const res = await apiRequest<{ synced_count: number }>("/api/v1/analytics/sync", { method: "POST" });
      showToast(`Synced stats for ${res.synced_count} published Short(s).`, "success");
      load();
    } catch (e) {
      const m = e instanceof Error ? e.message : "YouTube analytics sync failed.";
      setError(m);
      showToast(m, "error");
    } finally {
      setSyncing(false);
    }
  };

  const handleMineSequels = async () => {
    setMiningSequels(true);
    setError(null);
    try {
      const res = await apiRequest<Record<string, any>>("/api/v1/analytics/mine-sequels?limit=3", {
        method: "POST",
      });
      setSequelsResult(res);
      showToast(
        `Scanned ${res.comments_scanned || 0} comment(s); found ${res.ideas?.length || 0} sequel signal(s).`,
        "success"
      );
    } catch (e) {
      const m = e instanceof Error ? e.message : "Comment mining failed.";
      setError(m);
      showToast(m, "error");
    } finally {
      setMiningSequels(false);
    }
  };

  const handleLaunchSequel = async (ideaId: string) => {
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true`,
        { method: "POST" }
      );
      showToast("Part 2 production started from viewer feedback.", "success");
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Failed to launch Part 2.", "error");
    }
  };

  // Verified spend calculation (fixes missing usage.total_spend_usd field)
  const providerSpendSum = useMemo(() => {
    const bp = usage?.by_provider;
    if (!bp || typeof bp !== "object") return null;
    return Object.values(bp).reduce<number>((sum, val) => sum + Number(val || 0), 0);
  }, [usage]);

  const spendVerified = budget?.monthly_spend_usd != null || providerSpendSum != null;
  const totalSpendUsd =
    budget?.monthly_spend_usd != null ? Number(budget.monthly_spend_usd) : providerSpendSum ?? 0;

  const totalViews = videos.reduce((acc, v) => acc + Number(v.views || 0), 0);
  const totalLikes = videos.reduce((acc, v) => acc + Number(v.likes || 0), 0);
  const totalComments = videos.reduce((acc, v) => acc + Number(v.comments || 0), 0);
  const watchRows = videos.filter((v) => v.avg_view_percentage != null);
  const avgWatch =
    watchRows.length > 0
      ? `${(watchRows.reduce((acc, v) => acc + Number(v.avg_view_percentage), 0) / watchRows.length).toFixed(1)}%`
      : "—";
  const publishedCount = videos.filter((v) => v.state === "PUBLISHED" || v.youtube_url).length;
  const dnaSampleCount = algoProfile?.dna?.published_count ?? publishedCount;
  const lowSample = dnaSampleCount < 3;

  const chartRows = videos.slice(0, 8);
  const maxViews = Math.max(1, ...chartRows.map((r) => Number(r.views || 0)));

  const sortedVideos = useMemo(() => {
    const q = tableSearch.trim().toLowerCase();
    const filtered = videos.filter((v) => !q || v.title.toLowerCase().includes(q));
    return [...filtered].sort((a, b) => {
      const av = Number(a[sortField] ?? -1);
      const bv = Number(b[sortField] ?? -1);
      return sortAsc ? av - bv : bv - av;
    });
  }, [videos, tableSearch, sortField, sortAsc]);

  const toggleSort = (field: SortField) => {
    if (sortField === field) setSortAsc((p) => !p);
    else {
      setSortField(field);
      setSortAsc(false);
    }
  };

  const commentIdeas: Array<Record<string, any>> = sequelsResult?.ideas || [];
  const filteredComments = commentIdeas.filter(
    (idea) => commentTab === "all" || classifyCommentIdea(idea) === commentTab
  );

  const prodA = videos.find((v) => v.production_id === compareA) || null;
  const prodB = videos.find((v) => v.production_id === compareB) || null;

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Publish & Insights"
        title="Learn what makes viewers stay"
        subtitle="Track real performance metrics, understand what works for your channel, and turn viewer questions into stronger Part 2 videos."
        actions={
          <>
            <Button
              size="sm"
              loading={syncing}
              onClick={handleSync}
              icon={<RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />}
            >
              Sync YouTube Stats
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={miningSequels}
              onClick={handleMineSequels}
              icon={<Sparkles className="h-3.5 w-3.5" />}
            >
              Mine Viewer Comments
            </Button>
          </>
        }
      />

      <PublishInsightsTabs />

      {error && <ErrorBanner message={error} onRetry={load} onDismiss={() => setError(null)} />}

      {/* 6 Creator Metric KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3.5">
        <div className="studio-card p-4 space-y-1">
          <div className="text-[11px] text-studio-muted">Total Views</div>
          <div className="text-[22px] font-semibold text-studio-text tabular-nums">
            {totalViews.toLocaleString()}
          </div>
          <div className="text-[10px] text-studio-subtle">Synced YouTube data</div>
        </div>
        <div className="studio-card p-4 space-y-1">
          <div className="text-[11px] text-studio-muted">Likes</div>
          <div className="text-[22px] font-semibold text-studio-text tabular-nums">
            {totalLikes.toLocaleString()}
          </div>
          <div className="text-[10px] text-studio-subtle">Data API v3</div>
        </div>
        <div className="studio-card p-4 space-y-1">
          <div className="text-[11px] text-studio-muted">Comments</div>
          <div className="text-[22px] font-semibold text-studio-text tabular-nums">
            {totalComments.toLocaleString()}
          </div>
          <div className="text-[10px] text-studio-subtle">Audience replies</div>
        </div>
        <div className="studio-card p-4 space-y-1">
          <div className="text-[11px] text-studio-muted">Subscribers Gained</div>
          <div className="text-[22px] font-semibold text-studio-subtle">—</div>
          <div className="text-[10px] text-studio-subtle">Not synced (API scope)</div>
        </div>
        <div className="studio-card p-4 space-y-1">
          <div className="text-[11px] text-studio-muted">Avg % Viewed</div>
          <div className="text-[22px] font-semibold text-studio-emerald tabular-nums">{avgWatch}</div>
          <div className="text-[10px] text-studio-subtle">
            {watchRows.length ? `${watchRows.length} Short(s) tracked` : "Pending Analytics sync"}
          </div>
        </div>
        <div className="studio-card p-4 space-y-1">
          <div className="text-[11px] text-studio-muted">Published Shorts</div>
          <div className="text-[22px] font-semibold text-studio-text tabular-nums">{publishedCount}</div>
          <div className="text-[10px] text-studio-emerald">
            Spend: {formatVerifiedCurrency(totalSpendUsd, spendVerified)}
          </div>
        </div>
      </div>

      {/* What Works for Your Channel (renamed from Algorithm DNA) */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text flex items-center gap-2">
              <Flame className="h-4 w-4 text-studio-accent" />
              <span>What Works for Your Channel</span>
            </h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              {algoProfile?.dna?.summary || "Patterns learned from your published Shorts and retention data."}
            </p>
          </div>
          <StatusBadge tone={lowSample ? "yellow" : "green"} dot>
            {lowSample
              ? `Low confidence (${dnaSampleCount} Short${dnaSampleCount === 1 ? "" : "s"})`
              : `Learned from ${dnaSampleCount} Shorts`}
          </StatusBadge>
        </div>

        {lowSample && (
          <div className="rounded-[8px] border border-[#F0BD70]/25 bg-[#F0BD70]/10 px-3.5 py-2 text-[12px] text-studio-amber">
            Sample size is still small ({dnaSampleCount} published Short{dnaSampleCount === 1 ? "" : "s"}). Treat these patterns as baseline Shorts guidance until at least 3+ published Shorts have synced analytics.
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="studio-subcard p-3.5 space-y-1">
            <span className="text-[11px] text-studio-subtle">Best Duration</span>
            <div className="text-[15px] font-semibold text-studio-text">
              {algoProfile?.dna?.winning_duration_bucket || "45–60s"}
            </div>
            <p className="text-[11px] text-studio-muted">Sweet spot for completion</p>
          </div>
          <div className="studio-subcard p-3.5 space-y-1">
            <span className="text-[11px] text-studio-subtle">Strongest Hook Style</span>
            <div className="text-[15px] font-semibold text-studio-accent truncate" title={algoProfile?.dna?.winning_hook_style}>
              {algoProfile?.dna?.winning_hook_style || "Curiosity cold open"}
            </div>
            <p className="text-[11px] text-studio-muted">Opening 3 seconds</p>
          </div>
          <div className="studio-subcard p-3.5 space-y-1">
            <span className="text-[11px] text-studio-subtle">Ideal Title Length</span>
            <div className="text-[15px] font-semibold text-studio-emerald">
              ~{algoProfile?.dna?.ideal_title_length_chars || 50} chars
            </div>
            <p className="text-[11px] text-studio-muted">Clear, mobile-scannable</p>
          </div>
          <div className="studio-subcard p-3.5 space-y-1">
            <span className="text-[11px] text-studio-subtle">Top Audience Region</span>
            <div className="text-[15px] font-semibold text-studio-text truncate">
              {algoProfile?.dna?.top_viewer_countries?.[0]?.country || "Global baseline"}
            </div>
            <p className="text-[11px] text-studio-muted">
              {algoProfile?.dna?.top_viewer_countries?.[0]
                ? `${algoProfile.dna.top_viewer_countries[0].views.toLocaleString()} views`
                : "Pending region sync"}
            </p>
          </div>
          <div className="studio-subcard p-3.5 space-y-1">
            <span className="text-[11px] text-studio-subtle">Predicted Release Window</span>
            <div className="text-[14px] font-semibold text-studio-info truncate">
              {algoProfile?.peak_slots?.[0]?.label || "Sync to predict"}
            </div>
            <p className="text-[11px] text-studio-muted truncate">
              {algoProfile?.peak_slots?.[0]?.reason || "Evening feed window"}
            </p>
          </div>
        </div>
      </section>

      {/* Performance Analysis + Video-to-Video Comparison */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-stretch">
        <section className="xl:col-span-7 studio-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">Views &amp; Retention by Short</h2>
              <p className="text-[12px] text-studio-muted">
                Labeled comparison across your latest {chartRows.length} studio production(s).
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-studio-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-[2px] bg-studio-accent" /> Views (max {maxViews.toLocaleString()})
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-[2px] bg-studio-emerald" /> Avg Watch % (0–100%)
              </span>
            </div>
          </div>

          {chartRows.length === 0 ? (
            <div className="studio-subcard p-8 text-center text-[12px] text-studio-muted">
              No Shorts tracked yet. Publish and sync your first Short to populate charts.
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="h-48 studio-subcard p-4 flex items-end gap-3 relative">
                {/* Y-axis scale hint */}
                <div className="hidden sm:flex flex-col justify-between h-full text-[9px] font-mono text-studio-subtle pr-2 border-r border-studio-border">
                  <span>{maxViews.toLocaleString()}</span>
                  <span>{Math.round(maxViews / 2).toLocaleString()}</span>
                  <span>0</span>
                </div>
                {chartRows.map((row) => {
                  const viewPct = Math.max(4, Math.round((Number(row.views || 0) / maxViews) * 100));
                  const hasWatch = row.avg_view_percentage != null;
                  const watchPct = hasWatch ? Math.max(4, Math.min(100, Number(row.avg_view_percentage))) : 0;
                  const engRate =
                    row.views > 0
                      ? (((Number(row.likes) + Number(row.comments)) / Number(row.views)) * 100).toFixed(1)
                      : "0.0";
                  return (
                    <div key={row.production_id} className="flex-1 h-full flex items-end justify-center gap-1 min-w-0">
                      <div
                        title={`${row.title}\n${row.views.toLocaleString()} views · ${engRate}% engagement`}
                        className="w-3 sm:w-4 rounded-t-[3px] bg-studio-accent hover:opacity-85 transition-opacity"
                        style={{ height: `${viewPct}%` }}
                      />
                      <div
                        title={
                          hasWatch
                            ? `${row.title}\n${Number(row.avg_view_percentage).toFixed(1)}% average watch`
                            : `${row.title}\nRetention pending sync`
                        }
                        className="w-3 sm:w-4 rounded-t-[3px] bg-studio-emerald hover:opacity-85 transition-opacity"
                        style={{ height: `${hasWatch ? watchPct : 2}%`, opacity: hasWatch ? 1 : 0.25 }}
                      />
                    </div>
                  );
                })}
              </div>
              <div className="flex items-center gap-3 text-[10px] text-studio-subtle px-2 sm:pl-14">
                {chartRows.map((r) => (
                  <span key={r.production_id} className="flex-1 text-center truncate" title={r.title}>
                    {r.title}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Side-by-side 2-video comparison */}
          {videos.length >= 2 && (
            <div className="pt-3 border-t border-studio-border space-y-2.5">
              <div className="text-[12px] font-semibold text-studio-text">Compare two Shorts</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {[
                  { val: compareA, set: setCompareA, item: prodA },
                  { val: compareB, set: setCompareB, item: prodB },
                ].map((slot, idx) => (
                  <div key={idx} className="studio-subcard p-3 space-y-2">
                    <select
                      aria-label={`Compare Short ${idx + 1}`}
                      value={slot.val}
                      onChange={(e) => slot.set(e.target.value)}
                      className="studio-input !py-1 !text-[12px]"
                    >
                      {videos.map((v) => (
                        <option key={v.production_id} value={v.production_id}>
                          {v.title}
                        </option>
                      ))}
                    </select>
                    {slot.item && (
                      <div className="grid grid-cols-3 gap-2 text-[11px]">
                        <div>
                          <div className="text-studio-subtle">Views</div>
                          <div className="font-semibold text-studio-text">{slot.item.views.toLocaleString()}</div>
                        </div>
                        <div>
                          <div className="text-studio-subtle">Engage</div>
                          <div className="font-semibold text-studio-info">
                            {slot.item.views > 0
                              ? `${(((slot.item.likes + slot.item.comments) / slot.item.views) * 100).toFixed(1)}%`
                              : "—"}
                          </div>
                        </div>
                        <div>
                          <div className="text-studio-subtle">Watch %</div>
                          <div className="font-semibold text-studio-emerald">
                            {slot.item.avg_view_percentage != null
                              ? `${Number(slot.item.avg_view_percentage).toFixed(1)}%`
                              : "—"}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {insights?.has_data && insights.insights && (
            <div className="studio-subcard p-3.5 text-[12px] text-studio-muted space-y-1">
              <div className="font-semibold text-studio-text">Editorial takeaway</div>
              <p className="leading-relaxed">{insights.insights}</p>
            </div>
          )}
        </section>

        {/* Viewer Comment Miner */}
        <section className="xl:col-span-5 studio-card p-5 flex flex-col space-y-3.5">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-studio-info" />
                <span>Viewer Comment Miner</span>
              </h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                Turn real viewer questions and debates into higher-retention Part 2 Shorts.
              </p>
            </div>
            {commentIdeas.length > 0 && <StatusBadge tone="green">{commentIdeas.length} found</StatusBadge>}
          </div>

          <div className="flex flex-wrap gap-1.5">
            {(
              [
                { id: "all", label: "All" },
                { id: "faq", label: "FAQ" },
                { id: "explain", label: "Explanations" },
                { id: "unanswered", label: "Unanswered" },
                { id: "part2", label: "Part 2" },
                { id: "debate", label: "Debates" },
              ] as const
            ).map((b) => (
              <button
                key={b.id}
                type="button"
                onClick={() => setCommentTab(b.id)}
                className={`rounded-[6px] border px-2 py-1 text-[11px] font-medium transition-colors ${
                  commentTab === b.id
                    ? "bg-[#7C6AE6]/18 border-[#7C6AE6]/45 text-studio-text"
                    : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-studio-text"
                }`}
              >
                {b.label}
              </button>
            ))}
          </div>

          <div className="flex-1 space-y-2.5 overflow-y-auto max-h-[380px]">
            {filteredComments.length > 0 ? (
              filteredComments.map((idea) => (
                <div key={idea.id} className="studio-subcard p-3.5 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-[13px] font-semibold text-studio-text leading-snug">
                      {idea.brief?.viewer_question_addressed
                        ? `“${idea.brief.viewer_question_addressed}”`
                        : idea.title}
                    </span>
                    <StatusBadge tone="purple">Part 2</StatusBadge>
                  </div>
                  <p className="text-[11px] text-studio-muted leading-relaxed">
                    {idea.brief?.source_video_title ? `From “${idea.brief.source_video_title}” · ` : ""}
                    {idea.brief?.escalation_hook || idea.editorial_angle || idea.topic}
                  </p>
                  <div className="flex items-center justify-end">
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => handleLaunchSequel(idea.id)}
                      icon={<Play className="h-3 w-3" />}
                    >
                      Launch Part 2
                    </Button>
                  </div>
                </div>
              ))
            ) : (
              <div className="studio-subcard p-6 text-center space-y-2">
                <p className="text-[12px] text-studio-muted leading-relaxed">
                  {commentIdeas.length > 0
                    ? "No signals in this comment category yet."
                    : "Click Mine Viewer Comments above to scan published Shorts for unanswered questions, misconceptions, and sequel requests."}
                </p>
              </div>
            )}
          </div>
        </section>
      </div>

      {/* Searchable Video Performance Library */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">Video Performance Library</h2>
            <p className="text-[12px] text-studio-muted">
              Searchable metrics with verified production costs.
            </p>
          </div>
          <SearchInput
            value={tableSearch}
            onChange={setTableSearch}
            placeholder="Search videos..."
            ariaLabel="Search video performance library"
            compact
            className="w-full sm:w-64"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12px]">
            <thead className="text-[11px] uppercase tracking-[0.06em] text-studio-subtle border-b border-studio-border">
              <tr>
                <th className="py-2.5 pr-4">Title</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 pr-4">
                  <button type="button" onClick={() => toggleSort("views")} className="inline-flex items-center gap-1 hover:text-studio-text">
                    Views <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-2.5 pr-4">
                  <button type="button" onClick={() => toggleSort("likes")} className="inline-flex items-center gap-1 hover:text-studio-text">
                    Likes <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-2.5 pr-4">
                  <button type="button" onClick={() => toggleSort("comments")} className="inline-flex items-center gap-1 hover:text-studio-text">
                    Comments <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-2.5 pr-4">
                  <button type="button" onClick={() => toggleSort("avg_view_percentage")} className="inline-flex items-center gap-1 hover:text-studio-text">
                    Avg Watch % <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-2.5 pr-4">Originality</th>
                <th className="py-2.5 pr-4">
                  <button type="button" onClick={() => toggleSort("cost_usd")} className="inline-flex items-center gap-1 hover:text-studio-text">
                    Cost <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-2.5 text-right">Link</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border">
              {sortedVideos.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-8 text-center text-studio-subtle">
                    No matching productions found.
                  </td>
                </tr>
              ) : (
                sortedVideos.map((v) => {
                  const plain = getPlainStatus(v.state);
                  const costVerified = v.cost_usd != null && !Number.isNaN(Number(v.cost_usd));
                  return (
                    <tr key={v.production_id} className="hover:bg-studio-panel2/40">
                      <td className="py-3 pr-4 font-medium text-studio-text max-w-[260px] truncate">{v.title}</td>
                      <td className="py-3 pr-4">
                        <StatusBadge tone={plain.tone}>{plain.label}</StatusBadge>
                      </td>
                      <td className="py-3 pr-4 tabular-nums text-studio-text">{Number(v.views || 0).toLocaleString()}</td>
                      <td className="py-3 pr-4 tabular-nums text-studio-muted">{Number(v.likes || 0).toLocaleString()}</td>
                      <td className="py-3 pr-4 tabular-nums text-studio-muted">{Number(v.comments || 0).toLocaleString()}</td>
                      <td className="py-3 pr-4 tabular-nums text-studio-muted">
                        {v.avg_view_percentage != null ? `${Number(v.avg_view_percentage).toFixed(1)}%` : "—"}
                      </td>
                      <td className="py-3 pr-4">
                        {v.originality_score != null ? (
                          <StatusBadge tone="green">{Math.round(v.originality_score)}/100</StatusBadge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge tone={costVerified && Number(v.cost_usd) === 0 ? "green" : "neutral"}>
                          {formatVerifiedCurrency(v.cost_usd, costVerified)}
                        </StatusBadge>
                      </td>
                      <td className="py-3 text-right">
                        {v.youtube_url ? (
                          <a
                            href={v.youtube_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-studio-info hover:underline"
                          >
                            Watch
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : (
                          <span className="text-studio-subtle">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <details className="pt-2 border-t border-studio-border">
          <summary className="cursor-pointer inline-flex items-center gap-1.5 text-[11px] font-medium text-studio-subtle hover:text-studio-text">
            <ChevronDown className="h-3.5 w-3.5" />
            <span>Spend ledger breakdown by provider &amp; credit bucket</span>
          </summary>
          <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-4 text-[12px]">
            <div className="studio-subcard p-3.5 space-y-1.5">
              <div className="text-[11px] font-semibold text-studio-muted">By provider</div>
              {Object.keys(usage?.by_provider || {}).length === 0 ? (
                <p className="text-studio-subtle">No provider charges recorded.</p>
              ) : (
                Object.entries(usage?.by_provider || {}).map(([prov, amt]) => (
                  <div key={prov} className="flex justify-between font-mono text-[11px]">
                    <span className="text-studio-muted">{prov}</span>
                    <span className="text-studio-text">${Number(amt).toFixed(4)}</span>
                  </div>
                ))
              )}
            </div>
            <div className="studio-subcard p-3.5 space-y-1.5">
              <div className="text-[11px] font-semibold text-studio-muted">By credit bucket</div>
              {Object.keys(usage?.by_credit_bucket || {}).length === 0 ? (
                <p className="text-studio-subtle">All operations ran inside free quotas.</p>
              ) : (
                Object.entries(usage?.by_credit_bucket || {}).map(([bucket, amt]) => (
                  <div key={bucket} className="flex justify-between font-mono text-[11px]">
                    <span className="text-studio-muted">{bucket}</span>
                    <span className="text-studio-text">${Number(amt).toFixed(4)}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </details>
      </section>
    </div>
  );
}
