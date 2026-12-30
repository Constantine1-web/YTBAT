"use client";

import React, { useEffect, useState } from "react";
import { RefreshCw, Sparkles, Youtube } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { NicheBlueprintCard } from "@/components/onboarding/NicheBlueprintCard";
import { useToast } from "@/components/ui/ToastProvider";
import type { NicheBlueprint } from "@/lib/types";

interface NichePreset {
  label: string;
  niche: string;
  target_audience?: string;
  editorial_direction?: string;
  brand_voice_tone?: string;
}

interface SwitchNicheModalProps {
  open: boolean;
  onClose: () => void;
  onSwitched?: () => void;
}

export function SwitchNicheModal({ open, onClose, onSwitched }: SwitchNicheModalProps) {
  const { showToast } = useToast();
  const [nicheOptions, setNicheOptions] = useState<{
    current_niche?: string | null;
    presets?: NichePreset[];
    youtube_analysis?: {
      detected_niche?: string;
      target_audience?: string;
      editorial_direction?: string;
      brand_voice_tone?: string;
    } | null;
    recent_niches?: Array<{ niche: string; switched_at: string }>;
  } | null>(null);
  const [customNiche, setCustomNiche] = useState("");
  const [referenceStyle, setReferenceStyle] = useState("");
  const [blueprintPreview, setBlueprintPreview] = useState<NicheBlueprint | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setBlueprintPreview(null);
    setReferenceStyle("");
    apiRequest<Record<string, unknown>>("/api/v1/channel/niche-options")
      .then((d) => setNicheOptions(d as typeof nicheOptions))
      .catch(() => null);
  }, [open]);

  const handleAnalyzeCustom = async () => {
    if (customNiche.trim().length < 2) return;
    setAnalyzing(true);
    try {
      const res = await apiRequest<{ blueprint: NicheBlueprint }>("/api/v1/channel/analyze-niche", {
        method: "POST",
        body: JSON.stringify({
          niche: customNiche.trim(),
          reference_style: referenceStyle.trim(),
        }),
      });
      setBlueprintPreview(res.blueprint);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not analyze niche.", "error");
    } finally {
      setAnalyzing(false);
    }
  };

  const applyNiche = async (payload: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
    reference_style?: string;
    niche_blueprint?: NicheBlueprint | null;
  }) => {
    if (payload.niche.trim().length < 2) return;
    setBusy(true);
    try {
      const res = await apiRequest<{ niche_blueprint?: NicheBlueprint | null }>("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({
          ...payload,
          reference_style: payload.reference_style ?? (referenceStyle.trim() || undefined),
          archive_stale_drafts: true,
          auto_apply_blueprint: true,
          niche_blueprint: payload.niche_blueprint || undefined,
        }),
      });
      const styleLabel = res.niche_blueprint?.detected_category;
      showToast(
        styleLabel
          ? `Switched to "${payload.niche.trim()}" · Auto-applied ${styleLabel} style.`
          : `Channel focus switched to "${payload.niche.trim()}". History preserved.`,
        "success"
      );
      setCustomNiche("");
      setBlueprintPreview(null);
      onSwitched?.();
      onClose();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Could not switch niche.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Switch Channel Niche"
      subtitle="Change what your studio researches and pitches. Past Shorts, analytics, and your YouTube connection stay intact."
      maxWidthClass="max-w-xl"
    >
      <div className="space-y-4">
        {nicheOptions?.current_niche && (
          <div className="studio-subcard px-3.5 py-2.5 flex items-center justify-between gap-2 text-[12px]">
            <span className="text-studio-muted">Current niche</span>
            <span className="font-semibold text-studio-text">{nicheOptions.current_niche}</span>
          </div>
        )}

        {nicheOptions?.youtube_analysis?.detected_niche && (
          <div className="rounded-[10px] border border-[#65D9AF]/25 bg-[#65D9AF]/10 p-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="text-[11px] font-medium text-[#65D9AF] flex items-center gap-1.5">
                <Youtube className="h-3.5 w-3.5" />
                Matched from your YouTube channel
              </div>
              <div className="text-[13px] font-semibold text-studio-text mt-0.5 truncate">
                {nicheOptions.youtube_analysis.detected_niche}
              </div>
            </div>
            <Button
              size="sm"
              loading={busy}
              onClick={() =>
                applyNiche({
                  niche: nicheOptions.youtube_analysis!.detected_niche!,
                  target_audience: nicheOptions.youtube_analysis!.target_audience,
                  editorial_direction: nicheOptions.youtube_analysis!.editorial_direction,
                  brand_voice_tone: nicheOptions.youtube_analysis!.brand_voice_tone,
                })
              }
            >
              <RefreshCw className="h-3 w-3" />
              Restore match
            </Button>
          </div>
        )}

        {Array.isArray(nicheOptions?.presets) && nicheOptions.presets.length > 0 && (
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
              Preset niches
            </div>
            <div className="flex flex-wrap gap-2">
              {nicheOptions.presets.map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  disabled={busy}
                  onClick={() => applyNiche(preset)}
                  className="rounded-[8px] border border-studio-borderStrong bg-studio-panel2 hover:bg-studio-elevated hover:border-studio-accent/50 px-3 py-1.5 text-[12px] font-medium text-studio-text transition-colors disabled:opacity-50"
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {Array.isArray(nicheOptions?.recent_niches) && nicheOptions.recent_niches.length > 0 && (
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
              Previously used
            </div>
            <div className="flex flex-wrap gap-2">
              {nicheOptions.recent_niches.map((rn) => (
                <button
                  key={rn.niche}
                  type="button"
                  disabled={busy}
                  onClick={() => applyNiche({ niche: rn.niche })}
                  className="rounded-[8px] border border-studio-border bg-studio-bg hover:border-studio-borderStrong px-2.5 py-1 text-[11px] text-studio-muted hover:text-studio-text transition-colors"
                >
                  {rn.niche}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="space-y-2.5 pt-2 border-t border-studio-border">
          <label className="block text-[12px] font-medium text-studio-text">
            Custom niche (auto-detects editing style, cuts, voice &amp; SFX)
          </label>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              value={customNiche}
              onChange={(e) => {
                setCustomNiche(e.target.value);
                setBlueprintPreview(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && customNiche.trim().length >= 2) {
                  handleAnalyzeCustom();
                }
              }}
              placeholder="e.g. Vox Animation Explainers, Geopolitics, Dark True Crime, Finance..."
              className="studio-input flex-1"
            />
            <Button
              size="sm"
              loading={analyzing}
              disabled={customNiche.trim().length < 2}
              onClick={handleAnalyzeCustom}
              icon={<Sparkles className="h-3.5 w-3.5" />}
            >
              Research Online
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={busy}
              disabled={customNiche.trim().length < 2}
              onClick={() =>
                applyNiche({
                  niche: customNiche,
                  reference_style: referenceStyle,
                  niche_blueprint: blueprintPreview,
                })
              }
            >
              Apply Niche
            </Button>
          </div>

          <input
            value={referenceStyle}
            onChange={(e) => {
              setReferenceStyle(e.target.value);
              setBlueprintPreview(null);
            }}
            placeholder="Optional reference video style to replicate (e.g. Kurzgesagt, Johnny Harris Maps, MagnatesMedia)"
            className="studio-input !text-[12px]"
          />

          {blueprintPreview && <NicheBlueprintCard blueprint={blueprintPreview} />}
        </div>
      </div>
    </Modal>
  );
}
