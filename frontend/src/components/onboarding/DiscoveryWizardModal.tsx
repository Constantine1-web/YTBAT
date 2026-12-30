"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Box,
  Check,
  Clapperboard,
  Film,
  Loader2,
  Palette,
  Sparkles,
  Volume2,
} from "lucide-react";
import { apiRequest, notifyStudioRefresh } from "@/lib/api";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { NicheBlueprintCard } from "@/components/onboarding/NicheBlueprintCard";
import { useToast } from "@/components/ui/ToastProvider";
import type { ChannelProfile, ContentIdea, NicheBlueprint } from "@/lib/types";

interface DiscoveryWizardModalProps {
  open: boolean;
  onClose: () => void;
  existingChannel?: ChannelProfile | null;
  onCompleted?: (productionId?: string) => void;
}

const CHANNEL_TEMPLATES = [
  {
    id: "vox-explainers",
    label: "Vox Investigative Explainers",
    niche: "Vox-style investigative animation, visual journalism & deep-dive explainers",
    description: "Real archival photo cutouts on graph-paper frames, animated yellow highlighter callouts, snappy 3.6s cuts & sharp narration.",
    audience: "Curious viewers who love Vox-style visual journalism and clever explainers",
    style: "vox",
    tone: "curious, journalistic, crisp, engaging",
  },
  {
    id: "vox-history",
    label: "Vox History & Geopolitics",
    niche: "Vox-style history, borders, maps & geopolitical explainers",
    description: "Break down real maps, borders, and historical turning points with editorial motion graphics and primary records.",
    audience: "Curious adults who enjoy visual history, maps, and geopolitics",
    style: "vox",
    tone: "authoritative, curious, lucid, rhythmic",
  },
  {
    id: "vox-science",
    label: "Vox Science & Tech",
    niche: "Vox-style science, engineering & how-things-work explainers",
    description: "Explain complex machines, science paradoxes, and systems visually with crisp cuts and zero blank frames.",
    audience: "Tech-curious viewers looking for smart visual explainers under 60s",
    style: "vox",
    tone: "clear, sharp, inquisitive, grounded",
  },
  {
    id: "dark-mystery",
    label: "Dark Mysteries & True Crime",
    niche: "Dark investigative mysteries, unexplained history & true crime",
    description: "Atmospheric noir documentary pacing with deep narration, high-contrast archival visuals, and tense riser SFX.",
    audience: "Adults drawn to late-night mysteries and primary-source investigations",
    style: "documentary",
    tone: "ominous, calm, forensic, gripping",
  },
];

const VISUAL_STYLES = [
  {
    id: "vox",
    title: "Vox-Style Investigative Animation",
    desc: "Archival photo cutouts on graph-paper frames, animated yellow highlighter callouts, snappy editorial cuts & shutter/paper SFX.",
    guide:
      "Vox-style investigative journalism visual: real archival photograph, map, documentary scene, or clear real-world subject with uncluttered center framing, no text, no watermarks",
    icon: Box,
    recommended: true,
  },
  {
    id: "documentary",
    title: "Cinematic Documentary",
    desc: "High-contrast factual pacing, real stock footage & archival visuals, dramatic zoom/pan motion.",
    guide: "Documentary 9:16 pacing with crisp text callouts, moody lighting, and dynamic Ken Burns motion.",
    icon: Film,
  },
  {
    id: "illustrated",
    title: "Illustrated Narrative",
    desc: "Stylized editorial illustrations with clean typography overlays and gentle parallax transitions.",
    guide: "Minimal editorial illustration style, balanced negative space, crisp 9:16 framing and smooth fades.",
    icon: Palette,
  },
  {
    id: "stock",
    title: "Real Stock B-Roll",
    desc: "Fast-cut real-world stock clips sourced automatically to match every spoken sentence.",
    guide: "Fast-paced authentic 9:16 stock B-roll tightly synchronized to spoken narration beats.",
    icon: Clapperboard,
  },
];

