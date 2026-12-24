"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Play, Plus, Search, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { ContentIdea } from "@/lib/types";

export default function ContentPlannerPage() {
  const router = useRouter();
  const [ideas, setIdeas] = useState<ContentIdea[]>([]);
  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [angle, setAngle] = useState("");
  const [seedTheme, setSeedTheme] = useState("");
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadIdeas = () => {
    apiRequest<ContentIdea[]>("/api/v1/ideas")
      .then(setIdeas)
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
      loadIdeas();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create idea.");
    } finally {
      setBusy(false);
    }
  };

  const handleSuggest = async (useMock: boolean) => {
    setError(null);
    setBusy(true);
    try {
      await apiRequest<ContentIdea[]>("/api/v1/ideas/suggest", {
        method: "POST",
        body: JSON.stringify({ seed_theme: seedTheme, count: 3, use_mock: useMock }),
      });
      loadIdeas();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Topic suggestion failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleStartProduction = async (ideaId: string, useMock: boolean, autopilot = true) => {
    setError(null);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=${autopilot}&use_mock=${useMock}`,
        { method: "POST" }
      );
      router.push(autopilot ? "/" : `/studio/${res.production_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start production.");
    }
  };

  const handleReject = async (ideaId: string) => {
    await apiRequest(`/api/v1/ideas/${ideaId}/reject`, { method: "POST" });
    loadIdeas();
  };

  const filteredIdeas = ideas.filter((i) => {
    const q = search.trim().toLowerCase();
    return !q || `${i.title} ${i.topic} ${i.status}`.toLowerCase().includes(q);
  });

  return (
    <div className="max-w-[1600px] mx-auto space-y-4">
      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-xs text-red-300">{error}</div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* LEFT PANE: AI TOPIC PITCH GENERATOR & MANUAL INTAKE */}
        <section className="xl:col-span-5 space-y-4">
          <div className="rounded-2xl border border-studio-border bg-studio-surface p-5 space-y-3.5">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-violet-400" />
              <h1 className="text-base font-semibold text-white">AI Topic Discovery</h1>
            </div>
            <p className="text-xs text-slate-400">
              Pitches original Short titles aligned to your channel&apos;s niche &amp; analytics while skipping past uploads.
            </p>
            <input
              value={seedTheme}
              onChange={(e) => setSeedTheme(e.target.value)}
              placeholder="Optional theme focus (blank = auto-pick best niche topic)"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white focus:border-studio-accent focus:outline-none"
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => handleSuggest(false)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-lg shadow-violet-500/20 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Generate AI Pitches
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => handleSuggest(true)}
                className="px-3 py-2 rounded-lg border border-studio-border bg-studio-elevated hover:border-violet-400/50 text-xs text-slate-200"
              >
                Dry-Run Mock
              </button>
            </div>
          </div>

          <form onSubmit={handleCreateIdea} className="rounded-2xl border border-studio-border bg-studio-surface p-5 space-y-3.5">
            <h2 className="text-sm font-semibold text-white">Add Custom Topic Manually</h2>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Video Title"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white"
            />
            <textarea
              required
              rows={2}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Topic / factual mystery to research..."
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white"
            />
            <input
              value={angle}
              onChange={(e) => setAngle(e.target.value)}
              placeholder="Investigative editorial angle (optional)"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-xs text-white"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-studio-border bg-studio-elevated hover:border-violet-400/60 text-xs font-medium text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              Save Topic Idea
            </button>
          </form>
        </section>

        {/* RIGHT PANE: CANDIDATE TOPICS GRID */}
        <section className="xl:col-span-7 rounded-2xl border border-studio-border bg-studio-surface flex flex-col overflow-hidden">
          <div className="p-4 border-b border-studio-border/80 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-white">Candidate Pitches ({filteredIdeas.length})</h2>
            <div className="relative w-64">
              <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search ideas..."
                className="w-full rounded-lg border border-studio-border bg-studio-bg pl-8 pr-3 py-1.5 text-xs text-white focus:border-studio-accent focus:outline-none"
              />
            </div>
          </div>

          <div className="p-4 space-y-2.5 max-h-[640px] overflow-y-auto">
            {filteredIdeas.length === 0 ? (
              <p className="text-xs text-slate-500 py-10 text-center">No topics yet.</p>
            ) : (
              filteredIdeas.map((idea) => (
                <div
                  key={idea.id}
                  className="rounded-xl border border-studio-border bg-studio-bg hover:border-violet-400/45 p-4 flex flex-col md:flex-row md:items-center justify-between gap-4 transition-colors"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-white">{idea.title}</span>
                      <span className="px-2 py-0.5 rounded bg-studio-elevated border border-studio-border text-[10px] font-mono text-violet-200">
                        {idea.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400">{idea.topic}</p>
                    {idea.editorial_angle && <p className="text-[11px] text-sky-300/90">Angle: {idea.editorial_angle}</p>}
                  </div>

                  {idea.status !== "rejected" && (
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      <button
                        onClick={() => handleStartProduction(idea.id, false, true)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white"
                      >
                        <Play className="h-3.5 w-3.5" />
                        Draft Script (Autopilot)
                      </button>
                      <button
                        onClick={() => handleStartProduction(idea.id, false, false)}
                        className="px-2.5 py-1.5 rounded-lg border border-studio-border bg-studio-elevated text-xs text-slate-200 hover:border-violet-400/50"
                      >
                        Manual Studio
                      </button>
                      <button
                        onClick={() => handleReject(idea.id)}
                        className="p-1.5 rounded-lg text-slate-500 hover:text-red-400"
                        title="Reject Idea"
                      >
                        <XCircle className="h-4 w-4" />
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
