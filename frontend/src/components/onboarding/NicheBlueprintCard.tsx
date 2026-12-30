"use client";

import React from "react";
import { Film, Mic, Music2, Scissors, Sparkles, Type } from "lucide-react";
import type { NicheBlueprint } from "@/lib/types";

const CUT_LABELS: Record<string, string> = {
  snappy_hard_cuts: "Snappy hard cuts",
  kinetic_slides: "Kinetic slides",
  smooth_dissolves: "Smooth dissolves",
  dramatic_fades: "Dramatic fades",
};

const SFX_LABELS: Record<string, string> = {
  vox_editorial: "Shutter & paper clicks",
  voxel_pop: "Voxel pop SFX",
  cinematic_riser: "Cinematic risers",
  sharp_whoosh: "Sharp whooshes",
  subtle_click: "Subtle clicks",
};

export function NicheBlueprintCard({ blueprint }: { blueprint: NicheBlueprint }) {
  const cutLabel = CUT_LABELS[blueprint.pacing_profile.cut_style] || blueprint.pacing_profile.cut_style;
  const sfxLabel = SFX_LABELS[blueprint.audio_and_sfx.sfx_palette] || blueprint.audio_and_sfx.sfx_palette;
  const voiceShort = blueprint.voice_profile.voice_name
    .replace(/^en-[A-Z]{2}-/, "")
    .replace(/(Multilingual)?Neural$/, "");

  return (
    <div className="rounded-[6px] border border-[#2CE5A0]/30 bg-[#141417] p-3 space-y-2.5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-[#2CE5A0]">
            <Sparkles className="h-3 w-3 shrink-0" />
            <span className="truncate">Detected Style: {blueprint.detected_category}</span>
          </div>
          <p className="text-[11px] text-[#A1A1AA] mt-0.5 leading-relaxed">{blueprint.style_summary}</p>
        </div>
        <span className="shrink-0 rounded px-1.5 py-0.5 text-[9px] font-mono uppercase border border-[#2C2C34] bg-[#1B1B20] text-[#A1A1AA]">
          {blueprint.analysis_source === "online_researched"
            ? "Researched Online"
            : blueprint.analysis_source === "ai_refined"
              ? "AI Analyzed"
              : "Matched"}
        </span>
      </div>

      {blueprint.visual_treatment_notes && (
        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2.5 py-1.5 text-[10px] text-[#D4D4D8] flex flex-wrap items-center justify-between gap-2">
          <span className="truncate">
            <strong className="text-[#F5F5F7]">Visual Recipe:</strong> {blueprint.visual_treatment_notes}
          </span>
          {blueprint.palette_colors && (
            <span className="inline-flex items-center gap-1 shrink-0">
              {(["bg", "accent", "secondary"] as const).map((k) => {
                const c = blueprint.palette_colors?.[k];
                return c ? (
                  <span
                    key={k}
                    title={`${k}: ${c}`}
                    className="h-3 w-3 rounded-full border border-white/25"
                    style={{ backgroundColor: c }}
                  />
                ) : null;
              })}
            </span>
          )}
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5 text-[10px]">
        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2 py-1.5 flex items-center gap-1.5">
          <Scissors className="h-3 w-3 text-[#2CE5A0] shrink-0" />
          <div className="min-w-0">
            <div className="text-[#71717A]">Cuts &amp; Pacing</div>
            <div className="text-[#F5F5F7] font-medium truncate">
              ~{blueprint.pacing_profile.avg_scene_duration_sec}s · {cutLabel}
            </div>
          </div>
        </div>

        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2 py-1.5 flex items-center gap-1.5">
          <Mic className="h-3 w-3 text-[#60A5FA] shrink-0" />
          <div className="min-w-0">
            <div className="text-[#71717A]">Voice &amp; Rate</div>
            <div className="text-[#F5F5F7] font-medium truncate">
              {voiceShort} · {blueprint.voice_profile.speaking_rate}x
            </div>
          </div>
        </div>

        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2 py-1.5 flex items-center gap-1.5">
          <Music2 className="h-3 w-3 text-[#F59E0B] shrink-0" />
          <div className="min-w-0">
            <div className="text-[#71717A]">Music &amp; SFX</div>
            <div className="text-[#F5F5F7] font-medium truncate">
              {blueprint.audio_and_sfx.music_mood_query} · {sfxLabel}
            </div>
          </div>
        </div>

        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2 py-1.5 flex items-center gap-1.5">
          <Film className="h-3 w-3 text-[#F5F5F7] shrink-0" />
          <div className="min-w-0">
            <div className="text-[#71717A]">Visual Look</div>
            <div className="text-[#F5F5F7] font-medium truncate">
              {blueprint.visual_style.is_vox
                ? "Vox Editorial Cutouts"
                : blueprint.visual_style.is_voxel
                  ? "3D Voxel Diorama"
                  : (blueprint.visual_style.color_grade_key || "Editorial").replace(/_/g, " ")}
            </div>
          </div>
        </div>

        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2 py-1.5 flex items-center gap-1.5">
          <Type className="h-3 w-3 text-[#A1A1AA] shrink-0" />
          <div className="min-w-0">
            <div className="text-[#71717A]">Captions</div>
            <div className="text-[#F5F5F7] font-medium truncate">
              {blueprint.caption_style.words_per_beat} words{blueprint.caption_style.uppercase ? " · CAPS" : ""}
            </div>
          </div>
        </div>

        <div className="rounded-[4px] border border-[#242429] bg-[#18181D] px-2 py-1.5 flex items-center gap-1.5">
          <span
            className="h-2.5 w-2.5 rounded-full shrink-0 border border-white/20"
            style={{ backgroundColor: blueprint.visual_style.progress_bar_hex }}
          />
          <div className="min-w-0">
            <div className="text-[#71717A]">Target Length</div>
            <div className="text-[#F5F5F7] font-medium truncate">
              {blueprint.pacing_profile.target_duration_sec}s Short
            </div>
          </div>
        </div>
      </div>

      {Array.isArray(blueprint.style_sources) && blueprint.style_sources.length > 0 && (
        <details className="pt-1 border-t border-[#242429]">
          <summary className="cursor-pointer text-[10px] font-medium text-[#2CE5A0] hover:underline">
            Online style references researched ({blueprint.style_sources.length})
          </summary>
          <div className="mt-1.5 space-y-1 max-h-32 overflow-y-auto">
            {blueprint.style_sources.map((src, idx) => (
              <a
                key={`${src.url}-${idx}`}
                href={src.url}
                target="_blank"
                rel="noreferrer"
                className="block rounded-[4px] bg-[#18181D] px-2 py-1 text-[10px] hover:bg-[#222229] transition-colors"
              >
                <span className="text-[#A1A1AA] mr-1.5">[{src.source}]</span>
                <span className="text-[#F5F5F7] font-medium">{src.title}</span>
              </a>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}
