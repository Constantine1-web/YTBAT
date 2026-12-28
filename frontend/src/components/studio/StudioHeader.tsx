"use client";

import React from "react";
import { CheckSquare, Redo2, RefreshCw, Sparkles, Undo2 } from "lucide-react";
import { formatShortTime, getPlainStatus } from "@/lib/status";

interface StudioHeaderProps {
  production: Record<string, any>;
  allProductions: Array<Record<string, any>>;
  channelName?: string | null;
  effectiveDurationSec: number;
  scenesCount: number;
  renderIsStale: boolean;
  isRunning: boolean;
  isStoryboardCheckpoint: boolean;
  isScriptCheckpoint?: boolean;
  dirtyLabel: string;
  canUndo: boolean;
  canRedo: boolean;
  busy: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onSwitchProduction: (id: string) => void;
  onAiOptimize: () => void;
  onRenderOrApproveStoryboard: () => void;
  onOpenReview?: () => void;
}

export function StudioHeader({
  production,
  allProductions,
  effectiveDurationSec,
  scenesCount,
  renderIsStale,
  isRunning,
  isStoryboardCheckpoint,
  isScriptCheckpoint = false,
  dirtyLabel,
  canUndo,
  canRedo,
  busy,
  onUndo,
  onRedo,
  onSwitchProduction,
  onAiOptimize,
  onRenderOrApproveStoryboard,
  onOpenReview,
}: StudioHeaderProps) {
  const plain = getPlainStatus(production.state, { pausedReason: production.paused_reason });
  const dotColor =
    plain.tone === "green"
      ? "bg-[#2CE5A0]"
      : plain.tone === "red"
        ? "bg-[#EF4444]"
        : plain.tone === "yellow"
          ? "bg-[#F59E0B]"
          : plain.tone === "blue"
            ? "bg-[#60A5FA]"
            : "bg-[#F5F5F7]";

  const isReviewReady =
    production.state === "AWAITING_PRODUCTION_APPROVAL" ||
    production.state === "AWAITING_PUBLICATION_APPROVAL";

  return (
    <div className="h-10 shrink-0 bg-[#141417] border-b border-[#242429] px-3 flex items-center justify-between gap-2">
      {/* Left: Project Switcher + Live Status Dot + Spec */}
      <div className="flex items-center gap-2 min-w-0">
        {allProductions.length > 1 ? (
          <select
            aria-label="Switch Short project"
            value={production.id}
            onChange={(e) => onSwitchProduction(e.target.value)}
            className="bg-transparent text-[13px] font-semibold text-[#F5F5F7] focus:outline-none max-w-[200px] sm:max-w-[280px] truncate cursor-pointer pr-1"
          >
            {allProductions.map((p) => (
              <option key={p.id} value={p.id} className="bg-[#141417] text-[#F5F5F7]">
                {p.title}
              </option>
            ))}
          </select>
        ) : (
          <h1 className="text-[13px] font-semibold text-[#F5F5F7] truncate max-w-[240px]">
            {production.title}
          </h1>
        )}

        <span className="h-3.5 w-px bg-[#242429] shrink-0" aria-hidden="true" />

        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#A1A1AA] whitespace-nowrap">
          <span className={`h-1.5 w-1.5 rounded-full ${dotColor} ${isRunning ? "animate-pulse" : ""}`} />
          <span>{plain.label}</span>
        </span>

        {renderIsStale && (
          <span className="hidden lg:inline-flex text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#F59E0B]/15 text-[#F59E0B]">
            Stale cut
          </span>
        )}

        <span className="hidden xl:inline text-[11px] font-mono text-[#71717A] whitespace-nowrap">
          9:16 · {formatShortTime(effectiveDurationSec)} · {scenesCount} scenes
        </span>

        <span
          className={`hidden xl:inline text-[11px] whitespace-nowrap ${
            dirtyLabel === "Unsaved edits" ? "text-[#F59E0B]" : "text-[#71717A]"
          }`}
        >
          · {dirtyLabel}
        </span>
      </div>

      {/* Right: Undo/Redo + AI Optimize + Render + Primary Review/Publish */}
      <div className="flex items-center gap-1.5 shrink-0">
        <div className="hidden sm:flex items-center gap-0.5 mr-1">
          <button
            type="button"
            disabled={!canUndo}
            onClick={onUndo}
            title="Undo"
            aria-label="Undo"
            className="h-6 w-6 rounded-[4px] flex items-center justify-center text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#23232A] disabled:opacity-30"
          >
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={!canRedo}
            onClick={onRedo}
            title="Redo"
            aria-label="Redo"
            className="h-6 w-6 rounded-[4px] flex items-center justify-center text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#23232A] disabled:opacity-30"
          >
            <Redo2 className="h-3.5 w-3.5" />
          </button>
        </div>

        <button
          type="button"
          disabled={busy || scenesCount === 0}
          onClick={onAiOptimize}
          className="hidden md:inline-flex items-center gap-1 rounded-[5px] border border-[#2C2C34] bg-[#1B1B20] px-2 py-1 text-[11px] font-medium text-[#F5F5F7] hover:bg-[#23232A] disabled:opacity-40"
        >
          <Sparkles className="h-3 w-3" />
          <span>AI Optimize</span>
        </button>

        {!isScriptCheckpoint && (
          <button
            type="button"
            disabled={busy || isRunning}
            onClick={onRenderOrApproveStoryboard}
            className={`inline-flex items-center gap-1 rounded-[5px] px-2.5 py-1 text-[11px] font-medium transition-colors disabled:opacity-40 ${
              isReviewReady
                ? "border border-[#2C2C34] bg-[#1B1B20] text-[#F5F5F7] hover:bg-[#23232A]"
                : "bg-[#F5F5F7] text-[#0E0E10] font-semibold hover:bg-white"
            }`}
          >
            <RefreshCw className={`h-3 w-3 ${isRunning ? "animate-spin" : ""}`} />
            <span>
              {isStoryboardCheckpoint ? "Generate Short" : renderIsStale ? "Re-Render Cut" : "Render Final"}
            </span>
          </button>
        )}

        {onOpenReview && (
          <button
            type="button"
            onClick={onOpenReview}
            className={`inline-flex items-center gap-1 rounded-[5px] px-2.5 py-1 text-[11px] font-semibold transition-colors ${
              isReviewReady
                ? "bg-[#F5F5F7] text-[#0E0E10] hover:bg-white"
                : "border border-[#2C2C34] bg-[#1B1B20] text-[#F5F5F7] hover:bg-[#23232A]"
            }`}
          >
            <CheckSquare className="h-3 w-3" />
            <span className="hidden sm:inline">{isReviewReady ? "Review & Publish" : "Publish"}</span>
          </button>
        )}
      </div>
    </div>
  );
}
