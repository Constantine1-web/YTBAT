import type { MusicTrackItem } from "./types";

export type PlainTone = "green" | "purple" | "yellow" | "blue" | "red" | "neutral";

export interface PlainStatusInfo {
  label: string;
  tone: PlainTone;
  stepIndex: number; // 1..5 workflow phase
  hint: string;
  progressPct: number; // 0..100
}

export function getBadgeClasses(tone: PlainTone): string {
  switch (tone) {
    case "green":
      return "bg-[#4DD4A2]/12 text-[#4DD4A2] border-[#4DD4A2]/30";
    case "purple":
      return "bg-[#7C6AE6]/16 text-[#D8D1FF] border-[#7C6AE6]/35";
    case "yellow":
      return "bg-[#EBB866]/12 text-[#EBB866] border-[#EBB866]/30";
    case "blue":
      return "bg-[#76B9F5]/12 text-[#76B9F5] border-[#76B9F5]/30";
    case "red":
      return "bg-[#E87A88]/12 text-[#E87A88] border-[#E87A88]/30";
    case "neutral":
    default:
      return "bg-[#1B1E27] text-[#A6AAB8] border-[#323746]";
  }
}

/**
 * Presentation adapter translating all 22 backend ProductionState values
 * into clear, human-readable creator labels without altering the state machine.
 */
export function getPlainStatus(
  state?: string | null,
  options?: {
    pausedReason?: string | null;
    scheduledAt?: string | null;
    isScriptTab?: boolean;
  }
): PlainStatusInfo {
  const s = (state || "").toUpperCase();
  const reason = (options?.pausedReason || "").toLowerCase();

  switch (s) {
    case "IDEA_CREATED":
      return {
        label: "New Pitch",
        tone: "blue",
        stepIndex: 1,
        hint: "Queued to gather credible sources.",
        progressPct: 8,
      };
    case "RESEARCHING":
      return {
        label: "Researching Facts",
        tone: "blue",
        stepIndex: 2,
        hint: "Cross-referencing credible primary sources.",
        progressPct: 20,
      };
    case "EDITORIAL_EVALUATION":
      return {
        label: "Checking Originality",
        tone: "blue",
        stepIndex: 2,
        hint: "Comparing angle against past uploads.",
        progressPct: 30,
      };
    case "SCRIPT_DEVELOPMENT":
      return {
        label: options?.isScriptTab || reason.includes("script") ? "Script Ready for Review" : "Writing Script",
        tone: "purple",
        stepIndex: 2,
        hint: "Drafting hook, story beats, and spoken cadence.",
        progressPct: 40,
      };
    case "STORYBOARD_GENERATION":
      return {
        label: "Planning Storyboard",
        tone: "purple",
        stepIndex: 3,
        hint: "Mapping visual scenes, camera motion, and pacing.",
        progressPct: 50,
      };
    case "MEDIA_GENERATION":
      return {
        label: "Finding Matching Visuals",
        tone: "purple",
        stepIndex: 3,
        hint: "Sourcing and verifying visuals for each scene.",
        progressPct: 62,
      };
    case "AUDIO_PRODUCTION":
      return {
        label: "Preparing Narration",
        tone: "purple",
        stepIndex: 3,
        hint: "Synthesizing voiceover and mixing licensed music.",
        progressPct: 74,
      };
    case "VIDEO_EDITING":
      return {
        label: "Rendering Final Video",
        tone: "purple",
        stepIndex: 3,
        hint: "Assembling 9:16 Short, transitions, and captions.",
        progressPct: 85,
      };
    case "QUALITY_ASSURANCE":
      return {
        label: "Running Quality Checks",
        tone: "purple",
        stepIndex: 4,
        hint: "Inspecting framing, audio balance, and policy safety.",
        progressPct: 92,
      };
    case "AWAITING_PRODUCTION_APPROVAL":
      return {
        label: "Ready to Preview",
        tone: "green",
        stepIndex: 4,
        hint: "Watch the final cut before private YouTube upload.",
        progressPct: 100,
      };
    case "APPROVED_FOR_UPLOAD":
      return {
        label: "Queued for Private Upload",
        tone: "purple",
        stepIndex: 5,
        hint: "Sending approved video privately to YouTube.",
        progressPct: 94,
      };
    case "UPLOADED_AS_PRIVATE":
      return {
        label: "Uploaded Privately",
        tone: "yellow",
        stepIndex: 5,
        hint: "Private on YouTube. Waiting for processing check.",
        progressPct: 96,
      };
    case "YOUTUBE_PROCESSING":
      return {
        label: "Processing on YouTube",
        tone: "blue",
        stepIndex: 5,
        hint: "YouTube is finishing HD checks before release.",
        progressPct: 98,
      };
    case "AWAITING_PUBLICATION_APPROVAL":
      return {
        label: "Ready to Publish",
        tone: "green",
        stepIndex: 5,
        hint: "Processed on YouTube. Choose publish or schedule.",
        progressPct: 100,
      };
    case "PUBLICATION_APPROVED":
      return options?.scheduledAt
        ? {
            label: "Scheduled",
            tone: "purple",
            stepIndex: 5,
            hint: "Scheduled for your chosen release slot.",
            progressPct: 100,
          }
        : {
            label: "Publishing to YouTube",
            tone: "purple",
            stepIndex: 5,
            hint: "Finalizing public visibility on YouTube.",
            progressPct: 99,
          };
    case "SCHEDULED":
      return {
        label: "Scheduled",
        tone: "purple",
        stepIndex: 5,
        hint: "Queued for automatic release at your drop time.",
        progressPct: 100,
      };
    case "PUBLISHED":
      return {
        label: "Live on YouTube",
        tone: "green",
        stepIndex: 5,
        hint: "Publicly live on your connected channel.",
        progressPct: 100,
      };
    case "AWAITING_OWNER_ACTION":
      if (options?.isScriptTab || reason.includes("script") || reason.includes("storyboard")) {
        return {
          label: "Script Ready for Review",
          tone: "purple",
          stepIndex: 2,
          hint: "Waiting for your editorial approval to continue.",
          progressPct: 42,
        };
      }
      return {
        label: "Attention Needed",
        tone: "yellow",
        stepIndex: 2,
        hint: "One step paused for your quick decision.",
        progressPct: 45,
      };
    case "FAILED":
      return {
        label: "Attention Needed",
        tone: "red",
        stepIndex: 3,
        hint: "A step encountered an error and can be retried.",
        progressPct: 50,
      };
    case "PAUSED":
      return {
        label: "Attention Needed",
        tone: "yellow",
        stepIndex: 3,
        hint: "Paused and ready to resume when you choose.",
        progressPct: 50,
      };
    case "BUDGET_EXCEEDED":
      return {
        label: "Attention Needed",
        tone: "yellow",
        stepIndex: 3,
        hint: "Spend cap prevented a paid API request.",
        progressPct: 50,
      };
    case "CANCELLED":
      return {
        label: "Archived",
        tone: "neutral",
        stepIndex: 1,
        hint: "Dismissed from your active queue.",
        progressPct: 0,
      };
    default:
      return {
        label: "In Progress",
        tone: "neutral",
        stepIndex: 3,
        hint: "Working through the production pipeline.",
        progressPct: 50,
      };
  }
}

