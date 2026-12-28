"use client";

import React, { useEffect } from "react";
import { X } from "lucide-react";

interface SideDrawerProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  widthClass?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export function SideDrawer({
  open,
  onClose,
  title,
  subtitle,
  widthClass = "max-w-md",
  children,
  footer,
}: SideDrawerProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
      <div className="fixed inset-0 bg-black/65" onClick={onClose} aria-hidden="true" />
      <div
        className={`relative z-10 w-full ${widthClass} h-full flex flex-col border-l border-studio-borderStrong bg-studio-surface shadow-2xl`}
      >
        <div className="px-5 py-4 border-b border-studio-border flex items-start justify-between gap-3 shrink-0">
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold text-studio-text truncate">{title}</h2>
            {subtitle && <p className="text-[12px] text-studio-muted mt-0.5">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="p-1.5 rounded-[8px] text-studio-subtle hover:text-studio-text hover:bg-studio-panel2 shrink-0"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
        {footer && (
          <div className="px-5 py-3.5 border-t border-studio-border bg-studio-panel2/60 flex flex-wrap items-center justify-end gap-2 shrink-0">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
