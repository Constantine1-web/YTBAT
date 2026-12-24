"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Play, Plus, Sparkles, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { ContentIdea } from "@/lib/types";

export default function ContentPlannerPage() {
  const router = useRouter();
  const [ideas, setIdeas] = useState<ContentIdea[]>([]);
  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [angle, setAngle] = useState("");
  const [seedTheme, setSeedTheme] = useState("");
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

  const handleStartProduction = async (ideaId: string, useMock: boolean) => {
    setError(null);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?use_mock=${useMock}`,
        { method: "POST" }
      );
      router.push(`/studio/${res.production_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start production.");
    }
  };

  const handleReject = async (ideaId: string) => {
    await apiRequest(`/api/v1/ideas/${ideaId}/reject`, { method: "POST" });
    loadIdeas();
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Content Planner</h1>
        <p className="text-sm text-slate-400">
          Enter topics manually or request AI-generated ideas checked against your prior uploads.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-xs text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Manual Topic Intake */}
        <form onSubmit={handleCreateIdea} className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Add Topic Manually</h2>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Working Title"
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
          <textarea
            required
            rows={2}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Core topic or question to research..."
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
          <input
            value={angle}
            onChange={(e) => setAngle(e.target.value)}
            placeholder="Original editorial angle (optional)"
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-medium text-white"
          >
            <Plus className="h-4 w-4" />
            Save Content Idea
          </button>
        </form>

        {/* AI Topic Suggestions */}
        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider">AI Content Director Suggestions</h2>
          <p className="text-xs text-slate-400">
            Generates candidate Shorts ideas aligned with your configured channel profile while avoiding past topics.
          </p>
          <input
            value={seedTheme}
            onChange={(e) => setSeedTheme(e.target.value)}
            placeholder="Optional seed theme (leave blank for general channel niche)"
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={busy}
              onClick={() => handleSuggest(false)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white"
            >
              <Sparkles className="h-4 w-4" />
              Suggest via Gemini API
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => handleSuggest(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-studio-border bg-studio-elevated hover:border-slate-500 text-xs font-medium text-slate-200"
            >
              Simulate Suggestions (Zero-Cost Mock)
            </button>
          </div>
        </div>
      </div>

      {/* Idea Pipeline Table */}
      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Candidate Topics</h2>
        {ideas.length === 0 ? (
          <p className="text-sm text-slate-500">No ideas yet.</p>
        ) : (
          <div className="space-y-3">
            {ideas.map((idea) => (
              <div
                key={idea.id}
                className="rounded-lg border border-studio-border bg-studio-bg p-4 flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-white">{idea.title}</span>
                    <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-studio-elevated text-slate-300">
                      {idea.status}
                    </span>
                    <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-800 text-slate-400">
                      {idea.source_type}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">{idea.topic}</p>
                  {idea.editorial_angle && (
                    <p className="text-xs text-sky-300/90">Angle: {idea.editorial_angle}</p>
                  )}
                </div>

                {idea.status !== "rejected" && (
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      onClick={() => handleStartProduction(idea.id, false)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Start Production
                    </button>
                    <button
                      onClick={() => handleStartProduction(idea.id, true)}
                      className="px-3 py-1.5 rounded-md border border-studio-border bg-studio-elevated hover:border-slate-500 text-xs text-slate-200"
                    >
                      Dry-Run (Mock)
                    </button>
                    <button
                      onClick={() => handleReject(idea.id)}
                      className="p-1.5 rounded-md text-slate-400 hover:text-red-400"
                      title="Reject Idea"
                    >
                      <XCircle className="h-4 w-4" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