export function getActiveStepProgress(state?: string | null): { label: string; pct: number; hint: string } {
  const info = getPlainStatus(state);
  return { label: info.label, pct: info.progressPct, hint: info.hint };
}

export function getMediaOriginPlain(tier?: string | null): { label: string; tone: PlainTone } {
  const t = (tier || "").toLowerCase();
  if (t.includes("ai_video") || t.includes("ai_image") || t === "ai_generated") {
    return { label: "Original AI Art", tone: "purple" };
  }
  if (t.includes("photo") || t.includes("image")) {
    return { label: "Archive Image", tone: "blue" };
  }
  if (t.includes("stock_video") || t.includes("stock")) {
    return { label: "Stock Clip", tone: "green" };
  }
  if (t.includes("upload")) {
    return { label: "Your Upload", tone: "green" };
  }
  if (t.includes("fallback") || t.includes("card")) {
    return { label: "Editorial Card", tone: "yellow" };
  }
  return { label: "Visual Asset", tone: "neutral" };
}

export function getIdeaSourcePlain(sourceType?: string | null): {
  label: string;
  tone: PlainTone;
  bucket: "trending" | "evergreen" | "audience" | "saved";
} {
  const s = (sourceType || "").toLowerCase();
  if (s.includes("sequel") || s.includes("comment") || s.includes("audience")) {
    return { label: "Audience Question", tone: "purple", bucket: "audience" };
  }
  if (s.includes("trend") || s.includes("news")) {
    return { label: "Trending", tone: "blue", bucket: "trending" };
  }
  if (s === "manual") {
    return { label: "Saved Idea", tone: "green", bucket: "saved" };
  }
  return { label: "Evergreen", tone: "neutral", bucket: "evergreen" };
}

export function getMusicLicenseInfo(track?: Partial<MusicTrackItem> | null): {
  licenseName: string;
  licensorName: string;
  sourceType: string;
  requiresAttribution: boolean;
  attributionText: string | null;
} {
  const licenseName = track?.rights?.license_name || track?.license_name || "Rights recorded";
  const licensorName = track?.rights?.licensor_name || track?.licensor_name || "Verified source";
  const sourceType = track?.rights?.source_type || track?.source_type || "";
  const lower = licenseName.toLowerCase();
  const explicitAttr = Boolean(track?.rights?.attribution_required ?? track?.attribution_required);
  const inferredAttr = lower.includes("cc-by") || lower.includes("cc by") || lower.includes("attribution");
  return {
    licenseName,
    licensorName,
    sourceType,
    requiresAttribution: explicitAttr || inferredAttr,
    attributionText: track?.rights?.attribution_text || track?.attribution_text || null,
  };
}

export function formatShortTime(sec?: number | null): string {
  const safe = Math.max(0, Math.round(Number(sec) || 0));
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function formatDurationShort(sec?: number | null): string {
  if (sec == null || Number.isNaN(Number(sec)) || Number(sec) <= 0) return "—";
  return `${Math.round(Number(sec))}s`;
}

export function formatVerifiedCurrency(amount?: number | null, verified = false): string {
  if (!verified || amount == null || Number.isNaN(Number(amount))) return "—";
  return `$${Number(amount).toFixed(2)}`;
}

export function formatRelativeTime(iso?: string | null): string {
  if (!iso) return "just now";
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return "recently";
  const diffMin = Math.max(0, Math.round((Date.now() - ts) / 60000));
  if (diffMin < 1) return "just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.round(diffHr / 24);
  return `${diffDay}d ago`;
}
