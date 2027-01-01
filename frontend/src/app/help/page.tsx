"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  CheckSquare,
  ChevronDown,
  Clapperboard,
  Compass,
  HelpCircle,
  ShieldCheck,
  Sparkles,
  Youtube,
} from "lucide-react";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { SearchInput } from "@/components/ui/SearchInput";
import { SurfaceCard } from "@/components/ui/Card";

interface GuideSection {
  id: string;
  category: string;
  title: string;
  summary: string;
  steps: string[];
  link?: { href: string; label: string };
}

const GUIDES: GuideSection[] = [
  {
    id: "flow",
    category: "Quick Start",
    title: "The 5-Stage Autonomous Shorts Flow",
    summary: "How YTBAT turns one idea into a verified, ready-to-publish YouTube Short.",
    steps: [
      "Pitch Next Short (or pick an idea in Discover Topics) — the studio researches credible sources, checks originality against past uploads, and drafts a spoken script.",
      "Review & edit the script in Overview — click Approve Script & Auto-Produce when the hook and facts look right.",
      "The studio plans scenes, sources visuals, generates narration, mixes royalty-free music with sidechain ducking, burns safe-zone captions, and runs quality checks.",
      "Open Production Studio anytime to preview Scene 01–N, check visual-to-narration match scores, swap clips, or re-render.",
      "Send the approved cut through the mandatory two-stage gate in Review Queue: Private Upload first, then explicit Public Release or Scheduled Drop.",
    ],
    link: { href: "/", label: "Go to Overview" },
  },
  {
    id: "freemode",
    category: "Budget & AI Engine",
    title: "Understanding Free Mode & AI Model Pool Rotation",
    summary: "Keep production costs at $0.00 until you explicitly opt into paid services.",
    steps: [
      "FREE MODE ACTIVE means the monthly spend cap is $0.00 and Paid API calls are disabled.",
      "Text research, scripting, and storyboarding rotate across available free-tier Gemini models automatically. If one hits a temporary rate limit, the pool switches to the next ready model.",
      "Voice narration defaults to unlimited local Kokoro-82M Studio Neural voices (Michael, Fenrir, Heart, George, and more) with automatic punctuation pacing and Edge Neural fallback.",
      "Visuals are produced in 100% original zero-stock mode using 3-layer animated motion graphics matching your niche style (Vox, Kurzgesagt, editorial documentary, and more). You can also swap any scene with custom uploads or regenerate it in Production Studio.",
    ],
    link: { href: "/settings", label: "Open Studio Settings" },
  },
  {
    id: "publishing",
    category: "YouTube Publishing",
    title: "Connecting YouTube & Mandatory Two-Stage Publishing",
    summary: "Nothing is ever published publicly without your separate, explicit approval.",
    steps: [
      "Connect your channel with Google OAuth from Review Queue or Publishing Calendar.",
      "Stage 1 (Private Upload Approval): inspect the final 9:16 preview, choose a cover frame, verify title/description/tags, synthetic-media disclosure, policy scan, and music licenses, then click Approve & Upload Privately.",
      "YouTube processes the private upload and runs its own automated HD and copyright checks.",
      "Stage 2 (Public Release Approval): unlocks only after YouTube processing succeeds. Watch the processed version, then choose Publish Publicly Now or Schedule Drop Time.",
    ],
    link: { href: "/review", label: "Open Review Queue" },
  },
  {
    id: "editing",
    category: "Creative Editing",
    title: "Editing Scenes, Captions, Voices & Music Licenses",
    summary: "Make targeted creative fixes without re-running the entire pipeline.",
    steps: [
      "In Production Studio, click any scene thumbnail or timeline clip to open the Scene Inspector, adjust duration/motion/transition, search visual alternatives, or upload your own MP4/WebM/PNG/JPG clip (up to 50 MB).",
      "Switch to Script & Captions to adjust spoken lines or word-timed caption text. Local Undo/Redo helps you safely experiment before saving.",
      "Always check the YouTube safe-zone overlay on the 9:16 preview monitor so titles and buttons never cover important visuals or captions.",
      "When picking background music, CC-BY tracks require attribution in your video description — the studio surfaces that warning before you apply the track.",
    ],
    link: { href: "/studio", label: "Open Production Studio" },
  },
  {
    id: "troubleshooting",
    category: "Troubleshooting",
    title: "Handling Pauses, Editorial Holds & Cooldowns",
    summary: "What to do if a Short pauses before completing.",
    steps: [
      "Editorial Hold: The angle scored close to a previous upload or lacked distinct commentary. Refine the working topic/angle in Production Studio or click Continue to script.",
      "Rate-limited AI model: Open Studio Settings → Free Mode & AI Engine to see cooldown timers, or click Reset Model Pool.",
      "Basic Editorial Cards warning: One or more scenes fell back to simple title cards. Open the scene in Production Studio, search visual alternatives, or upload custom media, then click Render Final Short.",
      "Failed job: Click Retry Step on the item in Overview or Production Studio. Already-completed assets are kept so you never lose progress.",
    ],
    link: { href: "/publishing", label: "Open Publishing Calendar" },
  },
];

