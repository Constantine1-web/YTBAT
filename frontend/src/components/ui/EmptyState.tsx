"use client";

import React from "react";

interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  compact?: boolean;
}

export function EmptyState({ icon, title, description, action, compact = false }: EmptyStateProps) {
  return (
    <div
      className={`rounded-[12px] border border-dashed border-studio-borderStrong bg-studio-panel2/30 text-center flex flex-col items-center justify-center ${
        compact ? "py-8 px-4 gap-2" : "py-12 px-6 gap-3"
      }`}
    >
      {icon && (
        <div className="h-10 w-10 rounded-[10px] border border-studio-border bg-studio-panel2 flex items-center justify-center text-studio-muted">
          {icon}
        </div>
      )}
      <div className="space-y-1 max-w-sm">
        <h3 className="text-[14px] font-semibold text-studio-text">{title}</h3>
        <p className="text-[12px] text-studio-muted leading-relaxed">{description}</p>
      </div>
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}
