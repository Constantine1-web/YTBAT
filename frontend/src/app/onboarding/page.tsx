"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RefreshCw, Save, Sparkles } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { useToast } from "@/components/ui/ToastProvider";
import { getBadgeClasses } from "@/lib/status";
import type { ChannelProfile } from "@/lib/types";

export default function OnboardingPage() {
  const router = useRouter();
  const { showToast } = useToast();

  const [channelName, setChannelName] = useState("");
  const [channelHandle, setChannelHandle] = useState("");
  const [niche, setNiche] = useState("");
  const [targetAudience, setTargetAudience] = useState("");
  const [editorialDirection, setEditorialDirection] = useState("");
  const [brandVoiceTone, setBrandVoiceTone] = useState("clear, authoritative, curious");
  const [visualStyleGuide, setVisualStyleGuide] = useState(
    "Documentary 9:16 pacing with crisp text callouts and varied visual treatments"
  );
  const [voiceProvider, setVoiceProvider] = useState("edge_tts");
  const [voiceName, setVoiceName] = useState("en-US-ChristopherNeural");
  const [speakingRate, setSpeakingRate] = useState(1.0);
  const [pitch, setPitch] = useState(0.0);
  const [durationTarget, setDurationTarget] = useState(55);
  const [requireStoryboardApproval, setRequireStoryboardApproval] = useState(true);
  const [defaultSyntheticMedia, setDefaultSyntheticMedia] = useState(true);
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
      showToast(`Switched active niche to "${res.profile.niche}".`, "success");
      loadChannelData();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to switch niche.";
      setError(m);
      showToast(m, "error");
    } finally {
      setSwitchingNiche(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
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
      showToast("Channel profile saved.", "success");
      setTimeout(() => router.push("/planner"), 700);
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to save channel profile.";
      setError(m);
      showToast(m, "error");
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Channel onboarding &amp; identity
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">
            Set up your YouTube Shorts voice.
          </h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Define your channel identity, audience, and narration defaults. You can manage spend and music in{" "}
            <Link href="/settings" className="text-[#C7B8FF] underline">
              Channel Settings
            </Link>
            .
          </p>
        </div>
      </div>

      {error && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8]">
          {error}
        </div>
      )}

      {/* Niche Switcher Card */}
      <section className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-[13px] font-semibold text-studio-text flex items-center gap-1.5">
              <Sparkles className="h-4 w-4 text-[#C7B8FF]" />
              <span>Switch channel niche anytime</span>
            </div>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Change creative direction without disconnecting YouTube or losing past videos.
            </p>
          </div>
          {nicheOptions?.current_niche && (
            <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${getBadgeClasses("purple")}`}>
              Active: {nicheOptions.current_niche}
            </span>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <input
            value={customSwitchNiche}
            onChange={(e) => setCustomSwitchNiche(e.target.value)}
            placeholder="Enter a new niche (e.g. Deep Sea Mysteries, Everyday Science)..."
            className="studio-input flex-1 min-w-[240px]"
          />
          <button
            type="button"
            disabled={switchingNiche || customSwitchNiche.trim().length < 2}
            onClick={() => handleQuickSwitchNiche({ niche: customSwitchNiche })}
            className="studio-btn-primary"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>{switchingNiche ? "Switching..." : "Apply niche"}</span>
          </button>
        </div>

        {nicheOptions?.youtube_analysis?.detected_niche && (
          <div className="studio-subcard px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[12px]">
            <span className="text-[#83EDC3]">
              YouTube detected: <strong>{nicheOptions.youtube_analysis.detected_niche}</strong>
            </span>
            <button
              type="button"
              disabled={switchingNiche}
              onClick={() => handleQuickSwitchNiche(nicheOptions.youtube_analysis)}
              className="studio-btn text-[11px] py-1"
            >
              Restore YouTube match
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
                className="studio-subcard text-left hover:border-studio-accent px-3.5 py-2.5 transition-colors"
              >
                <div className="text-[12px] font-semibold text-studio-text">{preset.label}</div>
                <div className="text-[11px] text-studio-muted truncate">{preset.niche}</div>
              </button>
            ))}
          </div>
        )}
      </section>

      <form onSubmit={handleSave} className="studio-card p-6 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Channel name *</label>
            <input
              required
              value={channelName}
              onChange={(e) => setChannelName(e.target.value)}
              placeholder="e.g. Frame by Frame"
              className="studio-input"
            />
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">YouTube handle</label>
            <input
              value={channelHandle}
              onChange={(e) => setChannelHandle(e.target.value)}
              placeholder="@YourHandle"
              className="studio-input"
            />
          </div>
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">Niche &amp; focus *</label>
          <input
            required
            value={niche}
            onChange={(e) => setNiche(e.target.value)}
            placeholder="e.g. Real-world engineering, science mysteries, or turning points"
            className="studio-input"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">Target audience *</label>
          <input
            required
            value={targetAudience}
            onChange={(e) => setTargetAudience(e.target.value)}
            placeholder="e.g. Curious learners who enjoy fast visual stories"
            className="studio-input"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">Editorial direction *</label>
          <textarea
            required
            rows={3}
            value={editorialDirection}
            onChange={(e) => setEditorialDirection(e.target.value)}
            placeholder="Describe your originality standards and clichés to avoid..."
            className="studio-input"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Voice engine</label>
            <select
              value={voiceProvider}
              onChange={(e) => {
                const next = e.target.value;
                setVoiceProvider(next);
                if (next === "edge_tts" && !voiceName.endsWith("Neural")) {
                  setVoiceName("en-US-ChristopherNeural");
                }
              }}
              className="studio-input"
            >
              <option value="edge_tts">Edge Neural TTS ($0 Free)</option>
              <option value="google_cloud_tts">Google Cloud TTS (Opt-in)</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Voice identity</label>
            {voiceProvider === "edge_tts" ? (
              <select value={voiceName} onChange={(e) => setVoiceName(e.target.value)} className="studio-input">
                <option value="en-US-AndrewMultilingualNeural">Andrew · Warm Storyteller (Expressive)</option>
                <option value="en-US-BrianMultilingualNeural">Brian · Natural Documentary</option>
                <option value="en-US-ChristopherNeural">Christopher · Deep Authority</option>
                <option value="en-US-GuyNeural">Guy · Crisp Narrator</option>
                <option value="en-US-AvaMultilingualNeural">Ava · Expressive Female</option>
                <option value="en-US-EmmaMultilingualNeural">Emma · Clear Conversational</option>
                <option value="en-US-AriaNeural">Aria · Crisp Female</option>
                <option value="en-US-JennyNeural">Jenny · Warm Narrator</option>
                <option value="en-GB-RyanNeural">Ryan · British Male</option>
                <option value="en-GB-SoniaNeural">Sonia · British Female</option>
              </select>
            ) : (
              <input value={voiceName} onChange={(e) => setVoiceName(e.target.value)} className="studio-input" />
            )}
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Target duration (15–180s)</label>
            <input
              type="number"
              min={15}
              max={180}
              value={durationTarget}
              onChange={(e) => setDurationTarget(Number(e.target.value))}
              className="studio-input font-mono"
            />
          </div>
        </div>

        <div className="divide-y divide-studio-border pt-2">
          <div className="py-2.5 flex items-center justify-between gap-4">
            <div>
              <div className="text-[13px] font-medium text-studio-text">Pause for script &amp; storyboard review</div>
              <div className="text-[11px] text-studio-muted">Check scenes and sources before generating video renders.</div>
            </div>
            <SwitchToggle
              checked={requireStoryboardApproval}
              ariaLabel="Pause for storyboard review"
              onChange={() => setRequireStoryboardApproval((v) => !v)}
            />
          </div>
          <div className="py-2.5 flex items-center justify-between gap-4">
            <div>
              <div className="text-[13px] font-medium text-studio-text">Default synthetic media disclosure</div>
              <div className="text-[11px] text-studio-muted">Flags realistic altered media cleanly before YouTube upload.</div>
            </div>
            <SwitchToggle
              checked={defaultSyntheticMedia}
              ariaLabel="Default synthetic media disclosure"
              onChange={() => setDefaultSyntheticMedia((v) => !v)}
            />
          </div>
        </div>

        <div className="pt-2 flex justify-end">
          <button type="submit" className="studio-btn-primary">
            <Save className="h-4 w-4" />
            <span>Save &amp; continue to Planner</span>
          </button>
        </div>
      </form>
    </div>
  );
}