export default function HelpPage() {
  const [query, setQuery] = useState("");
  const [openId, setOpenId] = useState<string>("flow");

  const q = query.trim().toLowerCase();
  const visible = GUIDES.filter(
    (g) => !q || `${g.category} ${g.title} ${g.summary} ${g.steps.join(" ")}`.toLowerCase().includes(q)
  );

  return (
    <div className="max-w-[1040px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Help & Guides"
        title="How to run your Shorts studio"
        subtitle="Plain-language guides covering pitching, editing, licensing, free-mode guardrails, and supervised YouTube publishing."
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { href: "/planner", icon: Compass, label: "Discover Topics", desc: "Find niche-fit ideas" },
          { href: "/studio", icon: Clapperboard, label: "Production Studio", desc: "Inspect & swap scenes" },
          { href: "/review", icon: CheckSquare, label: "Review Queue", desc: "Approve private uploads" },
          { href: "/settings", icon: ShieldCheck, label: "Free Mode", desc: "Manage spend guardrails" },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.href}
              href={card.href}
              className="studio-card p-4 hover:border-studio-borderStrong transition-colors space-y-1.5"
            >
              <Icon className="h-4 w-4 text-studio-accent" />
              <div className="text-[13px] font-semibold text-studio-text">{card.label}</div>
              <div className="text-[11px] text-studio-muted">{card.desc}</div>
            </Link>
          );
        })}
      </div>

      <SearchInput
        value={query}
        onChange={setQuery}
        placeholder="Search guides (e.g. safe zone, CC-BY, private upload, cooldown)..."
        ariaLabel="Search help guides"
      />

      <div className="space-y-2.5">
        {visible.length === 0 ? (
          <SurfaceCard padded className="text-center text-[13px] text-studio-muted">
            No help topics matched &ldquo;{query}&rdquo;. Try searching for &ldquo;YouTube&rdquo;, &ldquo;music&rdquo;, or &ldquo;script&rdquo;.
          </SurfaceCard>
        ) : (
          visible.map((guide) => {
            const expanded = openId === guide.id || Boolean(q);
            return (
              <SurfaceCard key={guide.id} className="overflow-hidden">
                <button
                  type="button"
                  onClick={() => setOpenId((cur) => (cur === guide.id ? "" : guide.id))}
                  aria-expanded={expanded}
                  className="w-full px-5 py-4 flex items-center justify-between gap-4 text-left hover:bg-studio-panel2/50 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="text-[11px] font-medium text-studio-accent">{guide.category}</div>
                    <h2 className="text-[15px] font-semibold text-studio-text mt-0.5">{guide.title}</h2>
                    <p className="text-[12px] text-studio-muted mt-0.5">{guide.summary}</p>
                  </div>
                  <ChevronDown
                    className={`h-4 w-4 text-studio-subtle shrink-0 transition-transform ${
                      expanded ? "rotate-180" : ""
                    }`}
                  />
                </button>
                {expanded && (
                  <div className="px-5 pb-5 pt-1 border-t border-studio-border space-y-3">
                    <ol className="space-y-2 list-decimal list-inside text-[13px] text-studio-muted leading-relaxed">
                      {guide.steps.map((step, i) => (
                        <li key={i} className="pl-1">
                          <span className="text-studio-text/90">{step}</span>
                        </li>
                      ))}
                    </ol>
                    {guide.link && (
                      <div className="pt-1">
                        <Link href={guide.link.href} className="studio-btn text-[12px]">
                          {guide.link.label} →
                        </Link>
                      </div>
                    )}
                  </div>
                )}
              </SurfaceCard>
            );
          })
        )}
      </div>

      <SurfaceCard padded className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="h-9 w-9 rounded-[8px] bg-studio-panel2 border border-studio-border flex items-center justify-center text-studio-accent shrink-0">
            <Youtube className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[13px] font-semibold text-studio-text">Human-supervised guarantee</div>
            <p className="text-[12px] text-studio-muted mt-0.5">
              YTBAT never publishes a Short publicly without your explicit Stage 2 approval inside Review Queue.
            </p>
          </div>
        </div>
        <Link href="/review" className="studio-btn-primary text-[12px]">
          <Sparkles className="h-3.5 w-3.5" />
          <span>Open Review Queue</span>
        </Link>
      </SurfaceCard>

      <div className="text-[11px] text-studio-subtle flex items-center gap-1.5 pb-2">
        <HelpCircle className="h-3.5 w-3.5" />
        <span>All controls inside YTBAT connect directly to verified local and YouTube Data API endpoints.</span>
      </div>
    </div>
  );
}
