"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clapperboard, Compass, Loader2, MessageSquareMore, Plus, Sparkles } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { NLEWorkspace } from "@/components/studio/NLEWorkspace";
import type { Production } from "@/lib/types";

export default function EditorHomePage() {
  const [activeId, setActiveId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<Production[]>("/api/v1/productions")
      .then((rows) => {
        const usable = rows.filter((p) => p.state !== "CANCELLED");
        // Prefer any Short waiting for review or actively producing, else newest
        const reviewFirst = usable.find(
          (p) =>
            p.state === "AWAITING_PRODUCTION_APPROVAL" ||
            p.state === "AWAITING_PUBLICATION_APPROVAL"
        );
        const activeFirst = usable.find((p) =>
          [
            "IDEA_CREATED",
            "RESEARCHING",
            "EDITORIAL_EVALUATION",
            "SCRIPT_DEVELOPMENT",
            "STORYBOARD_GENERATION",
            "MEDIA_GENERATION",
            "AUDIO_PRODUCTION",
            "VIDEO_EDITING",
            "QUALITY_ASSURANCE",
          ].includes(p.state)
        );
        const pick = reviewFirst || activeFirst || usable[0] || null;
        setActiveId(pick?.id ?? null);
        setAuthError(null);
      })
      .catch((e) => {
        setAuthError(e instanceof Error ? e.message : "Sign in to open the studio.");
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="h-full w-full flex items-center justify-center bg-[#0E0E10] text-[#A1A1AA] gap-2 text-[13px]">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span>Loading Studio Editor...</span>
      </div>
    );
  }

  if (authError) {
    return (
      <div className="h-full w-full flex items-center justify-center bg-[#0E0E10] p-6">
        <div className="max-w-sm w-full rounded-[8px] border border-[#242429] bg-[#141417] p-6 text-center space-y-3">
          <div className="mx-auto h-10 w-10 rounded-[8px] bg-[#23232A] flex items-center justify-center">
            <Clapperboard className="h-5 w-5 text-[#F5F5F7]" />
          </div>
          <h1 className="text-[16px] font-semibold text-[#F5F5F7]">Sign in to YTBAT Studio</h1>
          <p className="text-[12px] text-[#A1A1AA]">{authError}</p>
          <Link href="/login" className="studio-btn-primary w-full justify-center">
            Sign in
          </Link>
        </div>
      </div>
    );
  }

  if (activeId) {
    return <NLEWorkspace productionId={activeId} />;
  }

  // Empty Start Stage — true matte obsidian CapCut-style launch screen
  return (
    <div className="h-full w-full flex flex-col items-center justify-center bg-[#09090B] p-6 text-center">
      <div className="max-w-md space-y-5">
        <div className="mx-auto h-12 w-12 rounded-[10px] bg-[#1B1B20] border border-[#2C2C34] flex items-center justify-center">
          <Clapperboard className="h-6 w-6 text-[#F5F5F7]" />
        </div>
        <div className="space-y-1.5">
          <h1 className="text-[20px] font-semibold tracking-tight text-[#F5F5F7]">
            Your editing canvas is ready
          </h1>
          <p className="text-[13px] text-[#A1A1AA] leading-relaxed">
            Tell YTBAT what your channel is about, pick a Short idea, and we&apos;ll research, script, animate,
            caption, mix audio, and bring the finished cut right here for your review.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2.5">
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-new-short"))}
            className="studio-btn-primary"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Create First Short</span>
          </button>
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-discovery"))}
            className="studio-btn"
          >
            <MessageSquareMore className="h-3.5 w-3.5" />
            <span>Channel Discovery Q&amp;A</span>
          </button>
          <Link href="/planner" className="studio-btn">
            <Compass className="h-3.5 w-3.5" />
            <span>Browse Ideas</span>
          </Link>
        </div>
        <div className="flex items-center justify-center gap-2 text-[11px] text-[#71717A]">
          <Sparkles className="h-3 w-3" />
          <span>9:16 Shorts · $0 Free Workflow · Human review before YouTube upload</span>
        </div>
      </div>
    </div>
  );
}
