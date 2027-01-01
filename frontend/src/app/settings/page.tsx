"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Cpu,
  Music,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  Upload,
  Volume2,
} from "lucide-react";
import { apiRequest, apiRequestBlob } from "@/lib/api";
import { AuthorizedAudio } from "@/components/media/AuthorizedMedia";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { SearchInput } from "@/components/ui/SearchInput";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SwitchToggle } from "@/components/ui/SwitchToggle";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { useToast } from "@/components/ui/ToastProvider";
import { getMusicLicenseInfo } from "@/lib/status";
import type { ChannelProfile, MusicTrackItem } from "@/lib/types";

const KOKORO_FALLBACK_VOICES = [
  { id: "am_michael", label: "Michael · Warm Storyteller (US Male)" },
  { id: "am_adam", label: "Adam · Crisp Authority (US Male)" },
  { id: "am_fenrir", label: "Fenrir · Deep Dramatic (US Male)" },
  { id: "bm_george", label: "George · British Documentary (UK Male)" },
  { id: "af_heart", label: "Heart · Expressive Lead (US Female)" },
  { id: "af_bella", label: "Bella · Conversational Bright (US Female)" },
  { id: "af_nova", label: "Nova · Crisp Modern Host (US Female)" },
  { id: "bf_emma", label: "Emma · Refined British Host (UK Female)" },
];

