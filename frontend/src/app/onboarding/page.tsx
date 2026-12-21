"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Save } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { ChannelProfile } from "@/lib/types";

export default function OnboardingPage() {
  const router = useRouter();
  const [channelName, setChannelName] = useState("");
  const [channelHandle, setChannelHandle] = useState("");
  const [niche, setNiche] = useState("");
  const [targetAudience, setTargetAudience] = useState("");
  const [editorialDirection, setEditorialDirection] = useState("");
  const [brandVoiceTone, setBrandVoiceTone] = useState("clear, authoritative, curious");
  const [visualStyleGuide, setVisualStyleGuide] = useState("Documentary 9:16 pacing with crisp text callouts and varied visual treatments");
  const [voiceName, setVoiceName] = useState("en-US-Neural2-J");
  const [durationTarget, setDurationTarget] = useState(55);
  const [requireStoryboardApproval, setRequireStoryboardApproval] = useState(true);
  const [defaultSyntheticMedia, setDefaultSyntheticMedia] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<ChannelProfile | null>("/api/v1/channel")
      .then((ch) => {
        if (!ch) return;
        setChannelName(ch.channel_name);
        setChannelHandle(ch.channel_handle || "");
        setNiche(ch.niche);
        setTargetAudience(ch.target_audience);
        setEditorialDirection(ch.editorial_direction);
        setBrandVoiceTone(ch.brand_voice_tone);
        setVisualStyleGuide(ch.visual_style_guide);
        setVoiceName(String(ch.default_voice_profile?.voice_name || "en-US-Neural2-J"));
        setDurationTarget(ch.default_duration_target_sec);
        setRequireStoryboardApproval(ch.require_storyboard_approval);
        setDefaultSyntheticMedia(ch.default_contains_synthetic_media);
      })
      .catch(() => null);
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    try {
      await apiRequest<ChannelProfile>("/api/v1/channel", {
        method: "PUT",
        body: JSON.stringify({
          channel_name: channelName,
          channel_handle: channelHandle || null,
          niche,
          target_audience: targetAudience,
          editorial_direction: editorialDirection,
          brand_voice_tone: brandVoiceTone,
          visual_style_guide: visualStyleGuide,
          default_voice_profile: {
            provider: "google_cloud_tts",
            voice_name: voiceName,
            speaking_rate: 1.02,
            pitch: 0.0,
          },
          default_duration_target_sec: Number(durationTarget),
          require_storyboard_approval: requireStoryboardApproval,
          default_contains_synthetic_media: defaultSyntheticMedia,
          default_made_for_kids: false,
        }),
      });
      setStatusMsg("Channel profile saved.");
      setTimeout(() => router.push("/planner"), 800);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save channel profile.");
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Channel Onboarding & Identity</h1>
        <p className="text-sm text-slate-400">
          Define your single channel&apos;s niche, editorial voice, branding, and default Shorts rules.
        </p>
      </div>

      <form onSubmit={handleSave} className="rounded-xl border border-studio-border bg-studio-surface p-6 space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Channel Name *</label>
            <input
              required
              value={channelName}
              onChange={(e) => setChannelName(e.target.value)}
              placeholder="e.g. Deep Engineering Briefs"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Channel Handle</label>
            <input
              value={channelHandle}
              onChange={(e) => setChannelHandle(e.target.value)}
              placeholder="@YourHandle"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-300 mb-1">Niche & Subject Focus *</label>
          <input
            required
            value={niche}
            onChange={(e) => setNiche(e.target.value)}
            placeholder="e.g. Real-world infrastructure, science mysteries, or historical turning points"
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-300 mb-1">Target Audience *</label>
          <input
            required
            value={targetAudience}
            onChange={(e) => setTargetAudience(e.target.value)}
            placeholder="e.g. Curious adult learners who enjoy concise primary-source explainers"
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-300 mb-1">Editorial Direction & Standards *</label>
          <textarea
            required
            rows={3}
            value={editorialDirection}
            onChange={(e) => setEditorialDirection(e.target.value)}
            placeholder="Describe what makes your commentary original and what clichés to avoid..."
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Voice Tone</label>
            <input
              value={brandVoiceTone}
              onChange={(e) => setBrandVoiceTone(e.target.value)}
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Google TTS Voice</label>
            <input
              value={voiceName}
              onChange={(e) => setVoiceName(e.target.value)}
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Target Duration (15–180s)</label>
            <input
              type="number"
              min={15}
              max={180}
              value={durationTarget}
              onChange={(e) => setDurationTarget(Number(e.target.value))}
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-300 mb-1">Visual Style Guide</label>
          <textarea
            rows={2}
            value={visualStyleGuide}
            onChange={(e) => setVisualStyleGuide(e.target.value)}
            className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
          />
        </div>

        <div className="space-y-2 pt-2 border-t border-studio-border">
          <label className="flex items-center gap-2.5 text-sm text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={requireStoryboardApproval}
              onChange={(e) => setRequireStoryboardApproval(e.target.checked)}
              className="rounded border-studio-border"
            />
            Pause for owner storyboard inspection before paid video/image generation
          </label>
          <label className="flex items-center gap-2.5 text-sm text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={defaultSyntheticMedia}
              onChange={(e) => setDefaultSyntheticMedia(e.target.checked)}
              className="rounded border-studio-border"
            />
            Default <code className="font-mono text-xs">containsSyntheticMedia = true</code> for AI-generated visuals
          </label>
        </div>

        {error && <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/40 text-xs text-red-300">{error}</div>}
        {statusMsg && (
          <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/40 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4" />
            {statusMsg}
          </div>
        )}

        <button
          type="submit"
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-studio-accent hover:bg-red-500 text-sm font-medium text-white"
        >
          <Save className="h-4 w-4" />
          Save Channel Profile
        </button>
      </form>
    </div>
  );
}
