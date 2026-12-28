"use client";

import React, { useEffect, useState } from "react";
import { Check, ChevronDown, Cpu, Music, RefreshCw, Save, ShieldCheck, Sparkles, Upload } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio } from "@/components/media/AuthorizedMedia";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { useToast } from "@/components/ui/ToastProvider";
import { getBadgeClasses } from "@/lib/status";
import type { ChannelProfile } from "@/lib/types";

const VOICE_OPTIONS = [
  { value: "en-US-AndrewMultilingualNeural", label: "Andrew · Warm Storyteller (Expressive)" },
  { value: "en-US-BrianMultilingualNeural", label: "Brian · Natural Documentary" },
  { value: "en-US-ChristopherNeural", label: "Christopher · Deep Authority" },
  { value: "en-US-GuyNeural", label: "Guy · Crisp Narrator" },
  { value: "en-US-AvaMultilingualNeural", label: "Ava · Expressive Female" },
  { value: "en-US-EmmaMultilingualNeural", label: "Emma · Clear Conversational" },
  { value: "en-US-AriaNeural", label: "Aria · Crisp & Energetic" },
  { value: "en-US-JennyNeural", label: "Jenny · Warm Female" },
  { value: "en-GB-RyanNeural", label: "Ryan · British Documentary" },
  { value: "en-GB-SoniaNeural", label: "Sonia · British Clear" },
];

