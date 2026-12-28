"use client";

import React from "react";

export function SkeletonBlock({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded-[8px] bg-studio-panel2 ${className}`} aria-hidden="true" />;
}

export function CardSkeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="studio-card p-5 space-y-3" aria-busy="true" aria-label="Loading">
      <SkeletonBlock className="h-4 w-1/3" />
      {Array.from({ length: lines }).map((_, idx) => (
        <SkeletonBlock key={idx} className={`h-3 ${idx === lines - 1 ? "w-2/3" : "w-full"}`} />
      ))}
    </div>
  );
}

export function InboxSkeleton() {
  return (
    <div className="space-y-2.5" aria-busy="true" aria-label="Loading queue">
      {[0, 1, 2].map((i) => (
        <div key={i} className="studio-subcard p-3.5 flex gap-3">
          <SkeletonBlock className="h-16 w-10 shrink-0" />
          <div className="flex-1 space-y-2">
            <SkeletonBlock className="h-3 w-24" />
            <SkeletonBlock className="h-4 w-3/4" />
            <SkeletonBlock className="h-3 w-1/2" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function StudioSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading studio">
      <SkeletonBlock className="h-16 w-full rounded-[12px]" />
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <SkeletonBlock className="xl:col-span-4 h-[560px] rounded-[12px]" />
        <SkeletonBlock className="xl:col-span-4 h-[560px] rounded-[12px]" />
        <SkeletonBlock className="xl:col-span-4 h-[560px] rounded-[12px]" />
      </div>
      <SkeletonBlock className="h-48 w-full rounded-[12px]" />
    </div>
  );
}
