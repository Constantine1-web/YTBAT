"use client";

import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiRequest } from "@/lib/api";

export default function AnalyticsPage() {
  const [videos, setVideos] = useState<Array<Record<string, any>>>([]);
  const [usage, setUsage] = useState<Record<string, any> | null>(null);

  const load = () => {
    apiRequest<{ videos: Array<Record<string, any>> }>("/api/v1/analytics")
      .then((d) => setVideos(d.videos))
      .catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/usage")
      .then(setUsage)
      .catch(() => null);
  };

  useEffect(() => {
    load();
  }, []);

  const handleSync = async () => {
    await apiRequest("/api/v1/analytics/sync", { method: "POST" });
    load();
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Analytics & Cost Efficiency</h1>
          <p className="text-sm text-slate-400">
            Track Shorts engagement, retention, provider expenditure, and per-video ROI.
          </p>
        </div>
        <button
          onClick={handleSync}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-studio-border bg-studio-surface text-xs text-slate-200"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Sync YouTube Stats
        </button>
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
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Production Performance</h2>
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
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
