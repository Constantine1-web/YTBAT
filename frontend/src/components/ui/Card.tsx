"use client";

import React from "react";

interface SurfaceCardProps extends React.HTMLAttributes<HTMLElement> {
  children: React.ReactNode;
  as?: "div" | "section" | "article";
  padded?: boolean;
}

export function SurfaceCard({
  children,
  as = "section",
  padded = false,
  className = "",
  ...rest
}: SurfaceCardProps) {
  const Tag = as;
  return (
    <Tag className={`studio-card ${padded ? "p-5" : ""} ${className}`} {...rest}>
      {children}
    </Tag>
  );
}

export function InsetCard({
  children,
  className = "",
  ...rest
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={`studio-subcard ${className}`} {...rest}>
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
  className = "",
}: {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex flex-wrap items-start justify-between gap-3 ${className}`}>
      <div className="min-w-0">
        <h2 className="text-[15px] font-semibold tracking-tight text-studio-text">{title}</h2>
        {subtitle && <p className="text-[12px] text-studio-muted mt-0.5 leading-relaxed">{subtitle}</p>}
      </div>
      {action && <div className="shrink-0 flex items-center gap-2">{action}</div>}
    </div>
  );
}