export default function SettingsPage() {
  const { showToast } = useToast();

  // Channel Identity & Switch Niche
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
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

  const [nicheOptions, setNicheOptions] = useState<Record<string, any> | null>(null);
  const [selectedPresetNiche, setSelectedPresetNiche] = useState("");
  const [customSwitchNiche, setCustomSwitchNiche] = useState("");
  const [switchingNiche, setSwitchingNiche] = useState(false);
  const [analyzingChannel, setAnalyzingChannel] = useState(false);

  // Autopilot Buffer Checkpoints
  const [scheduleCfg, setScheduleCfg] = useState<Record<string, any> | null>(null);

  // Spend Guardrails & Free AI Pool
  const [budget, setBudget] = useState<Record<string, any> | null>(null);
  const [pricing, setPricing] = useState<Array<Record<string, any>>>([]);
  const [llmPool, setLlmPool] = useState<Record<string, any> | null>(null);

  // Royalty-Free Music Library
  const [music, setMusic] = useState<Array<Record<string, any>>>([]);
  const [musicFile, setMusicFile] = useState<File | null>(null);
  const [musicSourceType, setMusicSourceType] = useState("youtube_audio_library");
  const [musicLicenseName, setMusicLicenseName] = useState("YouTube Audio Library License");
  const [musicLicensor, setMusicLicensor] = useState("");
  const [onlineQuery, setOnlineQuery] = useState("ambient storytelling");
  const [onlineResults, setOnlineResults] = useState<Array<Record<string, any>>>([]);
  const [searchingMusic, setSearchingMusic] = useState(false);

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = () => {
    apiRequest<ChannelProfile | null>("/api/v1/channel")
      .then((ch) => {
        setChannel(ch);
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
    apiRequest<Record<string, any>>("/api/v1/autopilot/schedule").then(setScheduleCfg).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/budget").then(setBudget).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/billing/pricing").then(setPricing).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library").then(setMusic).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/llm-pool").then(setLlmPool).catch(() => null);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const saveChannelIdentity = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setErrorMsg(null);
    setSaving(true);
    try {
      const updated = await apiRequest<ChannelProfile>("/api/v1/channel", {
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
      setChannel(updated);
      showToast("Channel settings saved.", "success");
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to save channel profile.";
      setErrorMsg(m);
      showToast(m, "error");
    } finally {
      setSaving(false);
    }
  };

  const handleApplySwitchNiche = async (target: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => {
    if (!target.niche.trim()) return;
    setSwitchingNiche(true);
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ profile: ChannelProfile; archived_draft_ideas: number }>(
        "/api/v1/channel/switch-niche",
        {
          method: "POST",
          body: JSON.stringify({
            ...target,
            archive_stale_drafts: true,
          }),
        }
      );
      setCustomSwitchNiche("");
      setSelectedPresetNiche("");
      showToast("Niche updated. Your past videos and analytics are preserved.", "success");
      setNiche(res.profile.niche);
      loadAll();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to switch niche.";
      setErrorMsg(m);
      showToast(m, "error");
    } finally {
      setSwitchingNiche(false);
    }
  };

  const handleAnalyzeChannel = async () => {
    setAnalyzingChannel(true);
    setErrorMsg(null);
    try {
      const res = await apiRequest<Record<string, any>>("/api/v1/youtube/analyze-channel", { method: "POST" });
      showToast(`Channel analyzed. Suggested niche: "${res.detected_niche}".`, "success");
      loadAll();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Connect your YouTube channel first in Review & Publish.";
      setErrorMsg(m);
      showToast(m, "error");
    } finally {
      setAnalyzingChannel(false);
    }
  };

  const handleSaveBudget = async (nextBudget?: Record<string, any>) => {
    const payload = nextBudget || budget;
    if (!payload) return;
    setErrorMsg(null);
    setSaving(true);
    try {
      const updated = await apiRequest<Record<string, any>>("/api/v1/billing/budget", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setBudget(updated);
      showToast("Spend guardrails updated.", "success");
    } catch (err) {
      const m = err instanceof Error ? err.message : "Could not save spend guardrails.";
      setErrorMsg(m);
      showToast(m, "error");
    } finally {
      setSaving(false);
    }
  };

  const handleResetModelPool = async () => {
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ pool: Record<string, any> }>("/api/v1/billing/llm-pool/reset-cooldowns", {
        method: "POST",
      });
      setLlmPool(res.pool);
      showToast("Free model pool refreshed. Available models are ready.", "success");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not reset model pool.", "error");
    }
  };

  const handleToggleBuffer = async () => {
    if (!scheduleCfg) return;
    try {
      const updated = await apiRequest<Record<string, any>>("/api/v1/autopilot/schedule", {
        method: "PUT",
        body: JSON.stringify({
          enabled: !scheduleCfg.enabled,
          target_script_buffer: scheduleCfg.target_script_buffer || 2,
        }),
      });
      setScheduleCfg((prev) => ({ ...(prev || {}), ...updated }));
      showToast(updated.enabled ? "Hands-Free Buffer turned on." : "Hands-Free Buffer paused.", "success");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to update buffer setting.", "error");
    }
  };

  const handleUploadMusic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!musicFile) return;
    setErrorMsg(null);
    const fd = new FormData();
    fd.append("file", musicFile);
    fd.append("source_type", musicSourceType);
    fd.append("license_name", musicLicenseName);
    fd.append("licensor_name", musicLicensor);
    fd.append("commercial_use_allowed", "true");
    try {
      await apiRequest("/api/v1/assets/music-library", { method: "POST", body: fd });
      setMusicFile(null);
      showToast("Licensed music track added to your library.", "success");
      loadAll();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Failed to upload track.";
      setErrorMsg(m);
      showToast(m, "error");
    }
  };

  const freeModeActive = !budget || (!budget.allow_paid_api_calls && Number(budget.monthly_budget_usd) === 0);

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      {/* Page Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Your channel &amp; studio controls
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">Make the studio yours.</h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Change your niche whenever you like, tune your approval checkpoints, and keep spending predictable.
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium ${getBadgeClasses(
            channel?.youtube_channel_id ? "green" : "neutral"
          )}`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              channel?.youtube_channel_id ? "bg-[#42D6A0]" : "bg-studio-subtle"
            }`}
          />
          {channel?.youtube_channel_id ? `Connected: ${channel.youtube_channel_title || "YouTube"}` : "Channel local"}
        </span>
      </div>

      {errorMsg && (
        <div className="rounded-[12px] border border-[#522432] bg-[#2F171F]/80 px-4 py-2.5 text-[12px] text-[#FF9AA8]">
          {errorMsg}
        </div>
      )}

      {/* $0 Mode Guard Banner */}
      <div
        className={`rounded-[16px] border px-5 py-4 flex flex-wrap items-center justify-between gap-3 ${
          freeModeActive
            ? "border-[#264C3F] bg-gradient-to-r from-[#11261F] to-[#12111D]"
            : "border-[#3D3169] bg-gradient-to-r from-[#1D1833] to-[#12111D]"
        }`}
      >
        <div className="space-y-0.5">
          <div className="text-[14px] font-semibold text-studio-text">
            {freeModeActive ? "$0 Free Mode Active" : "Custom Spend Guardrail Configured"}
          </div>
          <p className="text-[12px] text-studio-muted">
            {freeModeActive
              ? "No paid API usage unless you explicitly switch it on. Monthly spend cap is $0.00."
              : `Paid API calls require explicit permission and are capped at $${Number(budget?.monthly_budget_usd || 0).toFixed(2)}/mo.`}
          </p>
        </div>
        <span className={`rounded-full border px-3 py-1 text-[11px] font-semibold ${getBadgeClasses(freeModeActive ? "green" : "purple")}`}>
          Spend protected
        </span>
      </div>

      {/* 4-Card Workspace Grid matching Mockup Screen 6 */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
        {/* Card 1: Channel Identity & Niche */}
        <section className="studio-card p-5 space-y-4">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">Channel identity &amp; niche</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Your creative direction can evolve anytime without losing your video history.
            </p>
          </div>

          <form onSubmit={saveChannelIdentity} className="space-y-3.5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Channel name</label>
                <input
                  required
                  value={channelName}
                  onChange={(e) => setChannelName(e.target.value)}
                  placeholder="Frame by Frame"
                  className="studio-input"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">YouTube handle</label>
                <input
                  value={channelHandle}
                  onChange={(e) => setChannelHandle(e.target.value)}
                  placeholder="@framebyframe"
                  className="studio-input"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Current niche</label>
              <input
                required
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                placeholder="e.g. Technology Explained"
                className="studio-input"
              />
            </div>

            {/* Quick Niche Switcher */}
            <div className="studio-subcard p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[12px] font-medium text-studio-text">Switch niche cleanly</span>
                {nicheOptions?.youtube_analysis?.detected_niche && (
                  <button
                    type="button"
                    disabled={switchingNiche}
                    onClick={() => handleApplySwitchNiche(nicheOptions.youtube_analysis)}
                    className="text-[11px] text-[#83EDC3] hover:underline"
                  >
                    Restore YouTube match
                  </button>
                )}
              </div>

              <div className="flex flex-col sm:flex-row gap-2">
                <select
                  aria-label="Choose niche preset"
                  value={selectedPresetNiche}
                  onChange={(e) => setSelectedPresetNiche(e.target.value)}
                  className="studio-input flex-1"
                >
                  <option value="">Choose a preset niche...</option>
                  {(nicheOptions?.presets || []).map((p: any) => (
                    <option key={p.label} value={p.label}>
                      {p.label} — {p.niche}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={switchingNiche || (!selectedPresetNiche && customSwitchNiche.trim().length < 2)}
                  onClick={() => {
                    if (customSwitchNiche.trim().length >= 2) {
                      handleApplySwitchNiche({ niche: customSwitchNiche.trim() });
                    } else if (selectedPresetNiche) {
                      const preset = (nicheOptions?.presets || []).find((p: any) => p.label === selectedPresetNiche);
                      if (preset) handleApplySwitchNiche(preset);
                    }
                  }}
                  className="studio-btn-primary shrink-0"
                >
                  {switchingNiche ? "Switching..." : "Apply niche"}
                </button>
              </div>
              <input
                value={customSwitchNiche}
                onChange={(e) => setCustomSwitchNiche(e.target.value)}
                placeholder="Or enter any custom niche..."
                className="studio-input text-[12px]"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Voice narrator</label>
                <select
                  value={voiceName}
                  onChange={(e) => setVoiceName(e.target.value)}
                  className="studio-input"
                >
                  {VOICE_OPTIONS.map((v) => (
                    <option key={v.value} value={v.value}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Target duration (seconds)</label>
                <select
                  value={durationTarget}
                  onChange={(e) => setDurationTarget(Number(e.target.value))}
                  className="studio-input"
                >
                  <option value={30}>15–30 seconds</option>
                  <option value={55}>45–60 seconds (Default Shorts)</option>
                  <option value={75}>60–90 seconds</option>
                  <option value={120}>90–180 seconds</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Target audience</label>
              <input
                required
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                placeholder="Curious viewers who love sharp explanations"
                className="studio-input"
              />
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Editorial style &amp; direction</label>
              <textarea
                required
                rows={2}
                value={editorialDirection}
                onChange={(e) => setEditorialDirection(e.target.value)}
                placeholder="Describe your voice, originality standard, and what clichés to avoid..."
                className="studio-input"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-studio-border/70">
              <button
                type="button"
                disabled={analyzingChannel}
                onClick={handleAnalyzeChannel}
                className="studio-btn"
              >
                <Sparkles className="h-3.5 w-3.5 text-[#C7B8FF]" />
                <span>{analyzingChannel ? "Analyzing..." : "Analyze my YouTube channel"}</span>
              </button>

              <button type="submit" disabled={saving} className="studio-btn-primary">
                <Save className="h-3.5 w-3.5" />
                <span>{saving ? "Saving..." : "Save channel identity"}</span>
              </button>
            </div>
          </form>
        </section>

        {/* Card 2: Free AI Engine & Spend Guardrails */}
        <section className="studio-card p-5 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">Free AI engine &amp; spend guardrails</h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                Live model availability. Paid services stay off until you explicitly opt in.
              </p>
            </div>
            <Cpu className="h-4 w-4 text-[#C7B8FF] shrink-0 mt-1" />
          </div>

          {budget && (
            <div className="divide-y divide-studio-border">
              <div className="py-3 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">Maximum spend per month</div>
                  <div className="text-[11px] text-studio-muted">Hard cap across all optional paid services (USD).</div>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={0}
                    step={0.5}
                    value={budget.monthly_budget_usd}
                    onChange={(e) => setBudget({ ...budget, monthly_budget_usd: Number(e.target.value) })}
                    className="studio-input w-24 text-right font-mono"
                  />
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => handleSaveBudget()}
                    className="studio-btn text-[11px] py-1.5"
                  >
                    Save
                  </button>
                </div>
              </div>

              <div className="py-3 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">Allow paid AI APIs</div>
                  <div className="text-[11px] text-studio-muted">Explicit permission required before any paid call runs.</div>
                </div>
                <SwitchToggle
                  checked={Boolean(budget.allow_paid_api_calls)}
                  disabled={saving}
                  ariaLabel="Allow paid AI APIs"
                  onChange={() => {
                    const updated = { ...budget, allow_paid_api_calls: !budget.allow_paid_api_calls };
                    setBudget(updated);
                    handleSaveBudget(updated);
                  }}
                />
              </div>
            </div>
          )}

          {/* Free Model Pool Status */}
          <div className="space-y-2.5 pt-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
                Free model rotation pool
              </span>
              {llmPool && (
                <span className="text-[11px] text-[#83EDC3]">
                  {llmPool.available_gemini_count ?? 0}/{llmPool.gemini_models?.length ?? 0} ready
                </span>
              )}
            </div>

            {llmPool?.gemini_models?.length ? (
              <div className="space-y-2">
                {llmPool.gemini_models.slice(0, 6).map((m: any) => {
                  const ready = m.status === "available";
                  return (
                    <div
                      key={m.model}
                      className="studio-subcard px-3.5 py-2.5 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="text-[12px] font-medium text-studio-text truncate">{m.model}</div>
                        <div className="text-[11px] text-studio-muted">
                          {ready ? "Ready for requests" : `Rate limit resets in ${Math.max(1, Math.ceil((m.cooldown_sec_remaining || 60) / 60))} min`}
                        </div>
                      </div>
                      <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses(ready ? "green" : "yellow")}`}>
                        {ready ? "Ready" : "Cooling down"}
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="studio-subcard px-3.5 py-3 text-[12px] text-studio-muted">
                Checking free model pool availability...
              </div>
            )}

            <button type="button" onClick={handleResetModelPool} className="studio-btn">
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Reset model pool</span>
            </button>
          </div>

          {/* Advanced Technical Pricing & Quotas Drawer */}
          {budget && (
            <details className="pt-2 border-t border-studio-border/70">
              <summary className="cursor-pointer inline-flex items-center gap-1.5 text-[12px] font-medium text-studio-muted hover:text-studio-text">
                <ChevronDown className="h-3.5 w-3.5" />
                <span>Advanced · Provider pricing &amp; optional API toggles</span>
              </summary>

              <div className="mt-3 space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Max / Video ($)</label>
                    <input
                      type="number"
                      step="0.25"
                      value={budget.max_cost_per_video_usd}
                      onChange={(e) => setBudget({ ...budget, max_cost_per_video_usd: Number(e.target.value) })}
                      className="studio-input font-mono text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Max Video Sec</label>
                    <input
                      type="number"
                      value={budget.max_generated_video_seconds}
                      onChange={(e) => setBudget({ ...budget, max_generated_video_seconds: Number(e.target.value) })}
                      className="studio-input font-mono text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Max Scene Regens</label>
                    <input
                      type="number"
                      value={budget.max_regens_per_scene ?? 2}
                      onChange={(e) => setBudget({ ...budget, max_regens_per_scene: Number(e.target.value) })}
                      className="studio-input font-mono text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Dev Credits ($)</label>
                    <input
                      type="number"
                      step="0.5"
                      value={budget.gemini_developer_credits_balance_usd}
                      onChange={(e) =>
                        setBudget({ ...budget, gemini_developer_credits_balance_usd: Number(e.target.value) })
                      }
                      className="studio-input font-mono text-[12px]"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[12px]">
                  <label className="flex items-center gap-2 text-studio-muted">
                    <input
                      type="checkbox"
                      checked={Boolean(budget.video_generation_enabled)}
                      onChange={(e) => setBudget({ ...budget, video_generation_enabled: e.target.checked })}
                    />
                    <span>Paid Video API</span>
                  </label>
                  <label className="flex items-center gap-2 text-studio-muted">
                    <input
                      type="checkbox"
                      checked={Boolean(budget.image_generation_enabled)}
                      onChange={(e) => setBudget({ ...budget, image_generation_enabled: e.target.checked })}
                    />
                    <span>Paid Image API</span>
                  </label>
                  <label className="flex items-center gap-2 text-studio-muted">
                    <input
                      type="checkbox"
                      checked={Boolean(budget.tts_enabled)}
                      onChange={(e) => setBudget({ ...budget, tts_enabled: e.target.checked })}
                    />
                    <span>Google Cloud TTS</span>
                  </label>
                </div>

                <button type="button" onClick={() => handleSaveBudget()} className="studio-btn text-[11px]">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#42D6A0]" />
                  <span>Save advanced budget limits</span>
                </button>

                {pricing.length > 0 && (
                  <div className="overflow-x-auto border border-studio-border rounded-[10px]">
                    <table className="w-full text-left text-[11px] font-mono">
                      <thead className="bg-studio-panel2 text-studio-subtle border-b border-studio-border">
                        <tr>
                          <th className="py-2 px-2.5">Provider</th>
                          <th className="py-2 px-2.5">Model</th>
                          <th className="py-2 px-2.5">Unit ($)</th>
                          <th className="py-2 px-2.5">Free/Mo</th>
                          <th className="py-2 px-2.5" />
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-studio-border">
                        {pricing.map((p, idx) => (
                          <tr key={p.id}>
                            <td className="py-1.5 px-2.5 text-studio-text">{p.provider}</td>
                            <td className="py-1.5 px-2.5 text-[#92C6FF]">{p.model}</td>
                            <td className="py-1.5 px-2.5">
                              <input
                                type="number"
                                step="0.000001"
                                value={p.unit_price_usd}
                                onChange={(e) => {
                                  const next = [...pricing];
                                  next[idx] = { ...p, unit_price_usd: Number(e.target.value) };
                                  setPricing(next);
                                }}
                                className="w-20 rounded border border-studio-border bg-studio-bg px-1.5 py-0.5 text-white"
                              />
                            </td>
                            <td className="py-1.5 px-2.5">
                              <input
                                type="number"
                                value={p.free_monthly_units}
                                onChange={(e) => {
                                  const next = [...pricing];
                                  next[idx] = { ...p, free_monthly_units: Number(e.target.value) };
                                  setPricing(next);
                                }}
                                className="w-16 rounded border border-studio-border bg-studio-bg px-1.5 py-0.5 text-[#83EDC3]"
                              />
                            </td>
                            <td className="py-1.5 px-2.5 text-right">
                              <button
                                type="button"
                                onClick={async () => {
                                  await apiRequest("/api/v1/billing/pricing", {
                                    method: "PUT",
                                    body: JSON.stringify({
                                      provider: p.provider,
                                      model: p.model,
                                      operation_type: p.operation_type,
                                      unit_type: p.unit_type,
                                      unit_price_usd: Number(p.unit_price_usd),
                                      free_monthly_units: Number(p.free_monthly_units),
                                    }),
                                  });
                                  showToast(`Updated pricing for ${p.model}.`, "success");
                                }}
                                className="text-[#C7B8FF] hover:text-white"
                              >
                                Save
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </details>
          )}
        </section>

        {/* Card 3: Production Checkpoints */}
        <section className="studio-card p-5 space-y-2">
          <div className="pb-2">
            <h2 className="text-[16px] font-semibold text-studio-text">Production checkpoints</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Choose which decisions always pause for your personal review.
            </p>
          </div>

          <div className="divide-y divide-studio-border">
            <div className="py-3 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Approve every script &amp; storyboard first</div>
                <div className="text-[11px] text-studio-muted">Recommended before scene assembly runs.</div>
              </div>
              <SwitchToggle
                checked={requireStoryboardApproval}
                ariaLabel="Approve every script and storyboard"
                onChange={() => setRequireStoryboardApproval((v) => !v)}
              />
            </div>

            <div className="py-3 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Default AI / synthetic media disclosure</div>
                <div className="text-[11px] text-studio-muted">Pre-checked when AI-generated visuals are used.</div>
              </div>
              <SwitchToggle
                checked={defaultSyntheticMedia}
                ariaLabel="Default synthetic media disclosure"
                onChange={() => setDefaultSyntheticMedia((v) => !v)}
              />
            </div>

            <div className="py-3 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Approve final video before YouTube upload</div>
                <div className="text-[11px] text-studio-muted">Stage 1 mandatory owner check before private upload.</div>
              </div>
              <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses("green")}`}>
                <Check className="inline h-3 w-3 mr-1" />
                Always on
              </span>
            </div>

            <div className="py-3 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Require approval before public release</div>
                <div className="text-[11px] text-studio-muted">Stage 2 gate keeps every upload private until you confirm.</div>
              </div>
              <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium shrink-0 ${getBadgeClasses("green")}`}>
                <Check className="inline h-3 w-3 mr-1" />
                Always on
              </span>
            </div>

            {scheduleCfg && (
              <div className="py-3 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">Hands-Free Buffer</div>
                  <div className="text-[11px] text-studio-muted">
                    Keep up to {scheduleCfg.target_script_buffer || 2} researched scripts ready in Command Center.
                  </div>
                </div>
                <SwitchToggle
                  checked={Boolean(scheduleCfg.enabled)}
                  ariaLabel="Hands-Free Buffer"
                  onChange={handleToggleBuffer}
                />
              </div>
            )}
          </div>

          <div className="pt-2 flex justify-end">
            <button type="button" disabled={saving} onClick={() => saveChannelIdentity()} className="studio-btn">
              <Save className="h-3.5 w-3.5" />
              <span>Save checkpoint preferences</span>
            </button>
          </div>
        </section>

        {/* Card 4: Royalty-Free Music Library */}
        <section className="studio-card p-5 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">Royalty-free music library</h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                Use safe CC0 / CC-BY soundtracks or upload tracks you own the rights to.
              </p>
            </div>
            <Music className="h-4 w-4 text-[#83EDC3] shrink-0 mt-1" />
          </div>

          <div className="studio-subcard p-3.5 flex items-center justify-between gap-3">
            <div>
              <div className="text-[13px] font-semibold text-studio-text">Studio music vault</div>
              <div className="text-[11px] text-studio-muted">
                {music.length} cleared {music.length === 1 ? "track" : "tracks"} · Rights metadata saved automatically
              </div>
            </div>
            <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
              Licence checked
            </span>
          </div>

          {/* Search Openverse */}
          <div className="space-y-2.5">
            <div className="text-[12px] font-medium text-studio-text">Search Openverse commercial-safe library</div>
            <div className="flex gap-2">
              <input
                value={onlineQuery}
                onChange={(e) => setOnlineQuery(e.target.value)}
                placeholder="Mood or style (e.g. curious ambient, upbeat pulse)..."
                className="studio-input flex-1"
              />
              <button
                type="button"
                disabled={searchingMusic}
                onClick={async () => {
                  setSearchingMusic(true);
                  setErrorMsg(null);
                  try {
                    const res = await apiRequest<Array<Record<string, any>>>(
                      `/api/v1/assets/music-library/search-online?q=${encodeURIComponent(onlineQuery)}&limit=6`
                    );
                    setOnlineResults(res);
                    showToast(`Found ${res.length} cleared track option(s).`);
                  } catch (err) {
                    showToast(err instanceof Error ? err.message : "Music search failed.", "error");
                  } finally {
                    setSearchingMusic(false);
                  }
                }}
                className="studio-btn shrink-0"
              >
                {searchingMusic ? "Searching..." : "Search music"}
              </button>
            </div>

            {onlineResults.length > 0 && (
              <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                {onlineResults.map((track) => (
                  <div
                    key={track.id}
                    className="studio-subcard px-3 py-2.5 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-[12px] font-medium text-studio-text truncate">{track.title}</div>
                      <div className="text-[11px] text-studio-muted">
                        {track.creator} · {String(track.license || "").toUpperCase()} · Content ID risk:{" "}
                        <span className="text-[#83EDC3]">{track.safety?.content_id_risk || "low"}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await apiRequest("/api/v1/assets/music-library/fetch-online", {
                            method: "POST",
                            body: JSON.stringify(track),
                          });
                          showToast(`Added "${track.title}" with licence record.`, "success");
                          loadAll();
                        } catch (err) {
                          showToast(err instanceof Error ? err.message : "Download failed.", "error");
                        }
                      }}
                      className="studio-btn-primary text-[11px] py-1 px-2.5"
                    >
                      Download &amp; save
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Upload Owned Audio */}
          <form onSubmit={handleUploadMusic} className="studio-subcard p-3.5 space-y-2.5">
            <div className="text-[12px] font-medium text-studio-text">Upload music you own</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <input
                type="file"
                accept="audio/*"
                required
                onChange={(e) => setMusicFile(e.target.files?.[0] || null)}
                className="text-[11px] text-studio-muted file:mr-2 file:rounded-lg file:border file:border-studio-border file:bg-studio-surface file:px-2.5 file:py-1 file:text-[11px] file:text-studio-text"
              />
              <select
                value={musicSourceType}
                onChange={(e) => setMusicSourceType(e.target.value)}
                className="studio-input text-[12px]"
              >
                <option value="youtube_audio_library">YouTube Audio Library</option>
                <option value="channel_owned">Channel Owned</option>
                <option value="explicitly_licensed">Explicitly Licensed</option>
                <option value="public_domain">Public Domain</option>
              </select>
              <input
                required
                value={musicLicenseName}
                onChange={(e) => setMusicLicenseName(e.target.value)}
                placeholder="Licence name"
                className="studio-input text-[12px]"
              />
              <div className="flex gap-2">
                <input
                  value={musicLicensor}
                  onChange={(e) => setMusicLicensor(e.target.value)}
                  placeholder="Artist / Licensor"
                  className="studio-input text-[12px] flex-1"
                />
                <button type="submit" className="studio-btn shrink-0">
                  <Upload className="h-3.5 w-3.5" />
                  <span>Upload</span>
                </button>
              </div>
            </div>
          </form>

          {/* Saved Tracks Preview */}
          {music.length > 0 && (
            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {music.map((m) => (
                <div key={m.id} className="studio-subcard p-3 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-medium text-studio-text truncate">{m.storage_key}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${getBadgeClasses("green")}`}>
                      {m.license_name}
                    </span>
                  </div>
                  <AuthorizedAudio assetId={m.id} className="w-full h-8" />
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
