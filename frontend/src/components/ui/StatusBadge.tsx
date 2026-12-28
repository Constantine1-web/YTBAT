"use client";

import React from "react";
import { getBadgeClasses, type PlainTone } from "@/lib/status";

interface StatusBadgeProps {
  tone?: PlainTone;
  children: React.ReactNode;
  dot?: boolean;
  pulse?: boolean;
  size?: "xs" | "sm";
  className?: string;
}

const DOT_COLORS: Record<PlainTone, string> = {
  green: "bg-[#65D9AF]",
  purple: "bg-[#9B83FF]",
  yellow: "bg-[#F0BD70]",
  blue: "bg-[#76B9F5]",
  red: "bg-[#F17E8F]",
  neutral: "bg-[#77788B]",
};

export function StatusBadge({
  tone = "neutral",
  children,
  dot = false,
  pulse = false,
  size = "xs",
  className = "",
}: StatusBadgeProps) {
  const sizeCls = size === "sm" ? "px-2.5 py-1 text-[11px]" : "px-2 py-0.5 text-[11px]";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium leading-none whitespace-nowrap ${getBadgeClasses(
        tone
      )} ${sizeCls} ${className}`}
    >
      {dot && (
        <span
          className={`h-1.5 w-1.5 rounded-full shrink-0 ${DOT_COLORS[tone]} ${pulse ? "animate-pulse" : ""}`}
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  );
}
