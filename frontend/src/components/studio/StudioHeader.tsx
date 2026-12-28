"use client";

import React from "react";
import Link from "next/link";
import { ArrowLeft, CheckSquare, Redo2, RefreshCw, Sparkles, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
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
  dirtyLabel: string;
  canUndo: boolean;
  canRedo: boolean;
  busy: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onSwitchProduction: (id: string) => void;
  onAiOptimize: () => void;
  onRenderOrApproveStoryboard: () => void;
}

export function StudioHeader({
  production,
  allProductions,
  channelName,
  effectiveDurationSec,
  scenesCount,
  renderIsStale,
  isRunning,
  isStoryboardCheckpoint,
  dirtyLabel,
  canUndo,
  canRedo,
  busy,
  onUndo,
  onRedo,
  onSwitchProduction,
  onAiOptimize,
  onRenderOrApproveStoryboard,
}: StudioHeaderProps) {
  const plain = getPlainStatus(production.state, { pausedReason: production.paused_reason });

  return (
    <header className="studio-card px-4 py-3 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3 min-w-0 flex-1">
        <Link href="/studio" className="studio-btn !py-1.5 !px-2.5 text-[12px] shrink-0">
          <ArrowLeft className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Projects</span>
        </Link>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {allProductions.length > 1 ? (
              <select
                aria-label="Switch Short project"
                value={production.id}
                onChange={(e) => onSwitchProduction(e.target.value)}
                className="bg-transparent text-[15px] font-semibold text-studio-text focus:outline-none max-w-[260px] sm:max-w-[340px] truncate cursor-pointer"
              >
                {allProductions.map((p) => (
                  <option key={p.id} value={p.id} className="bg-studio-surface text-studio-text">
                    {p.title}
                  </option>
                ))}
              </select>
            ) : (
              <h1 className="text-[15px] font-semibold text-studio-text truncate">{production.title}</h1>
            )}
            <StatusBadge tone={plain.tone} dot pulse={isRunning}>
              {plain.label}
            </StatusBadge>
            {renderIsStale && <StatusBadge tone="yellow">Needs re-render</StatusBadge>}
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-studio-muted mt-0.5">
            {channelName && <span className="truncate max-w-[160px]">{channelName}</span>}
            {channelName && <span>·</span>}
            <span>9:16 Short</span>
            <span>·</span>
            <span className="tabular-nums">{formatShortTime(effectiveDurationSec)}</span>
            <span>·</span>
            <span>{scenesCount} scenes</span>
            <span>·</span>
            <span className={dirtyLabel === "Unsaved edits" ? "text-studio-amber font-medium" : "text-studio-emerald"}>
              {dirtyLabel}
            </span>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 shrink-0">
        {/* Local Undo / Redo for unsaved edits */}
        <div className="hidden sm:flex items-center rounded-[8px] border border-studio-border bg-studio-panel2 p-0.5">
          <button
            type="button"
            disabled={!canUndo}
            onClick={onUndo}
            title="Undo last local edit"
            aria-label="Undo"
            className="p-1.5 rounded-[6px] text-studio-muted hover:text-studio-text hover:bg-studio-elevated disabled:opacity-35 disabled:cursor-not-allowed"
          >
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={!canRedo}
            onClick={onRedo}
            title="Redo local edit"
            aria-label="Redo"
            className="p-1.5 rounded-[6px] text-studio-muted hover:text-studio-text hover:bg-studio-elevated disabled:opacity-35 disabled:cursor-not-allowed"
          >
            <Redo2 className="h-3.5 w-3.5" />
          </button>
        </div>

        <Button
          size="sm"
          disabled={busy || scenesCount === 0}
          onClick={onAiOptimize}
          icon={<Sparkles className="h-3.5 w-3.5 text-studio-accent" />}
          className="hidden md:inline-flex"
        >
          AI Optimize
        </Button>

        <Button
          variant="primary"
          size="sm"
          loading={busy}
          disabled={isRunning}
          onClick={onRenderOrApproveStoryboard}
          icon={
            isStoryboardCheckpoint ? (
              <Sparkles className="h-3.5 w-3.5" />
            ) : (
              <RefreshCw className={`h-3.5 w-3.5 ${isRunning ? "animate-spin" : ""}`} />
            )
          }
        >
          {isStoryboardCheckpoint
            ? "Generate Short"
            : renderIsStale
              ? "AI Render Final Short"
              : "AI Render Final Short"}
        </Button>

        <Link href="/review" className="studio-btn !py-1.5 !px-3 text-[12px]">
          <CheckSquare className="h-3.5 w-3.5 text-studio-emerald" />
          <span className="hidden sm:inline">Review</span>
        </Link>
      </div>
    </header>
  );
}
