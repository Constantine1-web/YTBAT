"use client";

import React from "react";
import { Sparkles } from "lucide-react";
import { Button } from "@/components/ui/Button";

interface QuickPitchPanelProps {
  seedTheme: string;
  onSeedThemeChange: (val: string) => void;
  onPitch: () => void;
  busy?: boolean;
  niche?: string | null;
}

export function QuickPitchPanel({
  seedTheme,
  onSeedThemeChange,
  onPitch,
  busy = false,
  niche,
}: QuickPitchPanelProps) {
  return (
    <section className="studio-card p-4 sm:p-5 border-studio-borderStrong bg-studio-surface space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-[14px] font-semibold text-studio-text">Create your next Short</h2>
          <p className="text-[12px] text-studio-muted mt-0.5">
            Leave blank and YTBAT picks a timely angle using your channel insights
            {niche ? ` for ${niche}` : ""}, or steer it with a specific topic below.
          </p>
        </div>
      </div>

      <div className="flex flex-col sm:flex-row gap-2.5">
        <input
          value={seedTheme}
          onChange={(e) => onSeedThemeChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !busy) onPitch();
          }}
          placeholder="Optional topic, question, or theme..."
          aria-label="Optional topic or theme"
          className="studio-input flex-1"
        />
        <Button
          variant="primary"
          size="md"
          loading={busy}
          onClick={onPitch}
          icon={<Sparkles className="h-4 w-4" />}
          className="shrink-0"
        >
          {busy ? "Starting..." : "Pitch Next Short"}
        </Button>
      </div>
    </section>
  );
}
