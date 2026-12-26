"use client";

import React, { useEffect, useState } from "react";
import {
  ChevronDown,
  ExternalLink,
  Flame,
  MessageSquare,
  Play,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";
import { getBadgeClasses, getPlainStatus } from "@/lib/status";

export default function AnalyticsPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [videos, setVideos] = useState<Array<Record<string, any>>>([]);
  const [usage, setUsage] = useState<Record<string, any> | null>(null);
  const [insights, setInsights] = useState<Record<string, any> | null>(null);
  const [algoProfile, setAlgoProfile] = useState<Record<string, any> | null>(null);
  const [sequelsResult, setSequelsResult] = useState<Record<string, any> | null>(null);
  const [miningSequels, setMiningSequels] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<{ videos: Array<Record<string, any>> }>("/api/v1/analytics")
      .then((d) => {
        setVideos(d.videos || []);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load analytics."));
    apiRequest<Record<string, any>>("/api/v1/billing/usage").then(setUsage).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/analytics/insights").then(setInsights).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/analytics/algorithm-profile").then(setAlgoProfile).catch(() => null);
  };

  useEffect(() => {
    load();
  }, []);

  const handleSync = async () => {
    setSyncing(true);
    setError(null);
    try {
      const res = await apiRequest<{ synced_count: number }>("/api/v1/analytics/sync", { method: "POST" });
      showToast(`Channel insights refreshed (${res.synced_count} published Short(s) synced).`, "success");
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
      const res = await apiRequest<Record<string, any>>("/api/v1/analytics/mine-sequels?limit=3", { method: "POST" });
      setSequelsResult(res);
      showToast(
        `Scanned ${res.comments_scanned || 0} comment(s); found ${res.ideas?.length || 0} Part 2 opportunity(s).`,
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
    setError(null);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true`,
        { method: "POST" }
      );
      showToast("Part 2 brief created from viewer questions.", "success");
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Failed to launch sequel.", "error");
    }
  };

  const totalViews = videos.reduce((acc, v) => acc + Number(v.views || 0), 0);
  const totalEngagement = videos.reduce((acc, v) => acc + Number(v.likes || 0) + Number(v.comments || 0), 0);
  const watchRows = videos.filter((v) => v.avg_view_percentage != null);
  const avgWatch =
    watchRows.length > 0
      ? `${(watchRows.reduce((acc, v) => acc + Number(v.avg_view_percentage), 0) / watchRows.length).toFixed(1)}%`
      : "—";
  const publishedCount = videos.filter((v) => v.state === "PUBLISHED" || v.youtube_url).length;

  const chartRows = videos.slice(0, 7);
  const maxViews = Math.max(1, ...chartRows.map((r) => Number(r.views || 0)));

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Page Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Growth &amp; channel intelligence
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">
            Learn what makes people stay.
          </h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Turn your channel&apos;s real performance patterns and viewer questions into your next stronger Short.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button type="button" disabled={syncing} onClick={handleSync} className="studio-btn">
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            <span>{syncing ? "Refreshing..." : "Refresh insights"}</span>
          </button>
          <button type="button" disabled={miningSequels} onClick={handleMineSequels} className="studio-btn-primary">
            <Sparkles className="h-3.5 w-3.5" />
            <span>{miningSequels ? "Mining comments..." : "Mine viewer comments"}</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8]">
          {error}
        </div>
      )}

      {/* 4 KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="studio-card p-5 space-y-1.5">
          <div className="text-[12px] text-studio-muted">Total views · Synced YouTube Shorts</div>
          <div className="text-[26px] font-bold tracking-tight text-studio-text">{totalViews.toLocaleString()}</div>
          <div className="text-[11px] text-[#83EDC3]">
            Across {publishedCount} published {publishedCount === 1 ? "Short" : "Shorts"}
          </div>
        </div>

        <div className="studio-card p-5 space-y-1.5">
          <div className="text-[12px] text-studio-muted">Average watch · Available retention</div>
          <div className="text-[26px] font-bold tracking-tight text-studio-text">{avgWatch}</div>
          <div className="text-[11px] text-studio-subtle">
            {watchRows.length > 0 ? `From ${watchRows.length} Shorts with retention data` : "Waiting for YouTube Analytics data"}
          </div>
        </div>

        <div className="studio-card p-5 space-y-1.5">
          <div className="text-[12px] text-studio-muted">Likes &amp; comments · Channel activity</div>
          <div className="text-[26px] font-bold tracking-tight text-studio-text">{totalEngagement.toLocaleString()}</div>
          <div className="text-[11px] text-[#92C6FF]">Synced from YouTube Data API</div>
        </div>

        <div className="studio-card p-5 space-y-1.5">
          <div className="text-[12px] text-studio-muted">Productions tracked · Studio total</div>
          <div className="text-[26px] font-bold tracking-tight text-studio-text">{videos.length}</div>
          <div className="text-[11px] text-[#83EDC3]">
            Total spend: ${Number(usage?.total_spend_usd || 0).toFixed(2)}
          </div>
        </div>
      </div>

      {/* Channel Algorithm DNA */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text flex items-center gap-2">
              <Flame className="h-4 w-4 text-[#C7B8FF]" />
              <span>Channel algorithm DNA</span>
            </h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              {algoProfile?.dna?.summary || "Repeatable patterns shaping your next pitches and scripts."}
            </p>
          </div>
          <span className={`rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses("purple")}`}>
            Learning from {algoProfile?.dna?.published_count ?? publishedCount} Short(s)
          </span>
        </div>

        {algoProfile?.dna ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div className="studio-subcard p-4 space-y-1">
              <span className="text-[11px] text-studio-subtle">Sweet-spot duration</span>
              <div className="text-[16px] font-semibold text-studio-text">
                {algoProfile.dna.winning_duration_bucket || "45–60 sec"}
              </div>
              <small className="text-[11px] text-studio-muted block">Best retention fit</small>
            </div>
            <div className="studio-subcard p-4 space-y-1">
              <span className="text-[11px] text-studio-subtle">Hook style that works</span>
              <div className="text-[16px] font-semibold text-[#C7B8FF] truncate" title={algoProfile.dna.winning_hook_style}>
                {algoProfile.dna.winning_hook_style || "Direct curiosity"}
              </div>
              <small className="text-[11px] text-studio-muted block">Guides opening 3 seconds</small>
            </div>
            <div className="studio-subcard p-4 space-y-1">
              <span className="text-[11px] text-studio-subtle">Ideal title length</span>
              <div className="text-[16px] font-semibold text-[#83EDC3]">
                ~{algoProfile.dna.ideal_title_length_chars || 45} characters
              </div>
              <small className="text-[11px] text-studio-muted block">Clear, specific promise</small>
            </div>
            <div className="studio-subcard p-4 space-y-1">
              <span className="text-[11px] text-studio-subtle">Recommended release time</span>
              <div className="text-[16px] font-semibold text-studio-text truncate">
                {algoProfile.peak_slots?.[0]?.label || "Based on channel sync"}
              </div>
              <small className="text-[11px] text-studio-muted block">
                {algoProfile.peak_slots?.[0]?.reason || "Audience online peak"}
              </small>
            </div>
          </div>
        ) : (
          <p className="text-[12px] text-studio-subtle">Loading channel DNA profile...</p>
        )}
      </section>

      {/* Performance Chart + Viewer Comment Miner */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-stretch">
        {/* Left Chart & Editorial Takeaways */}
        <section className="xl:col-span-7 studio-card p-5 flex flex-col justify-between space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">Shorts performance</h2>
              <p className="text-[12px] text-studio-muted">Views and average watch % across recent studio productions.</p>
            </div>
            <span className="text-[11px] text-studio-subtle">Latest {chartRows.length} Short(s)</span>
          </div>

          {chartRows.length === 0 ? (
            <div className="studio-subcard p-8 text-center text-[12px] text-studio-muted">
              No Shorts tracked yet. Once you produce and publish a Short, performance bars appear here.
            </div>
          ) : (
            <div className="space-y-3">
              <div className="h-44 studio-subcard p-4 flex items-end gap-3">
                {chartRows.map((row) => {
                  const viewPct = Math.max(8, Math.round((Number(row.views || 0) / maxViews) * 100));
                  const watchPct = row.avg_view_percentage != null ? Math.max(8, Math.min(100, Number(row.avg_view_percentage))) : 8;
                  return (
                    <div key={row.production_id} className="flex-1 h-full flex flex-col justify-end items-center gap-1.5 min-w-0">
                      <div className="w-full h-full flex items-end justify-center gap-1">
                        <div
                          title={`${row.title}: ${row.views || 0} views`}
                          className="w-3 sm:w-4 rounded-t bg-gradient-to-t from-[#6C4FF0] to-[#987BFF]"
                          style={{ height: `${viewPct}%` }}
                        />
                        <div
                          title={row.avg_view_percentage != null ? `${Number(row.avg_view_percentage).toFixed(1)}% avg watch` : "No retention data yet"}
                          className="w-3 sm:w-4 rounded-t bg-gradient-to-t from-[#264C3F] to-[#42D6A0]"
                          style={{ height: `${watchPct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="flex items-center justify-between gap-2 text-[10px] text-studio-subtle px-1">
                {chartRows.map((r) => (
                  <span key={r.production_id} className="flex-1 text-center truncate" title={r.title}>
                    {r.title}
                  </span>
                ))}
              </div>
              <div className="text-[11px] text-studio-muted flex items-center gap-4">
                <span>
                  <span className="inline-block w-2.5 h-2.5 rounded-xs bg-[#8A6CFF] mr-1" /> Views
                </span>
                <span>
                  <span className="inline-block w-2.5 h-2.5 rounded-xs bg-[#42D6A0] mr-1" /> Average watch %
                </span>
              </div>
            </div>
          )}

          {insights?.has_data && (
            <div className="studio-subcard p-3.5 text-[12px] text-studio-muted space-y-1.5">
              <div className="font-semibold text-studio-text">Editorial feedback summary</div>
              <p className="leading-relaxed">{insights.insights}</p>
            </div>
          )}
        </section>

        {/* Right Comment Miner & Sequel Engine */}
        <section className="xl:col-span-5 studio-card p-5 flex flex-col justify-between space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-[#92C6FF]" />
                <span>Viewer comment miner</span>
              </h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                Questions from your audience ready to become stronger Part 2 sequels.
              </p>
            </div>
            {(sequelsResult?.ideas?.length ?? 0) > 0 && (
              <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                {sequelsResult?.ideas?.length ?? 0} signals
              </span>
            )}
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto max-h-[340px]">
            {(sequelsResult?.ideas?.length ?? 0) > 0 ? (
              (sequelsResult?.ideas || []).map((idea: any) => (
                <div key={idea.id} className="studio-subcard p-3.5 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-[13px] font-semibold text-studio-text leading-snug">
                      {idea.brief?.viewer_question_addressed
                        ? `“${idea.brief.viewer_question_addressed}”`
                        : idea.title}
                    </span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses("purple")}`}>
                      Part 2 fit
                    </span>
                  </div>
                  <div className="text-[11px] text-studio-muted">
                    {idea.brief?.source_video_title ? `From “${idea.brief.source_video_title}” · ` : ""}
                    {idea.brief?.escalation_hook || idea.title}
                  </div>
                  <div className="flex items-center justify-between gap-2 pt-1">
                    <span className="text-[11px] text-studio-subtle">Escalated hook ready</span>
                    <button
                      type="button"
                      onClick={() => handleLaunchSequel(idea.id)}
                      className="studio-btn-primary text-[11px] py-1 px-2.5"
                    >
                      <Play className="h-3 w-3" />
                      <span>Launch Part 2</span>
                    </button>
                  </div>
                </div>
              ))
            ) : (
              <div className="studio-subcard p-6 text-center space-y-2.5">
                <p className="text-[12px] text-studio-muted leading-relaxed">
                  Click <strong className="text-studio-text">Mine viewer comments</strong> to scan your published YouTube Shorts for unanswered viewer questions and launch a higher-impact Part 2 sequel.
                </p>
              </div>
            )}
          </div>
        </section>
      </div>

      {/* Video Performance & Production Cost Table */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">Video performance &amp; production cost</h2>
            <p className="text-[12px] text-studio-muted">
              Verified production spend per Short alongside YouTube audience metrics.
            </p>
          </div>
          {Number(usage?.total_spend_usd || 0) === 0 && (
            <span className={`rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses("green")}`}>
              $0.00 free mode verified
            </span>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12px]">
            <thead className="text-[11px] uppercase tracking-wider text-studio-subtle border-b border-studio-border">
              <tr>
                <th className="py-2.5 pr-4">Short</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 pr-4">Views</th>
                <th className="py-2.5 pr-4">Likes</th>
                <th className="py-2.5 pr-4">Comments</th>
                <th className="py-2.5 pr-4">Avg watch</th>
                <th className="py-2.5 pr-4">Originality</th>
                <th className="py-2.5 pr-4">Cost</th>
                <th className="py-2.5 text-right">YouTube</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border/80">
              {videos.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-8 text-center text-studio-subtle">
                    No productions recorded yet.
                  </td>
                </tr>
              ) : (
                videos.map((v) => {
                  const plain = getPlainStatus(v.state);
                  const zeroCost = Number(v.cost_usd || 0) === 0;
                  return (
                    <tr key={v.production_id} className="hover:bg-studio-panel2/40">
                      <td className="py-3 pr-4 font-medium text-studio-text max-w-[260px] truncate">{v.title}</td>
                      <td className="py-3 pr-4">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(plain.tone)}`}>
                          {plain.label}
                        </span>
                      </td>
                      <td className="py-3 pr-4 text-studio-text">{Number(v.views || 0).toLocaleString()}</td>
                      <td className="py-3 pr-4 text-studio-muted">{Number(v.likes || 0).toLocaleString()}</td>
                      <td className="py-3 pr-4 text-studio-muted">{Number(v.comments || 0).toLocaleString()}</td>
                      <td className="py-3 pr-4 text-studio-muted">
                        {v.avg_view_percentage != null ? `${Number(v.avg_view_percentage).toFixed(1)}%` : "—"}
                      </td>
                      <td className="py-3 pr-4">
                        {v.originality_score != null ? (
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                            {Math.round(v.originality_score)} / 100
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses(zeroCost ? "green" : "neutral")}`}>
                          ${Number(v.cost_usd || 0).toFixed(2)}
                        </span>
                      </td>
                      <td className="py-3 text-right">
                        {v.youtube_url ? (
                          <a
                            href={v.youtube_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-[#92C6FF] hover:underline"
                          >
                            <span>Watch</span>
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

        {/* Collapsible Provider Cost Ledger */}
        <details className="pt-2 border-t border-studio-border/60">
          <summary className="cursor-pointer inline-flex items-center gap-1.5 text-[11px] font-medium text-studio-subtle hover:text-studio-text">
            <ChevronDown className="h-3.5 w-3.5" />
            <span>Advanced · Spend by provider &amp; credit bucket</span>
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
