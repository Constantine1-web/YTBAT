"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Loader2, Sparkles } from "lucide-react";
import { apiRequest, notifyStudioRefresh } from "@/lib/api";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/ToastProvider";
import type { ChannelProfile, ContentIdea } from "@/lib/types";

interface NewShortModalProps {
  open: boolean;
  onClose: () => void;
  channel?: ChannelProfile | null;
  onOpenDiscovery?: () => void;
}

export function NewShortModal({ open, onClose, channel, onOpenDiscovery }: NewShortModalProps) {
  const router = useRouter();
  const { showToast } = useToast();

  const [topic, setTopic] = useState("");
  const [outputFormat, setOutputFormat] = useState<"shorts_9x16" | "longform_16x9">("shorts_9x16");
  const [pauseAtScript, setPauseAtScript] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [ideas, setIdeas] = useState<ContentIdea[]>([]);
  const [loadingIdeas, setLoadingIdeas] = useState(false);

  useEffect(() => {
    if (!open) return;
    setTopic("");
    setOutputFormat(channel?.default_output_format === "longform_16x9" ? "longform_16x9" : "shorts_9x16");
    setPauseAtScript(false);
    setLoadingIdeas(true);
    apiRequest<ContentIdea[]>("/api/v1/ideas")
      .then((rows) => setIdeas(rows.filter((r) => r.status === "draft").slice(0, 4)))
      .catch(() => setIdeas([]))
      .finally(() => setLoadingIdeas(false));
  }, [open, channel?.default_output_format]);

  const handleLaunch = async (seedTheme?: string) => {
    if (!channel) {
      onClose();
      onOpenDiscovery?.();
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ production_id: string; title: string }>("/api/v1/autopilot/pitch", {
        method: "POST",
        body: JSON.stringify({
          seed_theme: (seedTheme ?? topic).trim(),
          output_format: outputFormat,
          pause_at_script: pauseAtScript,
          use_mock: false,
        }),
      });
      notifyStudioRefresh();
      showToast(`Started "${res.title}" — opening in Editor.`, "success");
      onClose();
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not start Short.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleStartIdea = async (idea: ContentIdea) => {
    setSubmitting(true);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${idea.id}/start-production?autopilot=true&pause_at_script=${pauseAtScript}&use_mock=false`,
        { method: "POST" }
      );
      notifyStudioRefresh();
      showToast(`Producing "${idea.title}".`, "success");
      onClose();
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not launch idea.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Create New Short"
      subtitle={
        channel
          ? `Tailored for ${channel.channel_name} · ${channel.niche}`
          : "Complete Channel Discovery Q&A first to tailor your Shorts."
      }
      maxWidthClass="max-w-lg"
    >
      <div className="space-y-4">
        <div className="space-y-1.5">
          <label className="text-[11px] font-medium text-studio-muted">
            What should this Short be about? (leave blank for AI to pick)
          </label>
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !submitting) handleLaunch();
            }}
            placeholder="e.g. How Rome built underwater concrete that lasted 2,000 years"
            className="studio-input"
            autoFocus
          />
        </div>

        <div className="space-y-1.5">
          <label className="text-[11px] font-medium text-studio-muted">Output format</label>
          <div className="grid grid-cols-2 gap-2">
            {(
              [
                { id: "shorts_9x16", label: "YouTube Short", meta: "9:16 · 1080×1920 · 15–180s" },
                { id: "longform_16x9", label: "Long-Form Video", meta: "16:9 · 1920×1080 · 3–30m" },
              ] as const
            ).map((opt) => {
              const active = outputFormat === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setOutputFormat(opt.id)}
                  className={`rounded-[6px] border px-3 py-2 text-left transition-colors ${
                    active
                      ? "border-[#F5F5F7]/60 bg-[#1B1B20] text-[#F5F5F7]"
                      : "border-[#242429] bg-[#141417] text-[#A1A1AA] hover:text-[#F5F5F7]"
                  }`}
                >
                  <div className="text-[12px] font-semibold">{opt.label}</div>
                  <div className="text-[10px] font-mono text-[#71717A] mt-0.5">{opt.meta}</div>
                </button>
              );
            })}
          </div>
        </div>

        <label className="flex items-start gap-2.5 rounded-[6px] border border-[#242429] bg-[#141417] p-3 cursor-pointer">
          <input
            type="checkbox"
            checked={pauseAtScript}
            onChange={(e) => setPauseAtScript(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-[#F5F5F7]"
          />
          <div>
            <div className="text-[12px] font-medium text-studio-text">Pause at script before rendering</div>
            <div className="text-[11px] text-studio-subtle">
              Off by default — runs straight through editing, captions &amp; music, pausing only for Final Review.
            </div>
          </div>
        </label>

        <Button
          variant="primary"
          className="w-full h-9"
          loading={submitting}
          onClick={() => handleLaunch()}
        >
          <Sparkles className="h-3.5 w-3.5" />
          {topic.trim()
            ? outputFormat === "longform_16x9"
              ? "Create & Auto-Produce Video"
              : "Create & Auto-Produce Short"
            : outputFormat === "longform_16x9"
              ? "Let AI Pick & Auto-Produce Video"
              : "Let AI Pick & Auto-Produce"}
        </Button>

        {(loadingIdeas || ideas.length > 0) && (
          <div className="pt-2 border-t border-[#242429] space-y-2">
            <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
              Saved Draft Ideas
            </div>
            {loadingIdeas ? (
              <div className="py-3 flex items-center justify-center gap-2 text-[12px] text-studio-muted">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Loading ideas...
              </div>
            ) : (
              <div className="divide-y divide-[#242429] rounded-[6px] border border-[#242429] bg-[#141417]">
                {ideas.map((idea) => (
                  <button
                    key={idea.id}
                    type="button"
                    disabled={submitting}
                    onClick={() => handleStartIdea(idea)}
                    className="w-full px-3 py-2.5 flex items-center justify-between gap-2 text-left hover:bg-[#1B1B20] transition-colors disabled:opacity-50"
                  >
                    <span className="text-[12px] font-medium text-studio-text truncate">{idea.title}</span>
                    <ArrowRight className="h-3.5 w-3.5 text-studio-subtle shrink-0" />
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
