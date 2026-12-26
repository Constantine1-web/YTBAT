export type PlainTone = "green" | "purple" | "yellow" | "blue" | "red" | "neutral";

export interface PlainStatusInfo {
  label: string;
  tone: PlainTone;
  stepIndex: number; // 1..5 in WorkflowStepper
  hint: string;
}

export function getBadgeClasses(tone: PlainTone): string {
  switch (tone) {
    case "green":
      return "bg-[#142B24] text-[#83EDC3] border-[#264C3F]";
    case "purple":
      return "bg-[#211B3A] text-[#C7B8FF] border-[#3D3169]";
    case "yellow":
      return "bg-[#2C2416] text-[#F2CA77] border-[#4B3C1F]";
    case "blue":
      return "bg-[#162336] text-[#92C6FF] border-[#263E5F]";
    case "red":
      return "bg-[#2F171F] text-[#FF9AA8] border-[#522432]";
    case "neutral":
    default:
      return "bg-[#1D1C29] text-[#ACA6BE] border-[#2E2C40]";
  }
}

/**
 * Single plain-language presentation map translating internal workflow state values
 * into creator-friendly labels. Keep raw states in Advanced diagnostics only.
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

  if (s === "IDEA_CREATED") {
    return {
      label: "New Pitch / Topic Idea",
      tone: "blue",
      stepIndex: 1,
      hint: "Ready to explore and research.",
    };
  }
  if (s === "RESEARCHING" || s === "EDITORIAL_EVALUATION") {
    return {
      label: "Researching Facts",
      tone: "blue",
      stepIndex: 2,
      hint: "Checking credible sources and originality.",
    };
  }
  if (s === "SCRIPT_DEVELOPMENT") {
    return {
      label: options?.isScriptTab || reason.includes("script") ? "Script Ready for Review" : "Researching Facts",
      tone: "purple",
      stepIndex: 2,
      hint: "Review the hook, story beats, and facts.",
    };
  }
  if (s === "AWAITING_OWNER_ACTION") {
    if (options?.isScriptTab || reason.includes("script") || reason.includes("storyboard")) {
      return {
        label: "Script Ready for Review",
        tone: "purple",
        stepIndex: 2,
        hint: "Waiting for your editorial green light.",
      };
    }
    return {
      label: "Attention Needed",
      tone: "yellow",
      stepIndex: 4,
      hint: "One studio step needs your quick decision.",
    };
  }
  if (
    s === "STORYBOARD_GENERATION" ||
    s === "MEDIA_GENERATION" ||
    s === "AUDIO_PRODUCTION" ||
    s === "VIDEO_EDITING" ||
    s === "QUALITY_ASSURANCE" ||
    s === "APPROVED_FOR_UPLOAD" ||
    s === "YOUTUBE_PROCESSING"
  ) {
    return {
      label: "Producing Video",
      tone: "purple",
      stepIndex: s === "YOUTUBE_PROCESSING" || s === "APPROVED_FOR_UPLOAD" ? 5 : 3,
      hint: "Assembling scenes, narration, captions, and audio balance.",
    };
  }
  if (s === "AWAITING_PRODUCTION_APPROVAL" || s === "AWAITING_PUBLICATION_APPROVAL") {
    return {
      label: "Ready to Preview",
      tone: "green",
      stepIndex: s === "AWAITING_PUBLICATION_APPROVAL" ? 5 : 4,
      hint: "Finished vertical cut is ready for your inspection.",
    };
  }
  if (s === "UPLOADED_AS_PRIVATE") {
    return {
      label: "Uploaded Privately",
      tone: "yellow",
      stepIndex: 5,
      hint: "Private on YouTube while processing completes.",
    };
  }
  if (s === "PUBLICATION_APPROVED") {
    return {
      label: options?.scheduledAt ? "Scheduled" : "Producing Video",
      tone: "purple",
      stepIndex: 5,
      hint: options?.scheduledAt ? "Scheduled for your chosen release slot." : "Completing public release.",
    };
  }
  if (s === "PUBLISHED") {
    return {
      label: "Live on YouTube",
      tone: "green",
      stepIndex: 5,
      hint: "Published on your connected YouTube channel.",
    };
  }
  if (s === "FAILED" || s === "PAUSED" || s === "BUDGET_EXCEEDED") {
    return {
      label: "Attention Needed",
      tone: s === "FAILED" ? "red" : "yellow",
      stepIndex: 4,
      hint: s === "BUDGET_EXCEEDED" ? "Spend limit prevented a paid request." : "Studio paused and ready to retry or revise.",
    };
  }
  if (s === "CANCELLED") {
    return {
      label: "Archived",
      tone: "neutral",
      stepIndex: 1,
      hint: "Dismissed from your active queue.",
    };
  }
  return {
    label: "Producing Video",
    tone: "neutral",
    stepIndex: 3,
    hint: "In progress.",
  };
}

export function getMediaOriginPlain(tier?: string | null): { label: string; tone: PlainTone } {
  const t = (tier || "").toLowerCase();
  if (t.includes("ai_video") || t === "ai_generated") {
    return { label: "AI Clip", tone: "purple" };
  }
  if (t.includes("ai_image") || t.includes("image")) {
    return { label: "Archive / AI Still", tone: "blue" };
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

export function getIdeaSourcePlain(sourceType?: string | null): { label: string; tone: PlainTone } {
  const s = (sourceType || "").toLowerCase();
  if (s.includes("sequel") || s.includes("comment")) {
    return { label: "Viewer Question", tone: "purple" };
  }
  if (s.includes("trend") || s.includes("news")) {
    return { label: "Trend & News", tone: "blue" };
  }
  if (s.includes("evergreen")) {
    return { label: "Evergreen", tone: "neutral" };
  }
  return { label: "Fresh Angle", tone: "blue" };
}

export function formatShortTime(sec?: number | null): string {
  const safe = Math.max(0, Math.round(Number(sec) || 0));
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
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