const VOICE_OPTIONS = [
  { id: "en-US-AndrewMultilingualNeural", label: "Andrew — Warm Storyteller", desc: "Natural punctuated cadence" },
  { id: "en-US-AvaMultilingualNeural", label: "Ava — Crisp Narrator", desc: "Clear, expressive pacing" },
  { id: "en-US-ChristopherNeural", label: "Christopher — Deep Suspense", desc: "Dark mystery & crime" },
  { id: "en-GB-RyanNeural", label: "Ryan — Documentary Host", desc: "Authoritative British tone" },
  { id: "en-US-GuyNeural", label: "Guy — Energetic Creator", desc: "Upbeat Short-form delivery" },
  { id: "en-US-AriaNeural", label: "Aria — Warm Lifestyle", desc: "Inviting, conversational" },
];

export function DiscoveryWizardModal({
  open,
  onClose,
  existingChannel,
  onCompleted,
}: DiscoveryWizardModalProps) {
  const router = useRouter();
  const { showToast } = useToast();

  const [step, setStep] = useState(1);
  const [channelName, setChannelName] = useState("");
  const [channelHandle, setChannelHandle] = useState("");
  const [niche, setNiche] = useState("");
  const [editorialDirection, setEditorialDirection] = useState("");
  const [targetAudience, setTargetAudience] = useState("");
const REFERENCE_STYLE_CHIPS = [
  "Vox Investigative Explainers",
  "Kurzgesagt Flat Vector",
  "Johnny Harris Map Storytelling",
  "MagnatesMedia Dark Finance",
  "3D Voxel Diorama",
];

  const [visualStyleId, setVisualStyleId] = useState("vox");
  const [referenceStyle, setReferenceStyle] = useState("Vox Investigative Explainers");
  const [voiceName, setVoiceName] = useState("en-US-AndrewMultilingualNeural");
  const [voiceTone, setVoiceTone] = useState("clear, engaging, punchy");
  const [durationSec, setDurationSec] = useState(55);
  const [pauseAtScript, setPauseAtScript] = useState(false);
  const [autoBuffer, setAutoBuffer] = useState(true);
  const [blueprint, setBlueprint] = useState<NicheBlueprint | null>(null);
  const [analyzingNiche, setAnalyzingNiche] = useState(false);

  const [saving, setSaving] = useState(false);
  const [ideas, setIdeas] = useState<ContentIdea[]>([]);
  const [loadingIdeas, setLoadingIdeas] = useState(false);
  const [customFirstTopic, setCustomFirstTopic] = useState("");
  const [launching, setLaunching] = useState(false);

  useEffect(() => {
    if (!open) return;
    setStep(1);
    setIdeas([]);
    if (existingChannel) {
      setChannelName(existingChannel.channel_name || "");
      setChannelHandle(existingChannel.channel_handle || "");
      setNiche(existingChannel.niche || "");
      setEditorialDirection(existingChannel.editorial_direction || "");
      setTargetAudience(existingChannel.target_audience || "");
      setVoiceTone(existingChannel.brand_voice_tone || "clear, engaging, punchy");
      setDurationSec(existingChannel.default_duration_target_sec || 55);
      const guide = (existingChannel.visual_style_guide || "").toLowerCase();
      if (/\bvox\b/.test(guide) || /\bvox\b/.test((existingChannel.niche || "").toLowerCase())) setVisualStyleId("vox");
      else if (guide.includes("illustrat")) setVisualStyleId("illustrated");
      else if (guide.includes("stock")) setVisualStyleId("stock");
      else setVisualStyleId("documentary");
      const v = existingChannel.default_voice_profile?.voice_name;
      if (typeof v === "string" && v) setVoiceName(v);
      setPauseAtScript(Boolean(existingChannel.require_storyboard_approval));
    }
  }, [open, existingChannel]);

  const applyTemplate = (tpl: (typeof CHANNEL_TEMPLATES)[number]) => {
    setNiche(tpl.niche);
    setEditorialDirection(tpl.description);
    setTargetAudience(tpl.audience);
    setVisualStyleId(tpl.style);
    setReferenceStyle(tpl.label);
    setVoiceTone(tpl.tone);
    if (!channelName.trim()) {
      setChannelName(tpl.label.replace(/^Vox /, "Vox Explain · "));
    }
  };

  const selectedStyle = VISUAL_STYLES.find((s) => s.id === visualStyleId) || VISUAL_STYLES[0];

  const applyBlueprintFields = (bp: NicheBlueprint) => {
    setBlueprint(bp);
    if (bp.visual_style.is_vox) setVisualStyleId("vox");
    else if (bp.archetype === "history_documentary" || bp.archetype === "mystery_thriller" || bp.archetype === "true_crime_forensic") {
      setVisualStyleId("documentary");
    }
    setVoiceName(bp.voice_profile.voice_name);
    setVoiceTone(bp.voice_profile.tone_keywords);
    setDurationSec(bp.pacing_profile.target_duration_sec);
    if (!targetAudience.trim()) setTargetAudience(bp.target_audience);
    if (!editorialDirection.trim()) setEditorialDirection(bp.editorial_direction);
  };

  const handleAnalyzeNiche = async (advanceToStep2 = false) => {
    if (niche.trim().length < 2) return;
    setAnalyzingNiche(true);
    try {
      const res = await apiRequest<{ blueprint: NicheBlueprint }>("/api/v1/channel/analyze-niche", {
        method: "POST",
        body: JSON.stringify({
          niche: niche.trim(),
          description: editorialDirection.trim(),
          visual_style_hint: visualStyleId === "vox" ? "vox animation" : "",
          reference_style: referenceStyle.trim(),
        }),
      });
      applyBlueprintFields(res.blueprint);
      showToast(`Researched & matched "${res.blueprint.detected_category}" — editing style, cuts & palette updated.`, "success");
      if (advanceToStep2) setStep(2);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not analyze niche.", "error");
      if (advanceToStep2) setStep(2);
    } finally {
      setAnalyzingNiche(false);
    }
  };

  const handleSaveAndPitch = async () => {
    if (channelName.trim().length < 2 || niche.trim().length < 2) {
      showToast("Please add your channel name and what it's about first.", "error");
      setStep(1);
      return;
    }
    setSaving(true);
    try {
      await apiRequest<ChannelProfile>("/api/v1/channel", {
        method: "PUT",
        body: JSON.stringify({
          channel_name: channelName.trim(),
          channel_handle: channelHandle.trim() || null,
          niche: niche.trim(),
          target_audience: targetAudience.trim() || `Viewers interested in ${niche.trim()}`,
          editorial_direction:
            editorialDirection.trim() ||
            `Create original, visually captivating Shorts about ${niche.trim()} with strong hooks under 3 seconds.`,
          brand_voice_tone: voiceTone.trim() || "clear, engaging, punchy",
          visual_style_guide: blueprint?.visual_style.visual_style_guide || selectedStyle.guide,
          brand_colors: { primary: "#0E0E10", accent: "#F5F5F7", text: "#F5F5F7" },
          default_voice_profile: {
            provider: "edge_tts",
            voice_name: voiceName,
            speaking_rate: blueprint?.voice_profile.speaking_rate ?? 1.0,
            pitch: blueprint?.voice_profile.pitch ?? 0.0,
            ...(blueprint ? { niche_blueprint: blueprint } : {}),
          },
          default_duration_target_sec: durationSec,
          require_storyboard_approval: pauseAtScript,
          default_contains_synthetic_media: visualStyleId === "illustrated",
          default_made_for_kids: false,
        }),
      });
      await apiRequest("/api/v1/autopilot/schedule", {
        method: "PUT",
        body: JSON.stringify({ enabled: autoBuffer, target_script_buffer: 2 }),
      }).catch(() => null);

      notifyStudioRefresh();
      setStep(5);
      setLoadingIdeas(true);
      apiRequest<ContentIdea[]>("/api/v1/ideas/suggest", {
        method: "POST",
        body: JSON.stringify({ seed_theme: "", count: 3, use_mock: false }),
      })
        .then(setIdeas)
        .catch(() => setIdeas([]))
        .finally(() => setLoadingIdeas(false));
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not save channel setup.", "error");
    } finally {
      setSaving(false);
    }
  };

  const launchIdea = async (ideaId: string) => {
    setLaunching(true);
    try {
      const res = await apiRequest<{ production_id: string }>(
        `/api/v1/ideas/${ideaId}/start-production?autopilot=true&pause_at_script=${pauseAtScript}&use_mock=false`,
        { method: "POST" }
      );
      notifyStudioRefresh();
      showToast("Production started! Opening live inside the Editor.", "success");
      onCompleted?.(res.production_id);
      onClose();
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not launch production.", "error");
    } finally {
      setLaunching(false);
    }
  };

  const launchCustomTopic = async () => {
    if (customFirstTopic.trim().length < 3) return;
    setLaunching(true);
    try {
      const res = await apiRequest<{ production_id: string }>("/api/v1/autopilot/pitch", {
        method: "POST",
        body: JSON.stringify({
          seed_theme: customFirstTopic.trim(),
          pause_at_script: pauseAtScript,
          use_mock: false,
        }),
      });
      notifyStudioRefresh();
      showToast("Short queued! Opening live inside the Editor.", "success");
      onCompleted?.(res.production_id);
      onClose();
      router.push(`/studio/${res.production_id}`);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not start Short.", "error");
    } finally {
      setLaunching(false);
    }
  };

  const canAdvanceStep1 = channelName.trim().length >= 2 && niche.trim().length >= 2;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Channel Discovery Q&A"
      subtitle={`Step ${step} of 5 · Configure your channel vision so every Short is tailored to you.`}
      maxWidthClass="max-w-2xl"
    >
      <div className="space-y-5">
        {/* Progress bar */}
        <div className="grid grid-cols-5 gap-1.5">
          {[1, 2, 3, 4, 5].map((n) => (
            <div
              key={n}
              className={`h-1 rounded-full transition-colors ${
                n <= step ? "bg-[#F5F5F7]" : "bg-[#242429]"
              }`}
            />
          ))}
        </div>

        {/* Step 1: Channel Vision */}
        {step === 1 && (
          <div className="space-y-3">
            <div>
              <h3 className="text-[15px] font-semibold text-studio-text">
                What is your channel about, and what kind of videos do you envision?
              </h3>
              <p className="text-[11px] text-studio-muted mt-0.5">
                Pick a starting style or write your own vision in plain English. You can update this anytime.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
              {CHANNEL_TEMPLATES.map((tpl) => {
                const active = niche === tpl.niche;
                return (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => applyTemplate(tpl)}
                    className={`rounded-[6px] border p-2.5 text-left transition-colors ${
                      active
                        ? "border-[#F5F5F7] bg-[#1E1E24]"
                        : "border-[#242429] bg-[#141417] hover:border-[#3A3A44]"
                    }`}
                  >
                    <div className="text-[12px] font-medium text-studio-text">{tpl.label}</div>
                    <div className="text-[11px] text-studio-subtle mt-0.5 line-clamp-1">{tpl.description}</div>
                  </button>
                );
              })}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-studio-muted">Channel Name *</label>
                <input
                  value={channelName}
                  onChange={(e) => setChannelName(e.target.value)}
                  placeholder="e.g. Voxel Chronicles"
                  className="studio-input"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-studio-muted">YouTube Handle (optional)</label>
                <input
                  value={channelHandle}
                  onChange={(e) => setChannelHandle(e.target.value)}
                  placeholder="@voxelchronicles"
                  className="studio-input"
                />
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <label className="text-[11px] font-medium text-studio-muted">Channel Niche & Topic Focus *</label>
                <button
                  type="button"
                  disabled={niche.trim().length < 2 || analyzingNiche}
                  onClick={() => handleAnalyzeNiche(false)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2CE5A0] hover:underline disabled:opacity-40"
                >
                  {analyzingNiche ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                  <span>{analyzingNiche ? "Analyzing style..." : "Analyze Niche & Auto-Match Style"}</span>
                </button>
              </div>
              <input
                value={niche}
                onChange={(e) => {
                  setNiche(e.target.value);
                  setBlueprint(null);
                }}
                placeholder="e.g. Vox-style investigative explainers about borders, tech & history"
                className="studio-input"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-medium text-studio-muted">
                Video / Editing Style to Research Online (optional)
              </label>
              <input
                value={referenceStyle}
                onChange={(e) => {
                  setReferenceStyle(e.target.value);
                  setBlueprint(null);
                }}
                placeholder="e.g. Kurzgesagt, Vox Darkroom, Johnny Harris Maps, MagnatesMedia..."
                className="studio-input"
              />
              <div className="flex flex-wrap gap-1.5">
                {REFERENCE_STYLE_CHIPS.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => {
                      setReferenceStyle(chip);
                      setBlueprint(null);
                    }}
                    className={`rounded-full border px-2 py-0.5 text-[10px] transition-colors ${
                      referenceStyle === chip
                        ? "border-[#2CE5A0]/50 bg-[#2CE5A0]/15 text-[#2CE5A0]"
                        : "border-[#242429] bg-[#141417] text-studio-muted hover:text-studio-text"
                    }`}
                  >
                    {chip}
                  </button>
                ))}
              </div>
            </div>

            {blueprint && <NicheBlueprintCard blueprint={blueprint} />}

            <div className="space-y-1">
              <label className="text-[11px] font-medium text-studio-muted">Describe your video vision</label>
              <textarea
                rows={2}
                value={editorialDirection}
                onChange={(e) => setEditorialDirection(e.target.value)}
                placeholder="What makes your Shorts unforgettable? Hook style, pacing, things to avoid..."
                className="studio-input resize-none"
              />
            </div>
          </div>
        )}

        {/* Step 2: Visual Style */}
        {step === 2 && (
          <div className="space-y-4">
            <div>
              <h3 className="text-[16px] font-semibold text-studio-text">
                How should your Shorts look and animate?
              </h3>
              <p className="text-[12px] text-studio-muted mt-1">
                This shapes every storyboard prompt, camera motion preset, and sound-effect layer.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {VISUAL_STYLES.map((style) => {
                const Icon = style.icon;
                const active = visualStyleId === style.id;
                return (
                  <button
                    key={style.id}
                    type="button"
                    onClick={() => setVisualStyleId(style.id)}
                    className={`rounded-[6px] border p-3.5 text-left transition-colors space-y-2 ${
                      active
                        ? "border-[#F5F5F7] bg-[#1E1E24]"
                        : "border-[#242429] bg-[#141417] hover:border-[#3A3A44]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="inline-flex h-7 w-7 items-center justify-center rounded-[6px] bg-[#242429] text-studio-text">
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      {active ? (
                        <Check className="h-4 w-4 text-[#2CE5A0]" />
                      ) : style.recommended ? (
                        <span className="text-[10px] font-medium text-studio-subtle uppercase tracking-wider">
                          Popular
                        </span>
                      ) : null}
                    </div>
                    <div>
                      <div className="text-[13px] font-semibold text-studio-text">{style.title}</div>
                      <p className="text-[11px] text-studio-muted mt-0.5 leading-relaxed">{style.desc}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Step 3: Voice, Audience & Length */}
        {step === 3 && (
          <div className="space-y-4">
            <div>
              <h3 className="text-[16px] font-semibold text-studio-text">
                Who are you speaking to, and how should the narration sound?
              </h3>
              <p className="text-[12px] text-studio-muted mt-1">
                Powered by $0 Edge TTS with natural punctuation pauses and voice-ducked background music.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {VOICE_OPTIONS.map((v) => {
                const active = voiceName === v.id;
                return (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => setVoiceName(v.id)}
                    className={`rounded-[6px] border p-3 text-left flex items-start gap-2.5 transition-colors ${
                      active
                        ? "border-[#F5F5F7] bg-[#1E1E24]"
                        : "border-[#242429] bg-[#141417] hover:border-[#3A3A44]"
                    }`}
                  >
                    <Volume2 className="h-4 w-4 text-studio-muted mt-0.5 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-[12px] font-semibold text-studio-text">{v.label}</div>
                      <div className="text-[11px] text-studio-subtle">{v.desc}</div>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-studio-muted">Target Audience</label>
                <input
                  value={targetAudience}
                  onChange={(e) => setTargetAudience(e.target.value)}
                  placeholder="e.g. Curious adults, gamers, science fans"
                  className="studio-input"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-studio-muted">Speaking Tone</label>
                <input
                  value={voiceTone}
                  onChange={(e) => setVoiceTone(e.target.value)}
                  placeholder="e.g. energetic, curious, punchy"
                  className="studio-input"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-medium text-studio-muted">Default Short Length</label>
              <div className="grid grid-cols-4 gap-2">
                {[30, 45, 55, 90].map((sec) => (
                  <button
                    key={sec}
                    type="button"
                    onClick={() => setDurationSec(sec)}
                    className={`rounded-[6px] border py-2 text-[12px] font-mono transition-colors ${
                      durationSec === sec
                        ? "border-[#F5F5F7] bg-[#F5F5F7] text-[#0E0E10] font-semibold"
                        : "border-[#242429] bg-[#141417] text-studio-muted hover:text-studio-text"
                    }`}
                  >
                    {sec}s
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Step 4: Workflow Autonomy */}
        {step === 4 && (
          <div className="space-y-4">
            <div>
              <h3 className="text-[16px] font-semibold text-studio-text">
                How should YTBAT handle reviews?
              </h3>
              <p className="text-[12px] text-studio-muted mt-1">
                You always stay in control before anything goes live on YouTube.
              </p>
            </div>

            <div className="space-y-2.5">
              <button
                type="button"
                onClick={() => setPauseAtScript(false)}
                className={`w-full rounded-[6px] border p-4 text-left transition-colors ${
                  !pauseAtScript
                    ? "border-[#F5F5F7] bg-[#1E1E24]"
                    : "border-[#242429] bg-[#141417] hover:border-[#3A3A44]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold text-studio-text">
                    Pause only at Final Video Review (Recommended)
                  </span>
                  <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-[#2CE5A0]/10 text-[#2CE5A0] border border-[#2CE5A0]/25">
                    Fastest loop
                  </span>
                </div>
                <p className="text-[12px] text-studio-muted mt-1">
                  Pick a video idea → AI writes the script, creates scenes, adds narration, captions &amp; music,
                  renders the 9:16 Short, and waits inside the Editor for your review before YouTube upload.
                </p>
              </button>

              <button
                type="button"
                onClick={() => setPauseAtScript(true)}
                className={`w-full rounded-[6px] border p-4 text-left transition-colors ${
                  pauseAtScript
                    ? "border-[#F5F5F7] bg-[#1E1E24]"
                    : "border-[#242429] bg-[#141417] hover:border-[#3A3A44]"
                }`}
              >
                <div className="text-[13px] font-semibold text-studio-text">
                  Pause twice: Script Review + Final Video Review
                </div>
                <p className="text-[12px] text-studio-muted mt-1">
                  Inspect and tweak the script before visuals and audio are generated, then review the finished cut
                  before uploading.
                </p>
              </button>
            </div>

            <label className="flex items-start gap-3 rounded-[6px] border border-[#242429] bg-[#141417] p-3.5 cursor-pointer">
              <input
                type="checkbox"
                checked={autoBuffer}
                onChange={(e) => setAutoBuffer(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-[#F5F5F7]"
              />
              <div>
                <div className="text-[13px] font-medium text-studio-text">
                  Keep 2 fresh topic pitches ready automatically
                </div>
                <div className="text-[11px] text-studio-subtle mt-0.5">
                  Whenever you open YTBAT, new tailored Shorts ideas are waiting so it feels like a continuous studio.
                </div>
              </div>
            </label>
          </div>
        )}

        {/* Step 5: Pick First Short */}
        {step === 5 && (
          <div className="space-y-4">
            <div className="flex items-center gap-2 text-[#2CE5A0] text-[12px] font-medium">
              <Check className="h-4 w-4" />
              <span>Channel profile saved. Now pick your next Short to launch!</span>
            </div>

            <div className="flex gap-2">
              <input
                value={customFirstTopic}
                onChange={(e) => setCustomFirstTopic(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") launchCustomTopic();
                }}
                placeholder="Or type any video idea right here..."
                className="studio-input flex-1"
              />
              <Button
                variant="primary"
                loading={launching}
                disabled={customFirstTopic.trim().length < 3}
                onClick={launchCustomTopic}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Produce
              </Button>
            </div>

            <div className="space-y-2">
              <div className="text-[11px] uppercase tracking-wider text-studio-subtle font-medium">
                Suggested for {channelName || "your channel"}
              </div>
              {loadingIdeas ? (
                <div className="rounded-[6px] border border-[#242429] bg-[#141417] p-6 flex items-center justify-center gap-2 text-[12px] text-studio-muted">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Generating tailored ideas...</span>
                </div>
              ) : ideas.length === 0 ? (
                <div className="rounded-[6px] border border-[#242429] bg-[#141417] p-4 text-[12px] text-studio-muted">
                  No ideas returned right now — type your own topic above or close to enter the Editor.
                </div>
              ) : (
                <div className="divide-y divide-[#242429] rounded-[6px] border border-[#242429] bg-[#141417]">
                  {ideas.map((idea) => (
                    <div key={idea.id} className="p-3.5 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-[13px] font-medium text-studio-text truncate">{idea.title}</div>
                        <div className="text-[11px] text-studio-subtle mt-0.5 line-clamp-1">
                          {idea.editorial_angle || idea.topic}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        variant="primary"
                        loading={launching}
                        onClick={() => launchIdea(idea.id)}
                      >
                        Produce
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Footer Controls */}
        <div className="flex items-center justify-between gap-2 pt-3 border-t border-[#242429]">
          {step > 1 && step < 5 ? (
            <Button size="sm" variant="ghost" onClick={() => setStep((s) => s - 1)}>
              <ArrowLeft className="h-3.5 w-3.5" />
              Back
            </Button>
          ) : (
            <Button size="sm" variant="ghost" onClick={onClose}>
              {step === 5 ? "Skip to Editor" : "Cancel"}
            </Button>
          )}

          {step < 4 && (
            <Button
              size="sm"
              variant="primary"
              loading={step === 1 && analyzingNiche}
              disabled={step === 1 && !canAdvanceStep1}
              onClick={() => {
                if (step === 1 && !blueprint) {
                  handleAnalyzeNiche(true);
                } else {
                  setStep((s) => s + 1);
                }
              }}
            >
              {step === 1 && !blueprint ? "Analyze & Continue" : "Continue"}
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          )}

          {step === 4 && (
            <Button size="sm" variant="primary" loading={saving} onClick={handleSaveAndPitch}>
              Save &amp; See Ideas
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          )}
        </div>
      </div>
    </Modal>
  );
}