type SettingsSection = "identity" | "creative" | "checkpoints" | "freemode" | "music";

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
  const [section, setSection] = useState<SettingsSection>("identity");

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
  const [voiceProvider, setVoiceProvider] = useState("kokoro_tts");
  const [voiceName, setVoiceName] = useState("am_michael");
  const [speakingRate, setSpeakingRate] = useState(1.0);
  const [pitch, setPitch] = useState(0.0);
  const [visualSourceMode, setVisualSourceMode] = useState<"original_ai_only" | "stock_archive">("original_ai_only");
  const [durationTarget, setDurationTarget] = useState(55);
  const [defaultOutputFormat, setDefaultOutputFormat] = useState<"shorts_9x16" | "longform_16x9">("shorts_9x16");
  const [requireStoryboardApproval, setRequireStoryboardApproval] = useState(true);
  const [defaultSyntheticMedia, setDefaultSyntheticMedia] = useState(true);

  const [nicheOptions, setNicheOptions] = useState<Record<string, any> | null>(null);
  const [selectedPresetNiche, setSelectedPresetNiche] = useState("");
  const [customSwitchNiche, setCustomSwitchNiche] = useState("");
  const [switchingNiche, setSwitchingNiche] = useState(false);
  const [analyzingChannel, setAnalyzingChannel] = useState(false);

  const [scheduleCfg, setScheduleCfg] = useState<Record<string, any> | null>(null);
  const [budget, setBudget] = useState<Record<string, any> | null>(null);
  const [pricing, setPricing] = useState<Array<Record<string, any>>>([]);
  const [llmPool, setLlmPool] = useState<Record<string, any> | null>(null);
  const [visualEngine, setVisualEngine] = useState<Record<string, any> | null>(null);
  const [voiceEngine, setVoiceEngine] = useState<Record<string, any> | null>(null);
  const [auditioning, setAuditioning] = useState(false);
  const [auditionUrl, setAuditionUrl] = useState<string | null>(null);
  const [elApiKey, setElApiKey] = useState("");
  const [savingEl, setSavingEl] = useState(false);

  const [cfAccountId, setCfAccountId] = useState("");
  const [cfAiToken, setCfAiToken] = useState("");
  const [cfR2AccessKey, setCfR2AccessKey] = useState("");
  const [cfR2SecretKey, setCfR2SecretKey] = useState("");
  const [cfR2Bucket, setCfR2Bucket] = useState("");
  const [savingCf, setSavingCf] = useState(false);

  const [music, setMusic] = useState<MusicTrackItem[]>([]);
  const [musicSearch, setMusicSearch] = useState("");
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
        setVoiceProvider(String(ch.default_voice_profile?.provider || "kokoro_tts"));
        setVoiceName(String(ch.default_voice_profile?.voice_name || "am_michael"));
        setSpeakingRate(Number(ch.default_voice_profile?.speaking_rate ?? 1.0));
        setPitch(Number(ch.default_voice_profile?.pitch ?? 0.0));
        setVisualSourceMode(
          ch.default_voice_profile?.visual_source_mode === "stock_archive" ? "stock_archive" : "original_ai_only"
        );
        setDurationTarget(ch.default_duration_target_sec);
        setDefaultOutputFormat(ch.default_output_format === "longform_16x9" ? "longform_16x9" : "shorts_9x16");
        setRequireStoryboardApproval(ch.require_storyboard_approval);
        setDefaultSyntheticMedia(ch.default_contains_synthetic_media);
      })
      .catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/channel/niche-options").then(setNicheOptions).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/autopilot/schedule").then(setScheduleCfg).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/budget").then(setBudget).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/billing/pricing").then(setPricing).catch(() => null);
    apiRequest<MusicTrackItem[]>("/api/v1/assets/music-library").then(setMusic).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/llm-pool").then(setLlmPool).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/visual-engine").then(setVisualEngine).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/voice-engine").then(setVoiceEngine).catch(() => null);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const saveChannelIdentity = async (
    e?: React.FormEvent,
    overrideVisualMode?: "original_ai_only" | "stock_archive"
  ) => {
    if (e) e.preventDefault();
    setErrorMsg(null);
    setSaving(true);
    try {
      const nextVisualMode = overrideVisualMode ?? visualSourceMode;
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
            ...(channel?.default_voice_profile || {}),
            provider: voiceProvider,
            voice_name: voiceName,
            speaking_rate: Number(speakingRate),
            pitch: Number(pitch),
            visual_source_mode: nextVisualMode,
          },
          default_duration_target_sec: Number(durationTarget),
          default_output_format: defaultOutputFormat,
          require_storyboard_approval: requireStoryboardApproval,
          default_contains_synthetic_media: defaultSyntheticMedia,
          default_made_for_kids: false,
        }),
      });
      setChannel(updated);
      setVisualSourceMode(nextVisualMode);
      showToast("Studio settings saved.", "success");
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
      const res = await apiRequest<{ profile: ChannelProfile }>("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({ ...target, archive_stale_drafts: true }),
      });
      setCustomSwitchNiche("");
      setSelectedPresetNiche("");
      setNiche(res.profile.niche);
      showToast(`Switched niche to "${res.profile.niche}". History preserved.`, "success");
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
      const m = err instanceof Error ? err.message : "Connect YouTube first in Review Queue.";
      setErrorMsg(m);
      showToast(m, "error");
    } finally {
      setAnalyzingChannel(false);
    }
  };

  const handleSaveBudget = async (nextBudget?: Record<string, any>) => {
    const payload = nextBudget || budget;
    if (!payload) return;
    setSaving(true);
    setErrorMsg(null);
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
    try {
      const res = await apiRequest<{ pool: Record<string, any> }>("/api/v1/billing/llm-pool/reset-cooldowns", {
        method: "POST",
      });
      setLlmPool(res.pool);
      showToast("Free model pool reset.", "success");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Reset failed.", "error");
    }
  };

  const handleSaveCloudflare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cfAccountId.trim()) return;
    setSavingCf(true);
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ detail?: string; verified?: boolean }>("/api/v1/billing/cloudflare/configure", {
        method: "POST",
        body: JSON.stringify({
          account_id: cfAccountId.trim(),
          ai_api_token: cfAiToken.trim() || null,
          r2_access_key_id: cfR2AccessKey.trim() || null,
          r2_secret_access_key: cfR2SecretKey.trim() || null,
          r2_bucket_name: cfR2Bucket.trim() || null,
          verify_flux: Boolean(cfAiToken.trim()),
        }),
      });
      setCfAiToken("");
      setCfR2SecretKey("");
      showToast(res.detail || "Cloudflare credentials encrypted and saved.", "success");
      loadAll();
    } catch (err) {
      const m = err instanceof Error ? err.message : "Cloudflare configuration failed.";
      setErrorMsg(m);
      showToast(m, "error");
    } finally {
      setSavingCf(false);
    }
  };

  const handleSaveElevenLabs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (elApiKey.trim().length < 10) return;
    setSavingEl(true);
    try {
      const res = await apiRequest<{ detail?: string }>("/api/v1/billing/elevenlabs/configure", {
        method: "POST",
        body: JSON.stringify({ api_key: elApiKey.trim() }),
      });
      setElApiKey("");
      showToast(res.detail || "ElevenLabs free-tier key saved.", "success");
      loadAll();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not save ElevenLabs key.", "error");
    } finally {
      setSavingEl(false);
    }
  };

  const handleAuditionVoice = async () => {
    setAuditioning(true);
    try {
      const blob = await apiRequestBlob("/api/v1/billing/voice-preview", {
        method: "POST",
        body: JSON.stringify({
          provider: voiceProvider,
          voice_name: voiceName,
          speaking_rate: Number(speakingRate),
          pitch: Number(pitch),
        }),
      });
      if (auditionUrl) URL.revokeObjectURL(auditionUrl);
      const nextUrl = URL.createObjectURL(blob);
      setAuditionUrl(nextUrl);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Voice audition failed.", "error");
    } finally {
      setAuditioning(false);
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
      showToast(updated.enabled ? "Hands-Free Buffer turned ON." : "Hands-Free Buffer paused.", "success");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Update failed.", "error");
    }
  };

  const handleUploadMusic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!musicFile) return;
    const fd = new FormData();
    fd.append("file", musicFile);
    fd.append("source_type", musicSourceType);
    fd.append("license_name", musicLicenseName);
    fd.append("licensor_name", musicLicensor);
    fd.append("commercial_use_allowed", "true");
    try {
      await apiRequest("/api/v1/assets/music-library", { method: "POST", body: fd });
      setMusicFile(null);
      showToast("Music track added with license record.", "success");
      loadAll();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Upload failed.", "error");
    }
  };

  const freeModeVerified = Boolean(budget) && !budget?.allow_paid_api_calls && Number(budget?.monthly_budget_usd) === 0;
  const filteredMusic = music.filter((m) => {
    const q = musicSearch.trim().toLowerCase();
    if (!q) return true;
    const info = getMusicLicenseInfo(m);
    return `${m.storage_key} ${info.licenseName} ${info.licensorName}`.toLowerCase().includes(q);
  });

  const navItems: Array<{ id: SettingsSection; label: string }> = [
    { id: "identity", label: "Channel Identity" },
    { id: "creative", label: "Creative Defaults" },
    { id: "checkpoints", label: "Production Checkpoints" },
    { id: "freemode", label: "Free Mode & AI Engine" },
    { id: "music", label: "Music Library" },
  ];

  return (
    <div className="max-w-[1280px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Studio Settings"
        title="Configure your studio"
        subtitle="Manage channel identity, narrator defaults, mandatory checkpoints, free-mode guardrails, and cleared music."
        actions={
          <StatusBadge tone={channel?.youtube_channel_id ? "green" : "neutral"} dot size="sm">
            {channel?.youtube_channel_id ? `YouTube: ${channel.youtube_channel_title || "Connected"}` : "Local studio"}
          </StatusBadge>
        }
      />

      {errorMsg && <ErrorBanner message={errorMsg} onDismiss={() => setErrorMsg(null)} />}

      {/* Unmistakable Free Mode Banner */}
      <div
        className={`rounded-[12px] border px-5 py-4 flex flex-wrap items-center justify-between gap-3 ${
          freeModeVerified
            ? "border-[#65D9AF]/30 bg-[#65D9AF]/10"
            : budget
              ? "border-[#F5F5F7]/30 bg-[#F5F5F7]/10"
              : "border-studio-border bg-studio-surface"
        }`}
      >
        <div className="space-y-0.5">
          <div className={`text-[14px] font-semibold ${freeModeVerified ? "text-studio-emerald" : "text-studio-text"}`}>
            {freeModeVerified
              ? "FREE MODE ACTIVE"
              : budget
                ? `Custom Spend Cap · $${Number(budget.monthly_budget_usd).toFixed(2)}/mo`
                : "Checking spend settings..."}
          </div>
          <p className="text-[12px] text-studio-muted">
            {freeModeVerified
              ? "Paid API calls are turned OFF. Current monthly cap is $0.00."
              : budget
                ? `Current spend: $${Number(budget.monthly_spend_usd || 0).toFixed(2)} · Paid APIs ${budget.allow_paid_api_calls ? "enabled (opt-in)" : "disabled"}.`
                : "Loading verified billing configuration from backend."}
          </p>
        </div>
        <StatusBadge tone={freeModeVerified ? "green" : "purple"} dot size="sm">
          {freeModeVerified ? "Protected ($0.00 cap)" : "Guarded"}
        </StatusBadge>
      </div>

      {/* Section Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-studio-border pb-3" role="tablist">
        {navItems.map((item) => {
          const active = section === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSection(item.id)}
              className={`rounded-[8px] border px-3.5 py-2 text-[12px] font-medium transition-colors ${
                active
                  ? "bg-studio-elevated border-studio-borderStrong text-studio-text"
                  : "border-transparent text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {/* 1. CHANNEL IDENTITY */}
      {section === "identity" && (
        <section className="studio-card p-6 space-y-5 max-w-3xl">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">Channel Identity &amp; Niche</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Switching niches never deletes previous Shorts or historical analytics.
            </p>
          </div>

          <form onSubmit={saveChannelIdentity} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Channel name</label>
                <input
                  required
                  value={channelName}
                  onChange={(e) => setChannelName(e.target.value)}
                  className="studio-input"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">YouTube handle</label>
                <input
                  value={channelHandle}
                  onChange={(e) => setChannelHandle(e.target.value)}
                  placeholder="@yourhandle"
                  className="studio-input"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Current niche</label>
              <input required value={niche} onChange={(e) => setNiche(e.target.value)} className="studio-input" />
            </div>

            <div className="studio-subcard p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[12px] font-semibold text-studio-text">Switch Niche</span>
                {nicheOptions?.youtube_analysis?.detected_niche && (
                  <button
                    type="button"
                    disabled={switchingNiche}
                    onClick={() => handleApplySwitchNiche(nicheOptions.youtube_analysis)}
                    className="text-[11px] text-studio-emerald hover:underline"
                  >
                    Restore YouTube-matched niche ({nicheOptions.youtube_analysis.detected_niche})
                  </button>
                )}
              </div>
              <div className="flex flex-col sm:flex-row gap-2">
                <select
                  aria-label="Preset niche"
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
                <Button
                  variant="primary"
                  loading={switchingNiche}
                  disabled={!selectedPresetNiche && customSwitchNiche.trim().length < 2}
                  onClick={() => {
                    if (customSwitchNiche.trim().length >= 2) {
                      handleApplySwitchNiche({ niche: customSwitchNiche.trim() });
                    } else if (selectedPresetNiche) {
                      const preset = (nicheOptions?.presets || []).find((p: any) => p.label === selectedPresetNiche);
                      if (preset) handleApplySwitchNiche(preset);
                    }
                  }}
                >
                  Apply Niche
                </Button>
              </div>
              <input
                value={customSwitchNiche}
                onChange={(e) => setCustomSwitchNiche(e.target.value)}
                placeholder="Or enter a custom niche..."
                className="studio-input !text-[12px]"
              />
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Target audience</label>
              <input
                required
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                className="studio-input"
              />
            </div>

            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Editorial direction</label>
              <textarea
                required
                rows={3}
                value={editorialDirection}
                onChange={(e) => setEditorialDirection(e.target.value)}
                className="studio-input"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-studio-border">
              <Button
                loading={analyzingChannel}
                onClick={handleAnalyzeChannel}
                icon={<Sparkles className="h-3.5 w-3.5 text-studio-accent" />}
              >
                Analyze YouTube Channel
              </Button>
              <Button type="submit" variant="primary" loading={saving} icon={<Save className="h-3.5 w-3.5" />}>
                Save Identity
              </Button>
            </div>
          </form>
        </section>
      )}

      {/* 2. CREATIVE DEFAULTS */}
      {section === "creative" && (
        <section className="studio-card p-6 space-y-5 max-w-3xl">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">Creative Defaults</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Voice, duration, and visual defaults used for every new Short.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Expressive Voice Engine</label>
              <select
                value={voiceProvider}
                onChange={(e) => {
                  const nextProv = e.target.value;
                  setVoiceProvider(nextProv);
                  const provObj = (voiceEngine?.providers || []).find((p: any) => p.id === nextProv);
                  const firstVoice = provObj?.voices?.[0]?.id;
                  if (firstVoice) setVoiceName(firstVoice);
                }}
                className="studio-input"
              >
                <option value="kokoro_tts">Kokoro-82M Studio Neural ($0 Unlimited · Recommended)</option>
                <option value="cloudflare_aura">Cloudflare Deepgram Aura-2 ($0 Free Tier)</option>
                <option value="elevenlabs_free">ElevenLabs Free Tier ($0 · 10k chars/mo)</option>
                <option value="edge_tts">Edge Neural TTS ($0 Voice-Locked)</option>
                <option value="google_cloud_tts">Google Cloud TTS (Paid Opt-in)</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">Narrator voice</label>
              <select value={voiceName} onChange={(e) => setVoiceName(e.target.value)} className="studio-input">
                {(() => {
                  const provObj = (voiceEngine?.providers || []).find((p: any) => p.id === voiceProvider);
                  const list =
                    provObj?.voices?.length > 0
                      ? provObj.voices
                      : voiceProvider === "kokoro_tts"
                        ? KOKORO_FALLBACK_VOICES
                        : VOICE_OPTIONS.map((v) => ({ id: v.value, label: v.label }));
                  const hasSelected = list.some((v: any) => v.id === voiceName);
                  return (
                    <>
                      {!hasSelected && voiceName && (
                        <option value={voiceName}>{voiceName} (Saved · Auto-mapped)</option>
                      )}
                      {list.map((v: any) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </>
                  );
                })()}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">
                Speaking rate ({speakingRate.toFixed(2)}×)
              </label>
              <input
                type="range"
                min={0.8}
                max={1.25}
                step={0.05}
                value={speakingRate}
                onChange={(e) => setSpeakingRate(Number(e.target.value))}
                className="w-full accent-[#F5F5F7]"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">
                Default format (new productions only)
              </label>
              <select
                value={defaultOutputFormat}
                onChange={(e) => {
                  const next = e.target.value === "longform_16x9" ? "longform_16x9" : "shorts_9x16";
                  setDefaultOutputFormat(next);
                  if (next === "longform_16x9" && durationTarget < 180) {
                    setDurationTarget(300);
                  } else if (next === "shorts_9x16" && durationTarget > 180) {
                    setDurationTarget(55);
                  }
                }}
                className="studio-input"
              >
                <option value="shorts_9x16">YouTube Short (9:16 · 15–180s)</option>
                <option value="longform_16x9">Long-Form Video (16:9 · 180–1800s)</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1">
                {defaultOutputFormat === "longform_16x9"
                  ? `Default duration (${durationTarget}s · 180–1800s)`
                  : `Default duration (${durationTarget}s · 15–180s)`}
              </label>
              <input
                type="number"
                min={defaultOutputFormat === "longform_16x9" ? 180 : 15}
                max={defaultOutputFormat === "longform_16x9" ? 1800 : 180}
                value={durationTarget}
                onChange={(e) => setDurationTarget(Number(e.target.value))}
                className="studio-input font-mono"
              />
            </div>
          </div>

          <div className="studio-subcard p-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
                <Volume2 className="h-3.5 w-3.5 text-studio-emerald" />
                <span>Audition Expressive Voiceover</span>
              </div>
              <p className="text-[11px] text-studio-muted">
                Every Short uses beat-by-beat Hook/Facts/Conclusion inflection + studio vocal mastering with locked speaker identity.
              </p>
            </div>
            <Button size="sm" loading={auditioning} onClick={handleAuditionVoice} icon={<Volume2 className="h-3.5 w-3.5" />}>
              Audition Voice
            </Button>
            {auditionUrl && (
              <audio controls autoPlay src={auditionUrl} className="w-full h-8 mt-1" />
            )}
          </div>

          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Brand voice tone</label>
            <input
              value={brandVoiceTone}
              onChange={(e) => setBrandVoiceTone(e.target.value)}
              className="studio-input"
            />
          </div>

          <div>
            <label className="block text-[11px] font-medium text-studio-subtle mb-1">Visual style guide</label>
            <textarea
              rows={3}
              value={visualStyleGuide}
              onChange={(e) => setVisualStyleGuide(e.target.value)}
              className="studio-input"
            />
          </div>

          <div className="studio-subcard p-3.5 text-[12px] text-studio-muted">
            Caption styling (bold word-pop highlight, high contrast outline, bottom Shorts safe-zone framing) and sidechain audio ducking are managed automatically by the FFmpeg pipeline.
          </div>

          <div className="flex justify-end">
            <Button variant="primary" loading={saving} onClick={() => saveChannelIdentity()} icon={<Save className="h-3.5 w-3.5" />}>
              Save Creative Defaults
            </Button>
          </div>
        </section>
      )}

      {/* 3. PRODUCTION CHECKPOINTS */}
      {section === "checkpoints" && (
        <section className="studio-card p-6 space-y-4 max-w-3xl">
          <div>
            <h2 className="text-[16px] font-semibold text-studio-text">Production Checkpoints</h2>
            <p className="text-[12px] text-studio-muted mt-0.5">
              Understand exactly where the studio pauses for your input. Public publishing always requires human approval.
            </p>
          </div>

          <div className="divide-y divide-studio-border">
            <div className="py-3.5 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Pause for script &amp; storyboard review</div>
                <div className="text-[12px] text-studio-muted">
                  Lets you inspect planned visuals and sources before media assembly runs.
                </div>
              </div>
              <SwitchToggle
                checked={requireStoryboardApproval}
                ariaLabel="Pause for script and storyboard review"
                onChange={() => setRequireStoryboardApproval((v) => !v)}
              />
            </div>

            <div className="py-3.5 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Default synthetic / AI media disclosure</div>
                <div className="text-[12px] text-studio-muted">
                  Pre-selects YouTube&apos;s altered/synthetic media flag during Stage 1 review.
                </div>
              </div>
              <SwitchToggle
                checked={defaultSyntheticMedia}
                ariaLabel="Default synthetic media disclosure"
                onChange={() => setDefaultSyntheticMedia((v) => !v)}
              />
            </div>

            {scheduleCfg && (
              <div className="py-3.5 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">Hands-Free Buffer</div>
                  <div className="text-[12px] text-studio-muted">
                    Keeps up to {scheduleCfg.target_script_buffer || 2} vetted scripts ready in your Command Center inbox.
                  </div>
                </div>
                <SwitchToggle
                  checked={Boolean(scheduleCfg.enabled)}
                  ariaLabel="Hands-Free Buffer"
                  onChange={handleToggleBuffer}
                />
              </div>
            )}

            <div className="py-3.5 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Stage 1 · Approve before private upload</div>
                <div className="text-[12px] text-studio-muted">Mandatory server-enforced human gate.</div>
              </div>
              <StatusBadge tone="green">
                <Check className="h-3 w-3" /> Always on
              </StatusBadge>
            </div>

            <div className="py-3.5 flex items-center justify-between gap-4">
              <div>
                <div className="text-[13px] font-medium text-studio-text">Stage 2 · Approve before public release</div>
                <div className="text-[12px] text-studio-muted">Mandatory human gate after YouTube processing finishes.</div>
              </div>
              <StatusBadge tone="green">
                <Check className="h-3 w-3" /> Always on
              </StatusBadge>
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <Button variant="primary" loading={saving} onClick={() => saveChannelIdentity()} icon={<Save className="h-3.5 w-3.5" />}>
              Save Checkpoints
            </Button>
          </div>
        </section>
      )}

      {/* 4. FREE MODE & AI ENGINE */}
      {section === "freemode" && (
        <section className="studio-card p-6 space-y-5 max-w-3xl">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text">Free Mode &amp; AI Engine</h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                Monitor free-tier model rotation and keep paid services turned off by default.
              </p>
            </div>
            <Cpu className="h-5 w-5 text-studio-accent shrink-0" />
          </div>

          {budget && (
            <div className="divide-y divide-studio-border">
              <div className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">Monthly spend cap (USD)</div>
                  <div className="text-[11px] text-studio-muted">
                    Current spend: ${Number(budget.monthly_spend_usd || 0).toFixed(4)}
                  </div>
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
                  <Button size="sm" loading={saving} onClick={() => handleSaveBudget()}>
                    Save
                  </Button>
                </div>
              </div>

              <div className="py-3 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">Paid API opt-in</div>
                  <div className="text-[11px] text-studio-muted">
                    Disabled by default. Paid calls cannot run unless switched ON here.
                  </div>
                </div>
                <SwitchToggle
                  checked={Boolean(budget.allow_paid_api_calls)}
                  disabled={saving}
                  ariaLabel="Paid API opt-in"
                  onChange={() => {
                    const next = { ...budget, allow_paid_api_calls: !budget.allow_paid_api_calls };
                    setBudget(next);
                    handleSaveBudget(next);
                  }}
                />
              </div>

              <div className="py-3 flex items-center justify-between gap-4">
                <div>
                  <div className="text-[13px] font-medium text-studio-text">AI Voxel / Image Generation</div>
                  <div className="text-[11px] text-studio-muted">
                    Generates custom 9:16 voxel &amp; illustration scenes via Gemini Image (requires Paid API opt-in above; uses $0 free media when off).
                  </div>
                </div>
                <SwitchToggle
                  checked={Boolean(budget.image_generation_enabled)}
                  disabled={saving}
                  ariaLabel="AI Voxel Image Generation"
                  onChange={() => {
                    const next = { ...budget, image_generation_enabled: !budget.image_generation_enabled };
                    setBudget(next);
                    handleSaveBudget(next);
                  }}
                />
              </div>
            </div>
          )}

          {/* Original AI Visual Engine (Zero Stock) */}
          <div className="pt-3 border-t border-studio-border space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-[13px] font-semibold text-studio-text">Original AI Visual Engine (Zero Stock)</h3>
                <p className="text-[11px] text-studio-muted mt-0.5">
                  Every scene is drawn originally for its exact narration line instead of pulling third-party stock photos.
                </p>
              </div>
              <StatusBadge tone={visualSourceMode === "original_ai_only" ? "green" : "yellow"} dot>
                {visualSourceMode === "original_ai_only" ? "Zero Stock Active" : "Stock Allowed"}
              </StatusBadge>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <button
                type="button"
                disabled={saving}
                onClick={() => saveChannelIdentity(undefined, "original_ai_only")}
                className={`text-left rounded-[10px] border p-3 transition-colors ${
                  visualSourceMode === "original_ai_only"
                    ? "border-studio-emerald/50 bg-studio-emerald/10"
                    : "border-studio-border bg-studio-surface hover:border-studio-borderStrong"
                }`}
              >
                <div className="text-[12px] font-semibold text-studio-text">100% Original AI Visuals Only</div>
                <div className="text-[11px] text-studio-muted mt-0.5">
                  Recommended · Bespoke Vox vector art &amp; free FLUX illustrations. Zero stock photos.
                </div>
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => saveChannelIdentity(undefined, "stock_archive")}
                className={`text-left rounded-[10px] border p-3 transition-colors ${
                  visualSourceMode === "stock_archive"
                    ? "border-studio-amber/50 bg-studio-amber/10"
                    : "border-studio-border bg-studio-surface hover:border-studio-borderStrong"
                }`}
              >
                <div className="text-[12px] font-semibold text-studio-text">Allow Stock Archives</div>
                <div className="text-[11px] text-studio-muted mt-0.5">
                  Legacy mode · Pulls public-domain photos/footage from Wikimedia, NASA &amp; Openverse.
                </div>
              </button>
            </div>

            {visualEngine && visualEngine.engines?.length > 0 && (
              <div className="space-y-2">
                {visualEngine.engines.map((eng: any) => {
                  const isOn = eng.status === "active" || eng.status === "configured" || eng.status === "enabled";
                  const tone = isOn ? "green" : eng.status === "optional_free_no_card" ? "blue" : "neutral";
                  const label =
                    eng.status === "active"
                      ? "Active"
                      : eng.status === "configured"
                        ? "Configured"
                        : eng.status === "enabled"
                          ? "Enabled"
                          : eng.status === "optional_free_no_card"
                            ? "Optional ($0)"
                            : "Billing Guard Off";
                  return (
                    <div key={eng.id} className="studio-subcard px-3.5 py-2.5 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-[12px] font-medium text-studio-text">
                          {eng.name} <span className="text-[11px] font-normal text-studio-muted">· {eng.cost_label}</span>
                        </div>
                        <div className="text-[11px] text-studio-muted mt-0.5">{eng.description}</div>
                      </div>
                      <StatusBadge tone={tone} dot>
                        {label}
                      </StatusBadge>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Turnkey Cloudflare Workers AI FLUX + R2 Setup (No manual .env editing required) */}
            <form onSubmit={handleSaveCloudflare} className="studio-subcard p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-[12px] font-semibold text-studio-text">
                    Connect Free Cloudflare Workers AI (FLUX.1-schnell) &amp; R2
                  </div>
                  <div className="text-[11px] text-studio-muted">
                    $0.00 · No credit card required for Workers AI (10,000 free neurons/day). Encrypted in your database.
                  </div>
                </div>
                {visualEngine?.cloudflare?.ai_configured && (
                  <StatusBadge tone="green" dot>
                    FLUX Connected ({visualEngine.cloudflare.account_id_masked})
                  </StatusBadge>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <input
                  required={!visualEngine?.cloudflare?.ai_configured}
                  value={cfAccountId}
                  onChange={(e) => setCfAccountId(e.target.value)}
                  placeholder="Cloudflare Account ID"
                  className="studio-input !text-[12px] font-mono"
                />
                <input
                  type="password"
                  value={cfAiToken}
                  onChange={(e) => setCfAiToken(e.target.value)}
                  placeholder="Workers AI API Token (Workers AI: Read)"
                  className="studio-input !text-[12px] font-mono"
                />
              </div>

              <details className="text-[11px]">
                <summary className="cursor-pointer text-studio-muted hover:text-studio-text">
                  Optional Cloudflare R2 Storage credentials (for cloud hosting)
                </summary>
                <div className="mt-2 grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <input
                    value={cfR2Bucket}
                    onChange={(e) => setCfR2Bucket(e.target.value)}
                    placeholder="R2 Bucket Name"
                    className="studio-input !text-[11px] font-mono"
                  />
                  <input
                    value={cfR2AccessKey}
                    onChange={(e) => setCfR2AccessKey(e.target.value)}
                    placeholder="R2 Access Key ID"
                    className="studio-input !text-[11px] font-mono"
                  />
                  <input
                    type="password"
                    value={cfR2SecretKey}
                    onChange={(e) => setCfR2SecretKey(e.target.value)}
                    placeholder="R2 Secret Access Key"
                    className="studio-input !text-[11px] font-mono"
                  />
                </div>
              </details>

              <div className="flex justify-end">
                <Button type="submit" size="sm" variant="primary" loading={savingCf}>
                  Save &amp; Verify Free FLUX ($0)
                </Button>
              </div>
            </form>

            {/* Optional ElevenLabs Free Tier Key */}
            <form onSubmit={handleSaveElevenLabs} className="studio-subcard p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-[12px] font-semibold text-studio-text">
                    Optional: ElevenLabs Free Tier Key (10,000 chars/mo · No card)
                  </div>
                  <div className="text-[11px] text-studio-muted">
                    Kokoro-82M is built-in and unlimited at $0. Add an optional ElevenLabs free key for non-commercial emotional narration experiments.
                  </div>
                </div>
                {voiceEngine?.providers?.find((p: any) => p.id === "elevenlabs_free")?.status === "configured" && (
                  <StatusBadge tone="green" dot>
                    Key Saved
                  </StatusBadge>
                )}
              </div>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="password"
                  required
                  value={elApiKey}
                  onChange={(e) => setElApiKey(e.target.value)}
                  placeholder="xi-api-key (ElevenLabs)"
                  className="studio-input !text-[12px] font-mono flex-1"
                />
                <Button type="submit" size="sm" loading={savingEl}>
                  Save Encrypted Key
                </Button>
              </div>
            </form>
          </div>

          {/* Free AI Model Pool */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] font-semibold text-studio-text">Free AI Model Pool</span>
              {llmPool && (
                <div className="flex items-center gap-2">
                  {llmPool.cooldown_sync_status === "degraded_local_only" && (
                    <StatusBadge tone="yellow" dot size="sm">
                      Cooldown sync degraded
                    </StatusBadge>
                  )}
                  <span className="text-[11px] text-studio-emerald">
                    {llmPool.available_gemini_count ?? 0}/{llmPool.gemini_models?.length ?? 0} ready
                  </span>
                </div>
              )}
            </div>

            {llmPool?.gemini_models?.length ? (
              <div className="space-y-2">
                {llmPool.gemini_models.map((m: any) => {
                  const ready = m.status === "available";
                  return (
                    <div
                      key={m.model}
                      className="studio-subcard px-3.5 py-2.5 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="text-[12px] font-medium text-studio-text truncate font-mono">{m.model}</div>
                        <div className="text-[11px] text-studio-muted">
                          {ready
                            ? "Ready"
                            : `Rate-limited · resets in ${Math.max(1, Math.ceil((m.cooldown_sec_remaining || 60) / 60))}m`}
                        </div>
                      </div>
                      <StatusBadge tone={ready ? "green" : "yellow"} dot>
                        {ready ? "Available" : "Rate-limited"}
                      </StatusBadge>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="studio-subcard p-3 text-[12px] text-studio-muted">Checking model availability...</div>
            )}

            <Button size="sm" onClick={handleResetModelPool} icon={<RefreshCw className="h-3.5 w-3.5" />}>
              Reset Model Pool
            </Button>
          </div>

          {/* Collapsible Advanced Pricing Table */}
          {budget && (
            <details className="pt-2 border-t border-studio-border">
              <summary className="cursor-pointer inline-flex items-center gap-1.5 text-[12px] font-medium text-studio-muted hover:text-studio-text">
                <ChevronDown className="h-3.5 w-3.5" />
                <span>Advanced · Provider pricing &amp; optional API flags</span>
              </summary>
              <div className="mt-3 space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-[12px]">
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Max/Video ($)</label>
                    <input
                      type="number"
                      step="0.25"
                      value={budget.max_cost_per_video_usd}
                      onChange={(e) => setBudget({ ...budget, max_cost_per_video_usd: Number(e.target.value) })}
                      className="studio-input font-mono !text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Max Video Sec</label>
                    <input
                      type="number"
                      value={budget.max_generated_video_seconds}
                      onChange={(e) => setBudget({ ...budget, max_generated_video_seconds: Number(e.target.value) })}
                      className="studio-input font-mono !text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Max Regens</label>
                    <input
                      type="number"
                      value={budget.max_regens_per_scene ?? 2}
                      onChange={(e) => setBudget({ ...budget, max_regens_per_scene: Number(e.target.value) })}
                      className="studio-input font-mono !text-[12px]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-studio-subtle mb-1">Dev Credits ($)</label>
                    <input
                      type="number"
                      step="0.5"
                      value={budget.gemini_developer_credits_balance_usd}
                      onChange={(e) => setBudget({ ...budget, gemini_developer_credits_balance_usd: Number(e.target.value) })}
                      className="studio-input font-mono !text-[12px]"
                    />
                  </div>
                </div>
                <Button size="sm" onClick={() => handleSaveBudget()} icon={<ShieldCheck className="h-3.5 w-3.5 text-studio-emerald" />}>
                  Save Advanced Limits
                </Button>

                {pricing.length > 0 && (
                  <div className="overflow-x-auto border border-studio-border rounded-[8px]">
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
                            <td className="py-1.5 px-2.5 text-studio-info">{p.model}</td>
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
                                className="w-20 rounded border border-studio-border bg-studio-bg px-1.5 py-0.5 text-studio-text"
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
                                className="w-16 rounded border border-studio-border bg-studio-bg px-1.5 py-0.5 text-studio-emerald"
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
                                  showToast(`Saved pricing for ${p.model}.`, "success");
                                }}
                                className="text-studio-accent hover:underline"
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
      )}

      {/* 5. MUSIC LIBRARY */}
      {section === "music" && (
        <section className="studio-card p-6 space-y-5 max-w-4xl">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-[16px] font-semibold text-studio-text flex items-center gap-2">
                <Music className="h-4 w-4 text-studio-emerald" />
                Royalty-Free Music Library
              </h2>
              <p className="text-[12px] text-studio-muted mt-0.5">
                All CC0 and CC-BY attribution requirements are shown upfront before you use any track.
              </p>
            </div>
            <StatusBadge tone="green">{music.length} saved track(s)</StatusBadge>
          </div>

          {/* Search Openverse */}
          <div className="studio-subcard p-4 space-y-3">
            <div className="text-[13px] font-semibold text-studio-text">Discover CC0 / CC-BY tracks (Openverse)</div>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                value={onlineQuery}
                onChange={(e) => setOnlineQuery(e.target.value)}
                placeholder="Mood or style (e.g. documentary pulse, curious ambient)..."
                className="studio-input flex-1"
              />
              <Button
                loading={searchingMusic}
                onClick={async () => {
                  setSearchingMusic(true);
                  try {
                    const res = await apiRequest<Array<Record<string, any>>>(
                      `/api/v1/assets/music-library/search-online?q=${encodeURIComponent(onlineQuery)}&limit=6`
                    );
                    setOnlineResults(res);
                    showToast(`Found ${res.length} track(s).`);
                  } catch (err) {
                    showToast(err instanceof Error ? err.message : "Search failed.", "error");
                  } finally {
                    setSearchingMusic(false);
                  }
                }}
              >
                Search Online
              </Button>
            </div>

            {onlineResults.length > 0 && (
              <div className="space-y-2 max-h-60 overflow-y-auto">
                {onlineResults.map((track) => {
                  const lic = String(track.license || "").toUpperCase();
                  const needsCredit = lic.includes("BY");
                  return (
                    <div
                      key={track.id}
                      className="rounded-[8px] border border-studio-border bg-studio-surface p-3 flex flex-wrap items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-[12px] font-semibold text-studio-text truncate">{track.title}</div>
                        <div className="flex flex-wrap items-center gap-2 text-[11px] text-studio-muted mt-0.5">
                          <span>{track.creator}</span>
                          <StatusBadge tone={needsCredit ? "yellow" : "green"}>
                            {lic || "Licensed"}{needsCredit ? " · Credit required" : " · No credit req."}
                          </StatusBadge>
                          <span className="text-studio-emerald">
                            Content-ID risk: {track.safety?.content_id_risk || "low"}
                          </span>
                        </div>
                      </div>
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={async () => {
                          try {
                            await apiRequest("/api/v1/assets/music-library/fetch-online", {
                              method: "POST",
                              body: JSON.stringify(track),
                            });
                            showToast(`Saved "${track.title}" with license proof.`, "success");
                            loadAll();
                          } catch (err) {
                            showToast(err instanceof Error ? err.message : "Download failed.", "error");
                          }
                        }}
                      >
                        Download &amp; Save
                      </Button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Upload Owned Audio */}
          <form onSubmit={handleUploadMusic} className="studio-subcard p-4 space-y-3">
            <div className="text-[13px] font-semibold text-studio-text">Upload Custom Audio</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <input
                type="file"
                accept="audio/*"
                required
                onChange={(e) => setMusicFile(e.target.files?.[0] || null)}
                className="text-[11px] text-studio-muted file:mr-2 file:rounded-[6px] file:border file:border-studio-borderStrong file:bg-studio-surface file:px-2.5 file:py-1 file:text-[11px] file:text-studio-text"
              />
              <select
                value={musicSourceType}
                onChange={(e) => setMusicSourceType(e.target.value)}
                className="studio-input !text-[12px]"
              >
                <option value="youtube_audio_library">YouTube Audio Library</option>
                <option value="channel_owned">Channel Owned</option>
                <option value="explicitly_licensed">Explicitly Licensed</option>
                <option value="public_domain">Public Domain (CC0)</option>
              </select>
              <input
                required
                value={musicLicenseName}
                onChange={(e) => setMusicLicenseName(e.target.value)}
                placeholder="License name"
                className="studio-input !text-[12px]"
              />
              <div className="flex gap-2">
                <input
                  value={musicLicensor}
                  onChange={(e) => setMusicLicensor(e.target.value)}
                  placeholder="Artist / Licensor"
                  className="studio-input !text-[12px] flex-1"
                />
                <Button type="submit" size="sm" icon={<Upload className="h-3.5 w-3.5" />}>
                  Upload
                </Button>
              </div>
            </div>
          </form>

          {/* Saved Library List */}
          <div className="space-y-3">
            <SearchInput
              value={musicSearch}
              onChange={setMusicSearch}
              placeholder="Filter saved library..."
              ariaLabel="Filter saved music tracks"
              compact
            />
            {filteredMusic.length === 0 ? (
              <p className="text-[12px] text-studio-subtle py-4 text-center">No saved music tracks match.</p>
            ) : (
              <div className="space-y-2.5">
                {filteredMusic.map((m) => {
                  const info = getMusicLicenseInfo(m);
                  return (
                    <div key={m.id} className="studio-subcard p-3.5 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[12px] font-semibold text-studio-text truncate">
                          {m.storage_key.split("/").pop()}
                        </span>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge tone={info.requiresAttribution ? "yellow" : "green"}>
                            {info.licenseName}
                            {info.requiresAttribution ? " · Credit required" : ""}
                          </StatusBadge>
                          <span className="text-[11px] text-studio-subtle">{info.licensorName}</span>
                        </div>
                      </div>
                      {info.requiresAttribution && (
                        <div className="text-[11px] text-studio-amber flex items-start gap-1.5">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                          <span>
                            Include creator attribution in your YouTube description
                            {info.attributionText ? `: ${info.attributionText}` : ` (credit ${info.licensorName}).`}
                          </span>
                        </div>
                      )}
                      <AuthorizedAudio assetId={m.id} className="w-full h-8" />
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
