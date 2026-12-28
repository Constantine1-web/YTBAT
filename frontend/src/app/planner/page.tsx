"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, Compass, Plus, RefreshCw, Sparkles } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { SearchInput } from "@/components/ui/SearchInput";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/Card";
import { Modal } from "@/components/ui/Modal";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { CardSkeleton } from "@/components/ui/Skeleton";
import { IdeaCard } from "@/components/planner/IdeaCard";
import { useToast } from "@/components/ui/ToastProvider";
import { getIdeaSourcePlain } from "@/lib/status";
import type { ContentIdea } from "@/lib/types";

type PlannerFilter = "all" | "trending" | "evergreen" | "audience" | "saved" | "dismissed";

export default function ContentPlannerPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [ideas, setIdeas] = useState<ContentIdea[]>([]);
  const [savedIds, setSavedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [seedTheme, setSeedTheme] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<PlannerFilter>("all");
  const [manualOpen, setManualOpen] = useState(false);

  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [angle, setAngle] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem("ytbat_saved_ideas");
      if (raw) setSavedIds(JSON.parse(raw));
    } catch {
      // ignore
    }
  }, []);

  const loadIdeas = () => {
    apiRequest<ContentIdea[]>("/api/v1/ideas")
      .then((rows) => {
        setIdeas(rows);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load topics."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadIdeas();
  }, []);

  const toggleSaveIdea = (ideaId: string) => {
    setSavedIds((prev) => {
      const next = prev.includes(ideaId) ? prev.filter((id) => id !== ideaId) : [...prev, ideaId];
      try {
        window.localStorage.setItem("ytbat_saved_ideas", JSON.stringify(next));
      } catch {
        // ignore
      }
      showToast(next.includes(ideaId) ? "Idea saved to Saved Ideas." : "Removed from Saved Ideas.");
      return next;
    });
  };

  const handleCreateIdea = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const created = await apiRequest<ContentIdea>("/api/v1/ideas", {
        method: "POST",
        body: JSON.stringify({ title, topic, editorial_angle: angle || null }),
      });
      setTitle("");
      setTopic("");
      setAngle("");
      setManualOpen(false);
      setSavedIds((prev) => {
        const next = [...prev, created.id];
        try {
          window.localStorage.setItem("ytbat_saved_ideas", JSON.stringify(next));
        } catch {
          // ignore
        }
        return next;
      });
      showToast("Custom topic saved to your planner.", "success");
      loadIdeas();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to save topic.";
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
          ? `Suggested niche topics for "${seedTheme.trim()}".`
          : "Generated 3 fresh niche-aligned topics.",
        "success"
      );
      setSeedTheme("");
      setFilter("all");
      loadIdeas();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Topic suggestion failed.";
      setError(m);
      showToast(m, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleStartProduction = async (ideaId: string, autopilot: boolean) => {
    setError(null);
    setBusy(true);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=${autopilot}&pause_at_script=false&use_mock=false`,
        { method: "POST" }
      );
      showToast("Started auto-producing Short — opening in Editor.", "success");
      router.push(`/studio/${res.production_id}`);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Could not start production.";
      setError(m);
      showToast(m, "error");
      setBusy(false);
    }
  };

  const handleDismiss = async (ideaId: string) => {
    try {
      await apiRequest(`/api/v1/ideas/${ideaId}/reject`, { method: "POST" });
      showToast("Idea dismissed.");
      loadIdeas();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not dismiss idea.", "error");
    }
  };

  const q = search.trim().toLowerCase();
  const visibleIdeas = ideas.filter((idea) => {
    const meta = getIdeaSourcePlain(idea.source_type);
    const isSaved = savedIds.includes(idea.id) || idea.source_type === "manual";
    if (filter === "dismissed") {
      if (idea.status !== "rejected") return false;
    } else {
      if (idea.status === "rejected") return false;
      if (filter === "trending" && meta.bucket !== "trending") return false;
      if (filter === "evergreen" && meta.bucket !== "evergreen") return false;
      if (filter === "audience" && meta.bucket !== "audience") return false;
      if (filter === "saved" && !isSaved) return false;
    }
    if (!q) return true;
    return `${idea.title} ${idea.topic} ${idea.editorial_angle || ""}`.toLowerCase().includes(q);
  });

  const filters: Array<{ id: PlannerFilter; label: string }> = [
    { id: "all", label: "All Active" },
    { id: "trending", label: "Trending" },
    { id: "evergreen", label: "Evergreen" },
    { id: "audience", label: "Audience Questions" },
    { id: "saved", label: "Saved Ideas" },
    { id: "dismissed", label: "Dismissed" },
  ];

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Discover Topics"
        title="Find your next great angle"
        subtitle="Explore timely signals, evergreen explainers, and sequel ideas sparked by your audience."
        actions={
          <>
            <StatusBadge tone="green" dot size="sm">
              Channel-fit ranking ready
            </StatusBadge>
            <Button onClick={() => setManualOpen(true)} icon={<Plus className="h-4 w-4" />}>
              Add Manual Topic
            </Button>
          </>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadIdeas} onDismiss={() => setError(null)} />}

      {/* Prominent Topic Suggestion Composer */}
      <SurfaceCard padded className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[14px] font-semibold text-studio-text">Generate niche topics</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Enter a theme or keyword to steer ideation, or leave blank for automatic discovery tailored to your channel.
            </p>
          </div>
          <Button size="sm" variant="ghost" onClick={loadIdeas} icon={<RefreshCw className="h-3.5 w-3.5" />}>
            Refresh
          </Button>
        </div>
        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            value={seedTheme}
            onChange={(e) => setSeedTheme(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !busy) handleSuggest();
            }}
            placeholder="Optional topic, question, or keyword..."
            aria-label="Seed topic for suggestions"
            className="studio-input flex-1"
          />
          <Button
            variant="primary"
            loading={busy}
            onClick={handleSuggest}
            icon={<Sparkles className="h-4 w-4" />}
            className="shrink-0"
          >
            {busy ? "Generating..." : "Suggest Niche Topics"}
          </Button>
        </div>
      </SurfaceCard>

      {/* Filter & Search Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Topic category filters">
          {filters.map((f) => {
            const active = filter === f.id;
            return (
              <button
                key={f.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setFilter(f.id)}
                className={`rounded-[8px] border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                  active
                    ? "bg-[#F5F5F7]/14 border-[#F5F5F7]/40 text-studio-text"
                    : "bg-studio-surface border-studio-border text-studio-muted hover:text-studio-text"
                }`}
              >
                {f.label}
              </button>
            );
          })}
        </div>

        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search topics..."
          ariaLabel="Search topic ideas"
          compact
          className="w-full md:w-64"
        />
      </div>

      {/* Editorial Cards Grid */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          <CardSkeleton lines={4} />
          <CardSkeleton lines={4} />
          <CardSkeleton lines={4} />
        </div>
      ) : visibleIdeas.length === 0 ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" />}
          title={filter === "saved" ? "No saved ideas yet" : "No ideas match this filter"}
          description="Click Suggest Niche Topics above to discover fresh Short angles or add your own custom concept."
          action={
            <Button variant="primary" onClick={handleSuggest} loading={busy} icon={<Sparkles className="h-4 w-4" />}>
              Suggest Niche Topics
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {visibleIdeas.map((idea) => (
            <IdeaCard
              key={idea.id}
              idea={idea}
              saved={savedIds.includes(idea.id) || idea.source_type === "manual"}
              busy={busy}
              onStart={handleStartProduction}
              onToggleSave={toggleSaveIdea}
              onDismiss={handleDismiss}
            />
          ))}
        </div>
      )}

      {/* Optional Advanced Research Notes */}
      <details className="studio-card px-5 py-3.5">
        <summary className="cursor-pointer inline-flex items-center gap-2 text-[12px] font-medium text-studio-muted hover:text-studio-text">
          <ChevronDown className="h-3.5 w-3.5" />
          <span>How topic fit and originality are evaluated</span>
        </summary>
        <p className="mt-2.5 text-[12px] text-studio-muted leading-relaxed max-w-3xl">
          Suggestions combine your active channel niche, prior published titles, viewer comment signals (available after YouTube sync), and current trend feeds so you avoid repetitive topics. Every idea is checked against credible primary sources after you click Start Production.
        </p>
      </details>

      {/* Manual Topic Modal */}
      <Modal
        open={manualOpen}
        onClose={() => setManualOpen(false)}
        title="Add a Manual Topic"
        subtitle="Save your own Short idea directly into the editorial planner."
      >
        <form onSubmit={handleCreateIdea} className="space-y-4">
          <div>
            <label className="block text-[12px] font-medium text-studio-text mb-1.5">Working title</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Why airplane windows have a tiny hole"
              className="studio-input"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium text-studio-text mb-1.5">Why this topic matters</label>
            <textarea
              required
              rows={3}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Describe the core question, conflict, or takeaway for viewers..."
              className="studio-input resize-y"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium text-studio-text mb-1.5">
              Recommended editorial angle (optional)
            </label>
            <input
              value={angle}
              onChange={(e) => setAngle(e.target.value)}
              placeholder="What makes this take sharper or different?"
              className="studio-input"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" onClick={() => setManualOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={busy}>
              Save Topic Idea
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
