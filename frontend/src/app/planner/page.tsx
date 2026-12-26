"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Play, Plus, RefreshCw, Search, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";
import { getBadgeClasses, getIdeaSourcePlain } from "@/lib/status";
import type { ContentIdea } from "@/lib/types";

const ART_GRADIENTS = [
  "from-[#221A40] via-[#18152C] to-[#12111D]",
  "from-[#162C34] via-[#151D2C] to-[#12111D]",
  "from-[#2C1A33] via-[#1C1427] to-[#12111D]",
];

export default function ContentPlannerPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [ideas, setIdeas] = useState<ContentIdea[]>([]);
  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [angle, setAngle] = useState("");
  const [seedTheme, setSeedTheme] = useState("");
  const [search, setSearch] = useState("");
  const [filterTab, setFilterTab] = useState<"active" | "all" | "archived">("active");
  const [customFormOpen, setCustomFormOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadIdeas = () => {
    apiRequest<ContentIdea[]>("/api/v1/ideas")
      .then((rows) => {
        setIdeas(rows);
        setError(null);
      })
      .catch((err) => setError(err.message));
  };

  useEffect(() => {
    loadIdeas();
  }, []);

  const handleCreateIdea = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiRequest<ContentIdea>("/api/v1/ideas", {
        method: "POST",
        body: JSON.stringify({ title, topic, editorial_angle: angle || null }),
      });
      setTitle("");
      setTopic("");
      setAngle("");
      setCustomFormOpen(false);
      showToast("Custom topic added to your planner.", "success");
      loadIdeas();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to save topic idea.";
      setError(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleSuggest = async () => {
    setError(null);
    setBusy(true);
    try {
      await apiRequest<ContentIdea[]>("/api/v1/ideas/suggest", {
        method: "POST",
        body: JSON.stringify({ seed_theme: seedTheme.trim(), count: 3, use_mock: false }),
      });
      showToast(
        seedTheme.trim()
          ? `Fresh niche angles ready for "${seedTheme.trim()}".`
          : "Generated fresh topic recommendations from live trends and channel insights.",
        "success"
      );
      setSeedTheme("");
      loadIdeas();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Topic suggestion failed.";
      setError(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStartProduction = async (ideaId: string, autopilot = true) => {
    setError(null);
    setBusy(true);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=${autopilot}&use_mock=false`,
        { method: "POST" }
      );
      showToast("Moved into production queue.", "success");
      router.push(autopilot ? "/" : `/studio/${res.production_id}`);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Could not start production.";
      setError(m);
      showToast(m, "error");
      setBusy(false);
    }
  };

  const handleReject = async (ideaId: string) => {
    try {
      await apiRequest(`/api/v1/ideas/${ideaId}/reject`, { method: "POST" });
      showToast("Idea dismissed.");
      loadIdeas();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not dismiss idea.", "error");
    }
  };

  const visibleIdeas = ideas.filter((i) => {
    if (filterTab === "active" && i.status === "rejected") return false;
    if (filterTab === "archived" && i.status !== "rejected") return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return `${i.title} ${i.topic} ${i.editorial_angle || ""}`.toLowerCase().includes(q);
  });

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Research &amp; ideation studio
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">
            Find your next great angle.
          </h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Explore timely stories, evergreen explainers, and questions your audience is already asking.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses("green")}`}>
            <span className="h-1.5 w-1.5 rounded-full bg-[#42D6A0]" />
            Live trend scan ready
          </span>
        </div>
      </div>

      {error && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8]">
          {error}
        </div>
      )}

      {/* Search & Pitch Card */}
      <section className="studio-card p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-semibold text-studio-text">What should we explore?</h2>
            <p className="text-[12px] text-studio-muted">
              Give the studio a direction or let it discover strong topics tailored to your niche.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCustomFormOpen((v) => !v)}
            className="studio-btn text-[12px]"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>{customFormOpen ? "Hide custom idea form" : "Add custom topic"}</span>
          </button>
        </div>

        <div className="flex flex-col md:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-studio-subtle absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              value={seedTheme}
              onChange={(e) => setSeedTheme(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !busy) handleSuggest();
              }}
              placeholder="Enter a topic, question, or keyword (optional)..."
              className="studio-input pl-10"
            />
          </div>
          <button type="button" disabled={busy} onClick={handleSuggest} className="studio-btn-primary shrink-0">
            <Sparkles className="h-4 w-4" />
            <span>{busy ? "Generating..." : "Suggest niche topics"}</span>
          </button>
          <button type="button" onClick={loadIdeas} className="studio-btn shrink-0">
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh ideas</span>
          </button>
        </div>

        <p className="text-[11px] text-studio-subtle">
          Idea discovery combines current news, primary research signals, your channel history, and audience feedback.
        </p>

        {/* Optional Manual Topic Drawer */}
        {customFormOpen && (
          <form onSubmit={handleCreateIdea} className="studio-subcard p-4 space-y-3 mt-2">
            <div className="text-[12px] font-semibold text-studio-text">Add your own Short concept</div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Working title (e.g. Why airplane windows have a tiny hole)"
                className="studio-input"
              />
              <input
                value={angle}
                onChange={(e) => setAngle(e.target.value)}
                placeholder="Specific editorial angle (optional)"
                className="studio-input"
              />
            </div>
            <textarea
              required
              rows={2}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Briefly describe the key question or story you want the Short to answer..."
              className="studio-input"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setCustomFormOpen(false)} className="studio-btn-quiet">
                Cancel
              </button>
              <button type="submit" disabled={busy} className="studio-btn-primary">
                Save topic idea
              </button>
            </div>
          </form>
        )}
      </section>

      {/* Recommended Idea Grid */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[15px] font-semibold text-studio-text">Recommended for your channel</h2>
            <p className="text-[12px] text-studio-muted">
              Ranked by audience fit, freshness, and how distinct the angle feels.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-52">
              <Search className="h-3.5 w-3.5 text-studio-subtle absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search saved ideas..."
                className="studio-input pl-8 py-1.5 text-[12px]"
              />
            </div>
            <div className="flex items-center gap-1 rounded-[10px] border border-studio-border bg-studio-panel2 p-1">
              {(
                [
                  { id: "active", label: "Active" },
                  { id: "all", label: "All" },
                  { id: "archived", label: "Dismissed" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilterTab(tab.id)}
                  className={`rounded-[7px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    filterTab === tab.id ? "bg-[#211B3A] text-white" : "text-studio-muted hover:text-white"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {visibleIdeas.length === 0 ? (
          <div className="rounded-[12px] border border-dashed border-studio-border py-12 text-center space-y-2">
            <p className="text-[13px] font-medium text-studio-text">No ideas match right now</p>
            <p className="text-[12px] text-studio-muted">
              Click <strong className="text-studio-text">Suggest niche topics</strong> above to generate 3 fresh Short pitches.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {visibleIdeas.map((idea, index) => {
              const sourceMeta = getIdeaSourcePlain(idea.source_type);
              const artGrad = ART_GRADIENTS[index % ART_GRADIENTS.length];
              const isRejected = idea.status === "rejected";
              const isProduced = idea.status === "in_production" || idea.status === "produced";
              return (
                <article
                  key={idea.id}
                  className="rounded-[16px] border border-studio-border bg-studio-panel2 overflow-hidden flex flex-col justify-between transition-all hover:border-[#49426A]"
                >
                  <div>
                    <div className={`h-24 bg-gradient-to-br ${artGrad} border-b border-studio-border/60 p-4 flex items-end justify-between`}>
                      <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses(sourceMeta.tone)}`}>
                        {sourceMeta.label}
                      </span>
                      {idea.audience_interest_score != null && (
                        <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                          {Math.round(idea.audience_interest_score)}% niche fit
                        </span>
                      )}
                    </div>

                    <div className="p-4 space-y-2">
                      <h3 className="text-[15px] font-semibold text-studio-text leading-snug">{idea.title}</h3>
                      <p className="text-[12px] text-studio-muted leading-relaxed line-clamp-3">{idea.topic}</p>
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {idea.editorial_angle && (
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("neutral")}`}>
                            {idea.editorial_angle}
                          </span>
                        )}
                        {idea.originality_score != null && (
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("green")}`}>
                            {Math.round(idea.originality_score)}% originality
                          </span>
                        )}
                        {isProduced && (
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("purple")}`}>
                            In production
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="px-4 py-3 border-t border-studio-border/70 flex items-center justify-between gap-2 bg-studio-surface/50">
                    {!isRejected ? (
                      <>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleStartProduction(idea.id, true)}
                            className="studio-btn-primary text-[11px] py-1.5 px-3"
                          >
                            <Play className="h-3 w-3" />
                            <span>Start production</span>
                          </button>
                          <Link
                            href={`/studio`}
                            onClick={(e) => {
                              e.preventDefault();
                              handleStartProduction(idea.id, false);
                            }}
                            className="studio-btn-quiet text-[11px]"
                            title="Open manually in Production Studio"
                          >
                            Studio
                          </Link>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleReject(idea.id)}
                          aria-label={`Dismiss ${idea.title}`}
                          className="p-1.5 rounded-lg text-studio-subtle hover:text-[#FF9AA8] hover:bg-studio-panel2 transition-colors"
                        >
                          <XCircle className="h-4 w-4" />
                        </button>
                      </>
                    ) : (
                      <span className="text-[11px] text-studio-subtle">Dismissed</span>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
