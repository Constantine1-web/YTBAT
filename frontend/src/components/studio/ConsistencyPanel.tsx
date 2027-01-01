"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Eye, RotateCcw, ShieldCheck } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import type { ProductionConsistencyReport, SceneConsistencyResult } from "@/lib/consistency";

interface ConsistencyPanelProps {
  report: ProductionConsistencyReport;
  onSelectScene?: (sceneId: string) => void;
  onRegenerateScene?: (sceneId: string) => void;
  compact?: boolean;
}

function toneForVerdict(v: SceneConsistencyResult["verdict"]) {
  if (v === "aligned") return "green" as const;
  if (v === "review") return "yellow" as const;
  if (v === "mismatch") return "red" as const;
  return "neutral" as const;
}

export function ConsistencyPanel({
  report,
  onSelectScene,
  onRegenerateScene,
  compact = false,
}: ConsistencyPanelProps) {
  const overall = report.overallScore;
  const overallTone =
    overall === null ? "neutral" : overall >= 78 ? "green" : overall >= 60 ? "yellow" : "red";

  return (
    <div className="studio-subcard p-3.5 space-y-3">
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-studio-text">
            <ShieldCheck className="h-3.5 w-3.5 text-[#B6AAFF] shrink-0" />
            <span>Script-to-Clip Consistency</span>
          </div>
          <p className="text-[11px] text-studio-subtle mt-0.5 leading-snug">
            Rubric: <strong className="text-studio-muted">{report.rubric.label}</strong>
          </p>
        </div>
        <StatusBadge tone={overallTone} size="sm">
          {overall !== null ? `${overall}%` : "Pending"}
        </StatusBadge>
      </div>

      {!compact && (
        <p className="text-[11px] text-studio-muted leading-relaxed">{report.rubric.description}</p>
      )}

      {/* Breakdown Counters */}
      <div className="grid grid-cols-3 gap-1.5 text-center text-[11px]">
        <div className="rounded-[6px] bg-studio-bg border border-studio-border py-1.5 px-1">
          <div className="font-semibold text-studio-emerald tabular-nums">{report.alignedCount}</div>
          <div className="text-[10px] text-studio-subtle">Aligned</div>
        </div>
        <div className="rounded-[6px] bg-studio-bg border border-studio-border py-1.5 px-1">
          <div className="font-semibold text-studio-amber tabular-nums">{report.reviewCount}</div>
          <div className="text-[10px] text-studio-subtle">Check</div>
        </div>
        <div className="rounded-[6px] bg-studio-bg border border-studio-border py-1.5 px-1">
          <div className="font-semibold text-studio-danger tabular-nums">{report.mismatchCount}</div>
          <div className="text-[10px] text-studio-subtle">Mismatch</div>
        </div>
      </div>

      {/* Cross-scene warnings */}
      {report.crossSceneWarnings.length > 0 && (
        <div className="space-y-1.5">
          {report.crossSceneWarnings.map((w, i) => (
            <div
              key={i}
              className="rounded-[6px] border border-studio-amber/30 bg-studio-amber/10 px-2.5 py-2 text-[11px] text-studio-amber flex items-start gap-2"
            >
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span className="leading-snug">{w}</span>
            </div>
          ))}
        </div>
      )}

      {/* Flagged Scenes or All Clear */}
      {report.flaggedScenes.length === 0 ? (
        report.pendingCount === report.scenes.length && report.scenes.length > 0 ? (
          <div className="text-[11px] text-studio-subtle py-1">
            Consistency checks activate as each scene clip is generated.
          </div>
        ) : (
          <div className="rounded-[6px] border border-studio-emerald/25 bg-studio-emerald/10 px-2.5 py-2 text-[11px] text-studio-emerald flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            <span>Every generated clip matches its script line &amp; {report.rubric.label} rubric.</span>
          </div>
        )
      ) : (
        <div className="space-y-1.5">
          <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
            Flagged scenes ({report.flaggedScenes.length})
          </div>
          {report.flaggedScenes.slice(0, compact ? 3 : 8).map((sc) => (
            <div
              key={sc.sceneId}
              className="rounded-[6px] border border-studio-border bg-studio-bg p-2 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold text-studio-text">
                  Scene {String(sc.sceneNumber).padStart(2, "0")}
                </span>
                <StatusBadge tone={toneForVerdict(sc.verdict)}>
                  {sc.compositeScore ?? "—"}% · {sc.suggestedAction}
                </StatusBadge>
              </div>
              <p className="text-[10px] text-studio-muted leading-snug line-clamp-2">
                {sc.reasons[0]}
              </p>
              <div className="flex items-center gap-1.5">
                {onSelectScene && (
                  <button
                    type="button"
                    onClick={() => onSelectScene(sc.sceneId)}
                    className="inline-flex items-center gap-1 rounded-[5px] border border-studio-borderStrong bg-studio-panel2 px-2 py-0.5 text-[10px] font-medium text-studio-text hover:bg-studio-elevated"
                  >
                    <Eye className="h-2.5 w-2.5" />
                    Inspect
                  </button>
                )}
                {onRegenerateScene && sc.verdict === "mismatch" && (
                  <button
                    type="button"
                    onClick={() => onRegenerateScene(sc.sceneId)}
                    className="inline-flex items-center gap-1 rounded-[5px] border border-[#7C6AE6]/40 bg-[#7C6AE6]/15 px-2 py-0.5 text-[10px] font-medium text-[#DED8FF] hover:bg-[#7C6AE6]/25"
                  >
                    <RotateCcw className="h-2.5 w-2.5" />
                    Regenerate
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Niche Expectations Checklist */}
      {!compact && (
        <div className="pt-2 border-t border-studio-border space-y-1">
          <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
            {report.rubric.label} rules
          </div>
          {report.rubric.expectations.map((rule, i) => (
            <div key={i} className="text-[10px] text-studio-muted flex items-center gap-1.5">
              <span className="h-1 w-1 rounded-full bg-[#7C6AE6] shrink-0" />
              <span>{rule}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
