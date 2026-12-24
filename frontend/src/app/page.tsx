"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  DollarSign,
  Film,
  PlayCircle,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { ChannelProfile, OverviewStats, Production } from "@/lib/types";

export default function OverviewPage() {
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [productions, setProductions] = useState<Production[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiRequest<OverviewStats>("/api/v1/overview"),
      apiRequest<ChannelProfile | null>("/api/v1/channel").catch(() => null),
      apiRequest<Production[]>("/api/v1/productions").catch(() => []),
    ])
      .then(([ov, ch, prods]) => {
        setOverview(ov);
        setChannel(ch);
        setProductions(prods);
      })
      .catch((err) => setError(err.message));
  }, []);

  const kpis = [
    { label: "Total Productions", value: overview?.total_productions ?? 0, icon: Film, tone: "text-slate-200" },
    { label: "Completed Videos", value: overview?.completed_videos ?? 0, icon: CheckCircle2, tone: "text-emerald-400" },
    { label: "Published Shorts", value: overview?.published_shorts ?? 0, icon: PlayCircle, tone: "text-sky-400" },
    { label: "Awaiting Approval", value: overview?.awaiting_approval ?? 0, icon: Clock, tone: "text-amber-400" },
    { label: "Active Productions", value: overview?.active_productions ?? 0, icon: Sparkles, tone: "text-indigo-400" },
    { label: "Failed Jobs", value: overview?.failed_jobs ?? 0, icon: AlertTriangle, tone: "text-red-400" },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Production Control Centre</h1>
          <p className="text-sm text-slate-400">
            {channel
              ? `Channel: ${channel.channel_name} (${channel.niche})`
              : "No channel configured yet — complete initial onboarding to define your niche and voice."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Link
            href="/planner"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/25 transition-colors"
          >
            <Sparkles className="h-3.5 w-3.5" />
            New Short Production
          </Link>
          {!channel && (
            <Link
              href="/onboarding"
              className="px-4 py-2 rounded-lg border border-studio-border bg-studio-elevated hover:border-slate-500 text-xs font-medium text-white"
            >
              Configure Channel Onboarding
            </Link>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-200 flex items-center justify-between">
          <span>Authentication or API connection required: {error}</span>
          <Link href="/login" className="underline font-medium">
            Sign in
          </Link>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="rounded-xl border border-studio-border bg-studio-surface/90 hover:border-slate-600/80 transition-colors p-4 space-y-2 shadow-sm shadow-black/20"
            >
              <div className="flex items-center justify-between gap-2 text-xs text-slate-400">
                <span className="truncate">{kpi.label}</span>
                <Icon className={`h-4 w-4 shrink-0 ${kpi.tone}`} />
              </div>
              <div className="text-2xl font-semibold font-mono text-white">{kpi.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Active & Recent Productions */}
        <div className="lg:col-span-2 rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Recent Productions</h2>
            <Link href="/studio" className="text-xs text-studio-sky hover:underline">
              Open Studio →
            </Link>
          </div>

          {productions.length === 0 ? (
            <div className="rounded-lg border border-dashed border-studio-border p-8 text-center text-sm text-slate-400">
              No productions started yet. Visit the{" "}
              <Link href="/planner" className="text-studio-sky underline">
                Content Planner
              </Link>{" "}
              to evaluate your first Short topic.
            </div>
          ) : (
            <div className="divide-y divide-studio-border">
              {productions.slice(0, 6).map((prod) => (
                <Link
                  key={prod.id}
                  href={`/studio/${prod.id}`}
                  className="py-3 flex items-center justify-between hover:bg-studio-elevated/40 px-2 rounded-lg transition-colors"
                >
                  <div>
                    <div className="text-sm font-medium text-white">{prod.title}</div>
                    <div className="text-xs text-slate-400">{prod.working_topic}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-mono text-slate-400">
                      ${Number(prod.actual_cost_usd || prod.estimated_cost_usd).toFixed(3)}
                    </span>
                    <span className="px-2.5 py-1 rounded-full text-[11px] font-mono bg-studio-elevated border border-studio-border text-slate-200">
                      {prod.state}
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Expenditure & Recent Activity */}
        <div className="space-y-6">
          <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Monthly Expenditure</h2>
              <DollarSign className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="text-3xl font-mono font-semibold text-white">
              ${overview ? overview.monthly_expenditure_usd.toFixed(4) : "0.0000"}
            </div>
            <p className="text-xs text-slate-400">
              Budget Cap: ${overview ? overview.monthly_budget_usd.toFixed(2) : "10.00"} USD (all paid operations pre-checked)
            </p>
            <div className="flex items-center gap-2 text-xs text-slate-300 bg-studio-bg border border-studio-border rounded-lg p-2.5">
              <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
              <span>Two-stage owner approval strictly required before private upload and public publishing.</span>
            </div>
          </div>

          <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Activity Log</h2>
            {!overview?.recent_activity.length ? (
              <p className="text-xs text-slate-500">No recorded events yet.</p>
            ) : (
              <div className="space-y-2.5 max-h-64 overflow-y-auto">
                {overview.recent_activity.map((item) => (
                  <div key={item.id} className="text-xs border-l-2 border-studio-border pl-3 py-0.5">
                    <div className="text-slate-200 font-medium">
                      {item.action} <span className="text-slate-500">({item.resource_type})</span>
                    </div>
                    <div className="text-[11px] text-slate-500 font-mono">
                      {new Date(item.created_at).toLocaleString()}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
