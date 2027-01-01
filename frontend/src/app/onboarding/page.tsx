"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RefreshCw, Save, Sparkles } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { useToast } from "@/components/ui/ToastProvider";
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
  const [voiceProvider, setVoiceProvider] = useState("kokoro_tts");
  const [voiceName, setVoiceName] = useState("am_michael");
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
        setVoiceProvider(String(ch.default_voice_profile?.provider || "kokoro_tts"));
        setVoiceName(String(ch.default_voice_profile?.voice_name || "am_michael"));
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
      const res = await apiRequest<{ profile: ChannelProfile }>("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({ ...target, archive_stale_drafts: true }),
      });
      setCustomSwitchNiche("");
      showToast(`Switched active niche to "${res.profile.niche}".`, "success");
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
      setTimeout(() => router.push("/planner"), 600);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save channel profile.");
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Channel Onboarding"
        title="Set up your YouTube Shorts identity"
        subtitle="Define your niche, audience, and narration style. Manage spend guardrails and music anytime in Studio Settings."
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={() => window.dispatchEvent(new CustomEvent("ytbat:open-discovery"))}
              icon={<Sparkles className="h-3.5 w-3.5" />}
            >
              Open Discovery Q&amp;A
            </Button>
            <Link href="/settings" className="studio-btn text-[12px]">
              Open Studio Settings
            </Link>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onDismiss={() => setError(null)} />}

      <section className="studio-card p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[13px] font-semibold text-studio-text">
            <Sparkles className="h-4 w-4 text-studio-accent" />
            <span>Quick niche switcher</span>
          </div>
          {nicheOptions?.current_niche && (
            <StatusBadge tone="purple">Active: {nicheOptions.current_niche}</StatusBadge>
          )}
        </div>
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            value={customSwitchNiche}
            onChange={(e) => setCustomSwitchNiche(e.target.value)}
            placeholder="Enter a new niche..."
            className="studio-input flex-1"
          />
          <Button
            variant="primary"
            loading={switchingNiche}
            disabled={customSwitchNiche.trim().length < 2}
            onClick={() => handleQuickSwitchNiche({ niche: customSwitchNiche })}
            icon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Apply Niche
          </Button>
        </div>
      </section>

      <form onSubmit={handleSave} className="studio-card p-6 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Channel name *</label>
            <input required value={channelName} onChange={(e) => setChannelName(e.target.value)} className="studio-input" />
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">YouTube handle</label>
            <input value={channelHandle} onChange={(e) => setChannelHandle(e.target.value)} className="studio-input" />
          </div>
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">Niche &amp; focus *</label>
          <input required value={niche} onChange={(e) => setNiche(e.target.value)} className="studio-input" />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">Target audience *</label>
          <input required value={targetAudience} onChange={(e) => setTargetAudience(e.target.value)} className="studio-input" />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-studio-subtle mb-1">Editorial direction *</label>
          <textarea required rows={3} value={editorialDirection} onChange={(e) => setEditorialDirection(e.target.value)} className="studio-input" />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Voice engine</label>
            <select
              value={voiceProvider}
              onChange={(e) => {
                const next = e.target.value;
                setVoiceProvider(next);
                if (next === "kokoro_tts" && !/^(am|af|bm|bf)_/.test(voiceName)) {
                  setVoiceName("am_michael");
                } else if (next === "edge_tts" && !voiceName.endsWith("Neural")) {
                  setVoiceName("en-US-AndrewMultilingualNeural");
                }
              }}
              className="studio-input"
            >
              <option value="kokoro_tts">Kokoro-82M Studio Neural (Free · Default)</option>
              <option value="edge_tts">Edge Neural TTS (Free Fallback)</option>
              <option value="google_cloud_tts">Google Cloud TTS (Opt-in)</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Voice identity</label>
            {voiceProvider === "kokoro_tts" ? (
              <select value={voiceName} onChange={(e) => setVoiceName(e.target.value)} className="studio-input">
                <option value="am_michael">Michael · Deep Documentary (US)</option>
                <option value="am_fenrir">Fenrir · Dramatic Narrator (US)</option>
                <option value="am_adam">Adam · Crisp Explainer (US)</option>
                <option value="af_heart">Heart · Warm Expressive (US)</option>
                <option value="af_bella">Bella · Clear Studio Host (US)</option>
                <option value="bm_george">George · British Documentary (UK)</option>
                <option value="bf_emma">Emma · British Narrator (UK)</option>
              </select>
            ) : voiceProvider === "edge_tts" ? (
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

        <div className="divide-y divide-studio-border pt-1">
          <div className="py-2.5 flex items-center justify-between gap-4">
            <div>
              <div className="text-[13px] font-medium text-studio-text">Pause for script &amp; storyboard review</div>
              <div className="text-[11px] text-studio-muted">Review scenes and sources before assembly runs.</div>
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
              <div className="text-[11px] text-studio-muted">Pre-checked before YouTube upload when AI visuals are used.</div>
            </div>
            <SwitchToggle
              checked={defaultSyntheticMedia}
              ariaLabel="Default synthetic media disclosure"
              onChange={() => setDefaultSyntheticMedia((v) => !v)}
            />
          </div>
        </div>

        <div className="pt-2 flex justify-end">
          <Button type="submit" variant="primary" icon={<Save className="h-4 w-4" />}>
            Save &amp; Continue to Discover Topics
          </Button>
        </div>
      </form>
    </div>
  );
}
