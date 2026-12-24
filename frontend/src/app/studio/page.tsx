"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, RotateCcw, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { Production } from "@/lib/types";

export default function ProductionStudioIndexPage() {
  const [productions, setProductions] = useState<Production[]>([]);
  const [jobs, setJobs] = useState<Array<Record<string, unknown>>>([]);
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

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Production Studio</h1>
          <p className="text-sm text-slate-400">Live production timelines, worker queue states, and recovery controls.</p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-studio-border bg-studio-surface text-xs text-slate-200"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg border border-red-500/40 bg-red-500/10 text-xs text-red-300">{error}</div>
      )}

      <div className="grid grid-cols-1 gap-4">
        {productions.map((p) => (
          <div key={p.id} className="rounded-xl border border-studio-border bg-studio-surface p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <Link href={`/studio/${p.id}`} className="text-base font-medium text-white hover:text-studio-sky">
                {p.title}
              </Link>
              <div className="text-xs text-slate-400">{p.working_topic}</div>
              {p.last_error && <div className="text-xs text-red-400 font-mono">Error: {p.last_error}</div>}
              {p.paused_reason && <div className="text-xs text-amber-300">Notice: {p.paused_reason}</div>}
            </div>

            <div className="flex items-center gap-3">
              <div className="text-right">
                <div className="text-xs font-mono text-slate-300">${Number(p.estimated_cost_usd).toFixed(4)}</div>
                <div className="text-[11px] text-slate-500">Originality: {p.originality_score ?? "—"}</div>
              </div>
              <span className="px-3 py-1 rounded-full text-xs font-mono bg-studio-bg border border-studio-border text-sky-300">
                {p.state}
              </span>
              {(p.state === "FAILED" || p.state === "PAUSED" || p.state === "BUDGET_EXCEEDED") && (
                <button
                  onClick={() => handleRetry(p.id)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-amber-600 hover:bg-amber-500 text-xs text-white"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Retry
                </button>
              )}
              {p.state !== "CANCELLED" && p.state !== "PUBLISHED" && (
                <button
                  onClick={() => handleCancel(p.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-red-500/30 bg-red-500/10 text-xs text-red-300 hover:bg-red-500/20"
                >
                  <XCircle className="h-3.5 w-3.5" />
                  Cancel
                </button>
              )}
              <Link
                href={`/studio/${p.id}`}
                className="px-3 py-1.5 rounded-md border border-studio-border bg-studio-elevated text-xs text-slate-200 hover:border-slate-500"
              >
                {p.state === "AWAITING_OWNER_ACTION" ? "Resolve Action" : "Open Workbench"}
              </Link>
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider">PostgreSQL Background Queue</h2>
        <div className="space-y-2 max-h-64 overflow-y-auto">
          {jobs.map((j) => (
            <div key={String(j.id)} className="text-xs font-mono flex items-center justify-between bg-studio-bg border border-studio-border rounded px-3 py-2">
              <span>{String(j.job_type)} • attempts {String(j.attempt_count)}/{String(j.max_attempts)}</span>
              <span className="text-slate-400">{String(j.status)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
