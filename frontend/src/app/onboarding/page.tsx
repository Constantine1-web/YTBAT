"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, RefreshCw, Save, Sparkles } from "lucide-react";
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
  const [voiceProvider, setVoiceProvider] = useState("edge_tts");
  const [voiceName, setVoiceName] = useState("en-US-ChristopherNeural");
  const [speakingRate, setSpeakingRate] = useState(1.0);
  const [pitch, setPitch] = useState(0.0);
  const [durationTarget, setDurationTarget] = useState(55);
  const [requireStoryboardApproval, setRequireStoryboardApproval] = useState(true);
  const [defaultSyntheticMedia, setDefaultSyntheticMedia] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nicheOptions, setNicheOptions] = useState<Record<string, any> | null>(null);
  const [customSwitchNiche, setCustomSwitchNiche] = useState("");
  const [switchingNiche, setSwitchingNiche] = useState(false);

  const loadChannelData = () => {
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
        setVoiceProvider(String(ch.default_voice_profile?.provider || "edge_tts"));
        setVoiceName(String(ch.default_voice_profile?.voice_name || "en-US-ChristopherNeural"));
        setSpeakingRate(Number(ch.default_voice_profile?.speaking_rate ?? 1.0));
        setPitch(Number(ch.default_voice_profile?.pitch ?? 0.0));
        setDurationTarget(ch.default_duration_target_sec);
        setRequireStoryboardApproval(ch.require_storyboard_approval);
        setDefaultSyntheticMedia(ch.default_contains_synthetic_media);
      })
      .catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/channel/niche-options").then(setNicheOptions).catch(() => null);
  };

  useEffect(() => {
    loadChannelData();
  }, []);

  const handleQuickSwitchNiche = async (target: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => {
    if (!target.niche.trim()) return;
    setError(null);
    setStatusMsg(null);
    setSwitchingNiche(true);
    try {
      const res = await apiRequest<{ profile: ChannelProfile; archived_draft_ideas: number }>(
        "/api/v1/channel/switch-niche",
        {
          method: "POST",
          body: JSON.stringify({
            niche: target.niche,
            target_audience: target.target_audience,
            editorial_direction: target.editorial_direction,
            brand_voice_tone: target.brand_voice_tone,
            archive_stale_drafts: true,
          }),
        }
      );
      setCustomSwitchNiche("");
      setStatusMsg(
        `Switched active niche to "${res.profile.niche}" (${res.archived_draft_ideas} older draft pitch(es) archived cleanly).`
      );
      loadChannelData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to switch niche.");
    } finally {
      setSwitchingNiche(false);
    }
  };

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
            provider: voiceProvider,
            voice_name: voiceName,
            speaking_rate: Number(speakingRate),
            pitch: Number(pitch),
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
          Define your single channel&apos;s niche, editorial voice, branding, and switch directions cleanly anytime.
        </p>
      </div>

      {/* Dynamic Niche Switcher & YouTube Detected Options */}
      <div className="rounded-xl border border-violet-500/35 bg-studio-surface p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-violet-300 flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5" />
              Switch Channel Niche Anytime
            </div>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Pivot content strategy cleanly without losing your YouTube OAuth connection or existing productions.
            </p>
          </div>
          {nicheOptions?.current_niche && (
            <span className="px-2.5 py-1 rounded-full bg-violet-500/20 border border-violet-500/40 text-[11px] font-mono text-violet-200">
              Active: {nicheOptions.current_niche}
            </span>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <input
            value={customSwitchNiche}
            onChange={(e) => setCustomSwitchNiche(e.target.value)}
            placeholder="Enter a new niche (e.g. 'Deep Sea Mysteries' or 'AI Engineering')..."
            className="flex-1 min-w-[240px] rounded-lg border border-studio-border bg-studio-bg px-3 py-1.5 text-xs text-white"
          />
          <button
            type="button"
            disabled={switchingNiche || customSwitchNiche.trim().length < 2}
            onClick={() => handleQuickSwitchNiche({ niche: customSwitchNiche })}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {switchingNiche ? "Switching..." : "Switch Niche Now"}
          </button>
        </div>

        {nicheOptions?.youtube_analysis?.detected_niche && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="text-emerald-200">
              YouTube Detected: <strong>{nicheOptions.youtube_analysis.detected_niche}</strong>
            </span>
            <button
              type="button"
              disabled={switchingNiche}
              onClick={() => handleQuickSwitchNiche(nicheOptions.youtube_analysis)}
              className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-[11px] font-medium text-white"
            >
              Restore YouTube Match
            </button>
          </div>
        )}

        {Array.isArray(nicheOptions?.presets) && nicheOptions.presets.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {nicheOptions.presets.map((preset: any) => (
              <button
                key={preset.label}
                type="button"
                disabled={switchingNiche}
                onClick={() => handleQuickSwitchNiche(preset)}
                className="text-left rounded-lg border border-studio-border bg-studio-bg hover:border-studio-accent px-3 py-2 transition-colors"
              >
                <div className="text-xs font-semibold text-white">{preset.label}</div>
                <div className="text-[11px] text-slate-400 truncate">{preset.niche}</div>
              </button>
            ))}
          </div>
        )}

        {Array.isArray(nicheOptions?.recent_niches) && nicheOptions.recent_niches.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="text-slate-500 font-mono">Recent:</span>
            {nicheOptions.recent_niches.map((r: any) => (
              <button
                key={r.niche}
                type="button"
                disabled={switchingNiche}
                onClick={() => handleQuickSwitchNiche({ niche: r.niche })}
                className="px-2 py-0.5 rounded bg-studio-elevated border border-studio-border hover:border-violet-400 text-slate-300"
              >
                {r.niche}
              </button>
            ))}
          </div>
        )}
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
            <label className="block text-xs font-medium text-slate-300 mb-1">Voice Provider</label>
            <select
              value={voiceProvider}
              onChange={(e) => {
                const next = e.target.value;
                setVoiceProvider(next);
                if (next === "edge_tts" && !voiceName.endsWith("Neural")) {
                  setVoiceName("en-US-ChristopherNeural");
                }
              }}
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white"
            >
              <option value="edge_tts">Edge Neural TTS ($0 Free)</option>
              <option value="google_cloud_tts">Google Cloud TTS (Opt-in)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Voice Identity</label>
            {voiceProvider === "edge_tts" ? (
              <select
                value={voiceName}
                onChange={(e) => setVoiceName(e.target.value)}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              >
                <option value="en-US-ChristopherNeural">en-US-ChristopherNeural (Deep Documentary)</option>
                <option value="en-US-GuyNeural">en-US-GuyNeural (Authoritative Male)</option>
                <option value="en-US-AriaNeural">en-US-AriaNeural (Crisp Female)</option>
                <option value="en-US-JennyNeural">en-US-JennyNeural (Warm Narrator)</option>
                <option value="en-GB-RyanNeural">en-GB-RyanNeural (British Male)</option>
                <option value="en-GB-SoniaNeural">en-GB-SoniaNeural (British Female)</option>
              </select>
            ) : (
              <input
                value={voiceName}
                onChange={(e) => setVoiceName(e.target.value)}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            )}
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
            <label className="block text-xs font-medium text-slate-300 mb-1">Speaking Rate (0.8–1.25×)</label>
            <input
              type="number"
              step="0.02"
              min={0.8}
              max={1.25}
              value={speakingRate}
              onChange={(e) => setSpeakingRate(Number(e.target.value))}
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Pitch Offset (-5..+5)</label>
            <input
              type="number"
              step="0.5"
              min={-5}
              max={5}
              value={pitch}
              onChange={(e) => setPitch(Number(e.target.value))}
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
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-sm font-medium text-white"
        >
          <Save className="h-4 w-4" />
          Save Channel Profile
        </button>
      </form>
    </div>
  );
}
