"use client";

import React from "react";
import { AlertCircle, RotateCcw, X } from "lucide-react";

interface ErrorBannerProps {
  message: string;
  onRetry?: () => void;
  onDismiss?: () => void;
}

export function ErrorBanner({ message, onRetry, onDismiss }: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="rounded-[10px] border border-[#F17E8F]/30 bg-[#F17E8F]/10 px-4 py-2.5 text-[12px] text-[#F17E8F] flex flex-wrap items-center justify-between gap-3"
    >
      <div className="flex items-start gap-2 min-w-0 flex-1">
        <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
        <span className="leading-relaxed break-words">{message}</span>
      </div>
      <div className="flex items-center gap-2 shrink-0">
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1 rounded-[6px] border border-[#F17E8F]/30 px-2.5 py-1 text-[11px] font-medium hover:bg-[#F17E8F]/20 transition-colors"
          >
            <RotateCcw className="h-3 w-3" />
            Retry
          </button>
        )}
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss error"
            className="p-1 rounded hover:bg-[#F17E8F]/20 transition-colors"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    </div>
  );
}
