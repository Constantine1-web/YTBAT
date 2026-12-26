"use client";

import React, { useEffect, useState } from "react";
import { CalendarClock, ExternalLink, Flame, MessageSquare, Play, RefreshCw, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";

export default function AnalyticsPage() {
  const router = useRouter();
  const [videos, setVideos] = useState<Array<Record<string, any>>>([]);
  const [usage, setUsage] = useState<Record<string, any> | null>(null);
  const [insights, setInsights] = useState<Record<string, any> | null>(null);
  const [algoProfile, setAlgoProfile] = useState<Record<string, any> | null>(null);
  const [sequelsResult, setSequelsResult] = useState<Record<string, any> | null>(null);
  const [miningSequels, setMiningSequels] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<{ videos: Array<Record<string, any>> }>("/api/v1/analytics")
      .then((d) => setVideos(d.videos))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load analytics."));
    apiRequest<Record<string, any>>("/api/v1/billing/usage")
      .then(setUsage)
      .catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/analytics/insights")
      .then(setInsights)
      .catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/analytics/algorithm-profile")
      .then(setAlgoProfile)
      .catch(() => null);
  };

  useEffect(() => {
    load();
  }, []);

  const handleSync = async () => {
    setSyncing(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await apiRequest<{ synced_count: number }>("/api/v1/analytics/sync", { method: "POST" });
      setStatusMsg(`Synced YouTube statistics for ${res.synced_count} published Short(s).`);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "YouTube analytics sync failed.");
    } finally {
      setSyncing(false);
    }
  };

  const handleMineSequels = async () => {
    setMiningSequels(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await apiRequest<Record<string, any>>("/api/v1/analytics/mine-sequels?limit=3", { method: "POST" });
      setSequelsResult(res);
      setStatusMsg(
        `Scanned ${res.comments_scanned} viewer comment(s) across ${res.videos_analyzed} Short(s) and pitched ${res.ideas?.length || 0} Part-2 idea(s).`
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comment sequel mining failed.");
    } finally {
      setMiningSequels(false);
    }
  };

  const handleLaunchSequel = async (ideaId: string) => {
    setError(null);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true`,
        { method: "POST" }
      );
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to launch sequel production.");
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Analytics & Editorial Feedback</h1>
          <p className="text-sm text-slate-400">
            Track Shorts engagement, retention, provider expenditure, and performance-informed editorial signals.
          </p>
        </div>
        <button
          disabled={syncing}
          onClick={handleSync}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-studio-border bg-studio-surface hover:border-slate-500 text-xs text-slate-200 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Syncing..." : "Sync YouTube Stats"}
        </button>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 text-xs text-emerald-300">
          {statusMsg}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg border border-red-500/40 bg-red-500/10 text-xs text-red-300">{error}</div>
      )}

      {/* Performance-Informed Editorial Feedback Panel */}
      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-300">
          <Sparkles className="h-4 w-4" />
          Editorial Feedback Loop (Active in Content Director & Scriptwriter)
        </div>
        {insights?.has_data ? (
          <div className="space-y-2 text-xs text-slate-300">
            <p className="text-white">{insights.insights}</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 space-y-1">
                <div className="font-semibold text-emerald-300 uppercase text-[11px]">Top Performers</div>
                {(insights.top_performers || []).map((p: any, idx: number) => (
                  <div key={idx} className="text-slate-200">
                    {p.title} — <span className="font-mono text-emerald-300">{p.views} views</span>
                  </div>
                ))}
              </div>
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 space-y-1">
                <div className="font-semibold text-amber-300 uppercase text-[11px]">Underperformers</div>
                {(insights.underperformers || []).map((p: any, idx: number) => (
                  <div key={idx} className="text-slate-300">
                    {p.title} — <span className="font-mono text-amber-300">{p.views} views</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-400">
            No published Shorts statistics synced yet. Once videos are published and synced, top-performing hook patterns
            and retention signals automatically guide future topic suggestions and pacing.
          </p>
        )}
      </div>

      {/* Channel Algorithm DNA & Peak Drop Times + Comment-Mined Part 2 Engine */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-violet-500/35 bg-studio-surface p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-violet-300 flex items-center gap-2">
              <Flame className="h-4 w-4" />
              Channel Algorithm DNA &amp; Peak Windows
            </h2>
            {Boolean(algoProfile?.dna?.published_count && algoProfile.dna.published_count > 0) && (
              <span className="px-2 py-0.5 rounded bg-violet-500/20 text-[11px] font-mono text-violet-200">
                {algoProfile?.dna?.published_count} Short(s) Analyzed
              </span>
            )}
          </div>
          {algoProfile?.dna ? (
            <div className="space-y-3 text-xs">
              <p className="text-slate-300">{algoProfile.dna.summary}</p>
              <div className="grid grid-cols-3 gap-2 font-mono">
                <div className="rounded-lg border border-studio-border bg-studio-bg p-2">
                  <div className="text-[10px] text-slate-400">Sweet Spot</div>
                  <div className="text-white font-semibold mt-0.5">{algoProfile.dna.winning_duration_bucket}</div>
                </div>
                <div className="rounded-lg border border-studio-border bg-studio-bg p-2">
                  <div className="text-[10px] text-slate-400">Top Hook Style</div>
                  <div className="text-violet-300 font-semibold mt-0.5 truncate" title={algoProfile.dna.winning_hook_style}>
                    {algoProfile.dna.winning_hook_style}
                  </div>
                </div>
                <div className="rounded-lg border border-studio-border bg-studio-bg p-2">
                  <div className="text-[10px] text-slate-400">Title Length</div>
                  <div className="text-emerald-300 font-semibold mt-0.5">~{algoProfile.dna.ideal_title_length_chars} chars</div>
                </div>
              </div>
              {Array.isArray(algoProfile.peak_slots) && algoProfile.peak_slots.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                    <CalendarClock className="h-3.5 w-3.5" /> Recommended Peak Upload Windows
                  </div>
                  {algoProfile.peak_slots.slice(0, 3).map((s: any, idx: number) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-studio-border bg-studio-bg px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="font-mono text-white">{s.label}</div>
                        <div className="text-[11px] text-slate-400 truncate">{s.reason}</div>
                      </div>
                      <span className="shrink-0 px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-mono text-[10px]">
                        Score {s.score}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-slate-500">Loading algorithm profile...</p>
          )}
        </div>

        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-2">
                <MessageSquare className="h-4 w-4" />
                Comment Miner &amp; Beat-Part-1 Sequels
              </h2>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Reads viewer questions &amp; Part-2 requests, mirrors Part 1 posting style, and forces a stronger hook.
              </p>
            </div>
            <button
              type="button"
              disabled={miningSequels}
              onClick={handleMineSequels}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {miningSequels ? "Mining Comments..." : "Mine Viewer Comments"}
            </button>
          </div>
          {(sequelsResult?.ideas?.length ?? 0) > 0 ? (
            <div className="space-y-2.5">
              {(sequelsResult?.ideas || []).map((idea: any) => (
                <div key={idea.id} className="rounded-lg border border-studio-border bg-studio-bg p-3 space-y-1.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-semibold text-white">{idea.title}</div>
                    <button
                      type="button"
                      onClick={() => handleLaunchSequel(idea.id)}
                      className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-[11px] font-semibold text-white"
                    >
                      <Play className="h-3 w-3" /> Launch Part 2
                    </button>
                  </div>
                  {idea.brief?.escalation_hook && (
                    <div className="text-[11px] text-violet-200 font-mono">
                      Escalated Hook: &ldquo;{idea.brief.escalation_hook}&rdquo;
                    </div>
                  )}
                  {idea.brief?.viewer_question_addressed && (
                    <div className="text-[11px] text-slate-400">
                      Answers viewer ask: {idea.brief.viewer_question_addressed}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              Click <strong>Mine Viewer Comments</strong> once you have published Shorts to generate viewer-driven Part-2 sequels calibrated to beat Part 1.
            </p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-2">
          <h2 className="text-xs font-semibold uppercase text-slate-400">Spend by Provider (USD)</h2>
          <div className="space-y-2">
            {Object.entries(usage?.by_provider || {}).map(([prov, amt]) => (
              <div key={prov} className="flex justify-between text-sm font-mono">
                <span className="text-slate-300">{prov}</span>
                <span className="text-white">${Number(amt).toFixed(4)}</span>
              </div>
            ))}
            {Object.keys(usage?.by_provider || {}).length === 0 && (
              <p className="text-xs text-slate-500">No billable operations recorded yet.</p>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-2">
          <h2 className="text-xs font-semibold uppercase text-slate-400">Spend by Credit Bucket</h2>
          <div className="space-y-2">
            {Object.entries(usage?.by_credit_bucket || {}).map(([bucket, amt]) => (
              <div key={bucket} className="flex justify-between text-sm font-mono">
                <span className="text-slate-300">{bucket}</span>
                <span className="text-white">${Number(amt).toFixed(4)}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Production Performance & ROI</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400 border-b border-studio-border">
              <tr>
                <th className="py-2 pr-4">Title</th>
                <th className="py-2 pr-4">State</th>
                <th className="py-2 pr-4">Originality</th>
                <th className="py-2 pr-4">Cost (USD)</th>
                <th className="py-2 pr-4">Views</th>
                <th className="py-2 pr-4">Likes</th>
                <th className="py-2 pr-4">Comments</th>
                <th className="py-2 pr-4">Avg Viewed %</th>
                <th className="py-2">YouTube</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border font-mono">
              {videos.map((v) => (
                <tr key={v.production_id}>
                  <td className="py-2.5 pr-4 font-sans text-white">{v.title}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{v.state}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{v.originality_score ?? "—"}</td>
                  <td className="py-2.5 pr-4 text-slate-300">${Number(v.cost_usd).toFixed(4)}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{v.views}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{v.likes}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{v.comments ?? 0}</td>
                  <td className="py-2.5 pr-4 text-slate-300">
                    {v.avg_view_percentage != null ? `${Number(v.avg_view_percentage).toFixed(1)}%` : "—"}
                  </td>
                  <td className="py-2.5">
                    {v.youtube_url ? (
                      <a
                        href={v.youtube_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-studio-sky hover:underline font-sans"
                      >
                        Watch <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
