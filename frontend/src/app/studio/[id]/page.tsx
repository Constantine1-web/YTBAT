"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle2, RefreshCw, RotateCcw } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedVideo } from "@/components/media/AuthorizedMedia";

export default function ProductionDetailPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${params.id}`)
      .then(setDetail)
      .catch((err) => setError(err.message));
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [params.id]);

  const handleApproveStoryboard = async (useMock: boolean) => {
    await apiRequest(`/api/v1/productions/${params.id}/approve-storyboard?use_mock=${useMock}`, {
      method: "POST",
    });
    load();
  };

  const handleRegenScene = async (sceneId: string) => {
    await apiRequest(`/api/v1/productions/${params.id}/scenes/${sceneId}/regenerate`, {
      method: "POST",
    });
    load();
  };

  if (error) {
    return <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/40 text-sm text-red-300">{error}</div>;
  }
  if (!detail) {
    return <div className="text-sm text-slate-400">Loading production studio workspace...</div>;
  }

  const prod = detail.production;
  const activeScript = detail.scripts?.[0];
  const storyboard = detail.storyboard;

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs font-mono text-studio-sky">{prod.state}</div>
          <h1 className="text-2xl font-semibold text-white">{prod.title}</h1>
          <p className="text-sm text-slate-400">{prod.working_topic}</p>
        </div>
        <div className="flex items-center gap-3">
          {prod.state === "AWAITING_OWNER_ACTION" && storyboard && !storyboard.owner_approved && (
            <>
              <button
                onClick={() => handleApproveStoryboard(false)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
              >
                <CheckCircle2 className="h-4 w-4" />
                Approve Storyboard & Generate Media
              </button>
              <button
                onClick={() => handleApproveStoryboard(true)}
                className="px-3 py-2 rounded-lg border border-studio-border bg-studio-elevated text-xs text-slate-200"
              >
                Approve (Mock Media)
              </button>
            </>
          )}
          <button
            onClick={load}
            className="p-2 rounded-lg border border-studio-border bg-studio-surface text-slate-300"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Originality Scorecard & Cost */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-xl border border-studio-border bg-studio-surface p-4 space-y-2">
          <div className="text-xs text-slate-400 uppercase">Internal Originality Scorecard</div>
          <div className="text-2xl font-mono text-white">{prod.originality_score ?? "—"} / 100</div>
          <div className="text-xs text-slate-400">
            Verdict: <span className="text-emerald-400 font-mono">{prod.editorial_verdict ?? "pending"}</span>
          </div>
          <p className="text-[11px] text-slate-500">Internal quality control only (not a monetization guarantee).</p>
        </div>
        <div className="rounded-xl border border-studio-border bg-studio-surface p-4 space-y-2">
          <div className="text-xs text-slate-400 uppercase">Production Cost</div>
          <div className="text-2xl font-mono text-white">${Number(prod.estimated_cost_usd).toFixed(4)}</div>
          <div className="text-xs text-slate-400">Actual billed: ${Number(prod.actual_cost_usd).toFixed(4)}</div>
        </div>
        <div className="rounded-xl border border-studio-border bg-studio-surface p-4 space-y-2">
          <div className="text-xs text-slate-400 uppercase">Research Backing</div>
          <div className="text-2xl font-mono text-white">{detail.sources?.length ?? 0} sources</div>
          <div className="text-xs text-slate-400">{detail.claims?.length ?? 0} factual claims extracted</div>
        </div>
      </div>

      {/* Script & Research */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider">
            Active Script {activeScript ? `(v${activeScript.version_number})` : ""}
          </h2>
          {activeScript ? (
            <div className="space-y-2 text-xs text-slate-300">
              <p><strong className="text-white">Hook:</strong> {activeScript.hook}</p>
              <p><strong className="text-white">Context:</strong> {activeScript.context}</p>
              <p><strong className="text-white">Development:</strong> {activeScript.development}</p>
              <p><strong className="text-white">Facts:</strong> {activeScript.supporting_facts}</p>
              <p><strong className="text-white">Conclusion:</strong> {activeScript.conclusion}</p>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Script not generated yet.</p>
          )}
        </div>

        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Research Citations</h2>
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {(detail.sources || []).map((s: any) => (
              <div key={s.id} className="text-xs border border-studio-border bg-studio-bg rounded-lg p-3 space-y-1">
                <div className="font-medium text-white">{s.title}</div>
                <a href={s.url} target="_blank" rel="noreferrer" className="text-studio-sky underline break-all">
                  {s.url}
                </a>
                <div className="text-slate-400">Tier: {s.source_tier} • Score: {s.credibility_score}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Storyboard Scenes */}
      {storyboard && (
        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-white uppercase tracking-wider">
              Storyboard Scenes (v{storyboard.version_number})
            </h2>
            <p className="text-xs text-slate-400 mt-1">{storyboard.creative_treatment}</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {storyboard.scenes.map((sc: any) => (
              <div key={sc.id} className="rounded-lg border border-studio-border bg-studio-bg p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono text-white">
                    Scene {sc.scene_number} • {sc.duration_sec}s • {sc.visual_type}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-mono text-slate-400">{sc.status}</span>
                    <button
                      onClick={() => handleRegenScene(sc.id)}
                      className="text-xs text-amber-400 hover:text-amber-300 inline-flex items-center gap-1"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Regen
                    </button>
                  </div>
                </div>
                <p className="text-xs text-slate-300">{sc.narration_segment}</p>
                <p className="text-[11px] text-slate-500 font-mono">Prompt: {sc.generation_prompt}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Final Video Preview if available */}
      {prod.final_video_asset_id && (
        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Final Rendered Short</h2>
          <AuthorizedVideo
            assetId={prod.final_video_asset_id}
            className="w-64 aspect-[9/16] rounded-lg border border-studio-border bg-black"
          />
        </div>
      )}
    </div>
  );
}
