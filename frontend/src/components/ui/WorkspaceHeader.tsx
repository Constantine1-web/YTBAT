"use client";

import React from "react";

interface WorkspaceHeaderProps {
  eyebrow?: string;
  title: string;
  subtitle?: string;
  meta?: React.ReactNode;
  actions?: React.ReactNode;
}

export function WorkspaceHeader({ eyebrow, title, subtitle, meta, actions }: WorkspaceHeaderProps) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 pb-1">
      <div className="min-w-0 space-y-1">
        {(eyebrow || meta) && (
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium">
            {eyebrow && <span className="uppercase tracking-[0.1em] text-studio-accent">{eyebrow}</span>}
            {eyebrow && meta && <span className="text-studio-subtle">·</span>}
            {meta && <span className="text-studio-subtle">{meta}</span>}
          </div>
        )}
        <h1 className="text-[22px] sm:text-[24px] font-semibold tracking-tight text-studio-text leading-tight">
          {title}
        </h1>
        {subtitle && <p className="text-[13px] text-studio-muted max-w-2xl leading-relaxed">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}
