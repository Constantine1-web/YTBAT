"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clapperboard, Film, Mic, Music2, ShieldCheck, Upload } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { SearchInput } from "@/components/ui/SearchInput";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { getMusicLicenseInfo } from "@/lib/status";
import type { MusicTrackItem, Production } from "@/lib/types";

type LibFilter = "all" | "video" | "images" | "audio";

export default function VideoLibraryPage() {
  const [productions, setProductions] = useState<Production[]>([]);
  const [selectedProdId, setSelectedProdId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [musicLibrary, setMusicLibrary] = useState<MusicTrackItem[]>([]);
  const [activeAsset, setActiveAsset] = useState<Record<string, any> | null>(null);
  const [filter, setFilter] = useState<LibFilter>("all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    apiRequest<Production[]>("/api/v1/productions")
      .then((rows) => {
        setProductions(rows);
        if (rows[0]) setSelectedProdId(rows[0].id);
      })
      .catch(() => null);
    apiRequest<MusicTrackItem[]>("/api/v1/assets/music-library")
      .then(setMusicLibrary)
      .catch(() => null);
  }, []);

  useEffect(() => {
    if (!selectedProdId) return;
    apiRequest<Record<string, any>>(`/api/v1/productions/${selectedProdId}`)
      .then((d) => {
        setDetail(d);
        const finalVid = (d.assets || []).find((a: any) => a.id === d.production.final_video_asset_id);
        setActiveAsset(finalVid || (d.assets || [])[0] || null);
      })
      .catch(() => null);
  }, [selectedProdId]);

  const prodAssets: Array<Record<string, any>> = detail?.assets || [];
  const combinedAssets: Array<Record<string, any>> = [
    ...prodAssets,
    ...musicLibrary
      .filter((m) => !prodAssets.some((pa) => pa.id === m.id))
      .map((m) => ({
        ...m,
        asset_type: "music_track",
        rights: {
          source_type: m.source_type,
          license_name: m.license_name,
          licensor_name: m.licensor_name,
          commercial_use_allowed: m.commercial_use_allowed,
          attribution_required: m.attribution_required,
          attribution_text: m.attribution_text,
        },
      })),
  ];

  const visibleAssets = combinedAssets.filter((a) => {
    const type = String(a.asset_type || "");
    if (filter === "video" && !type.includes("video")) return false;
    if (filter === "audio" && !type.includes("audio") && !type.includes("music")) return false;
    if (filter === "images" && !type.includes("image") && !type.includes("thumbnail")) return false;
    const q = search.trim().toLowerCase();
    if (q) {
      const hay = `${type} ${a.storage_key || ""} ${a.provider || ""} ${a.model || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const activeLicense = activeAsset ? getMusicLicenseInfo(activeAsset as MusicTrackItem) : null;

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Production Studio · Media Vault"
        title="Media & rights vault"
        subtitle="Inspect rendered 9:16 cuts, scene footage, narration stems, covers, and cleared music licenses."
        actions={
          <Link href="/studio" className="studio-btn text-[12px]">
            <Clapperboard className="h-3.5 w-3.5" />
            <span>Back to Production Studio</span>
          </Link>
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <section className="xl:col-span-7 studio-card overflow-hidden flex flex-col min-h-[560px]">
          <div className="p-4 border-b border-studio-border space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <SearchInput
                value={search}
                onChange={setSearch}
                placeholder="Search clips, music tracks, sources..."
                ariaLabel="Search media vault"
                compact
                className="flex-1 min-w-[200px]"
              />
              <select
                aria-label="Filter by Short"
                value={selectedProdId || ""}
                onChange={(e) => setSelectedProdId(e.target.value)}
                className="studio-input w-auto max-w-[240px] !py-1.5 !text-[12px]"
              >
                {productions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    { id: "all", label: "All media" },
                    { id: "video", label: "Video" },
                    { id: "images", label: "Images & Covers" },
                    { id: "audio", label: "Narration & Music" },
                  ] as const
                ).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setFilter(t.id)}
                    className={`rounded-[8px] border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      filter === t.id
                        ? "bg-[#9B83FF]/14 border-[#9B83FF]/40 text-studio-text"
                        : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-studio-text"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
              <Link href="/settings" className="studio-btn !py-1 !px-2.5 text-[11px]">
                <Upload className="h-3 w-3" />
                <span>Add cleared music</span>
              </Link>
            </div>
          </div>

          <div className="p-4 grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 max-h-[580px] overflow-y-auto">
            {visibleAssets.length === 0 ? (
              <div className="col-span-full py-10">
                <EmptyState
                  compact
                  title="No assets match this filter"
                  description="Switch filters or pick another Short to inspect its media and license records."
                />
              </div>
            ) : (
              visibleAssets.map((a) => {
                const type = String(a.asset_type || "");
                const isImg = type.includes("image") || type.includes("thumbnail");
                const isVid = type.includes("video");
                const isAudio = type.includes("audio") || type.includes("music");
                const fname = String(a.storage_key || type).split("/").pop() || type;
                const active = activeAsset?.id === a.id;
                return (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => setActiveAsset(a)}
                    className={`text-left studio-subcard overflow-hidden transition-colors ${
                      active ? "border-studio-accent ring-1 ring-studio-accent/40" : "hover:border-studio-borderStrong"
                    }`}
                  >
                    <div className="h-24 bg-studio-bg relative flex items-center justify-center">
                      {isImg ? (
                        <AuthorizedImage assetId={a.id} alt={fname} className="w-full h-full object-cover" />
                      ) : isAudio ? (
                        <div className="flex flex-col items-center gap-1 text-studio-emerald">
                          {type === "music_track" ? <Music2 className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                          <span className="text-[10px]">{type === "music_track" ? "Music" : "Audio"}</span>
                        </div>
                      ) : (
                        <Film className="h-5 w-5 text-studio-accent" />
                      )}
                      <span className="absolute top-1.5 left-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[9px] font-medium text-white">
                        {isAudio ? (type === "music_track" ? "Music" : "Audio") : isVid ? "Video" : "Image"}
                      </span>
                    </div>
                    <div className="p-2.5 space-y-0.5">
                      <div className="text-[11px] font-medium text-studio-text truncate">{fname}</div>
                      <div className="text-[10px] text-studio-subtle truncate">
                        {Math.round(Number(a.file_size_bytes || 0) / 1024)} KB
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        <section className="xl:col-span-5 studio-card overflow-hidden flex flex-col min-h-[560px]">
          <div className="px-5 py-3.5 border-b border-studio-border flex items-center justify-between gap-2">
            <span className="text-[13px] font-semibold text-studio-text truncate">
              {activeAsset ? String(activeAsset.storage_key || activeAsset.asset_type).split("/").pop() : "Preview"}
            </span>
            {detail?.production?.id && (
              <Link href={`/studio/${detail.production.id}`} className="studio-btn !py-1 !px-2.5 text-[11px]">
                <Clapperboard className="h-3 w-3" />
                <span>Open in Studio</span>
              </Link>
            )}
          </div>

          <div className="flex-1 p-5 flex flex-col items-center justify-center gap-4">
            {!activeAsset ? (
              <p className="text-[12px] text-studio-subtle">Select any asset to preview it and verify licensing.</p>
            ) : (
              <>
                {String(activeAsset.asset_type).includes("video") ? (
                  <AuthorizedVideo
                    assetId={activeAsset.id}
                    className="w-56 aspect-[9/16] rounded-[14px] border-[4px] border-studio-borderStrong bg-black"
                  />
                ) : String(activeAsset.asset_type).includes("audio") ||
                  String(activeAsset.asset_type).includes("music") ? (
                  <div className="w-full studio-subcard p-4 space-y-3">
                    <div className="text-[12px] font-semibold text-studio-accent">Audio preview</div>
                    <AuthorizedAudio assetId={activeAsset.id} />
                  </div>
                ) : (
                  <AuthorizedImage
                    assetId={activeAsset.id}
                    alt={String(activeAsset.asset_type)}
                    className="max-h-80 rounded-[10px] border border-studio-border bg-black object-contain"
                  />
                )}

                <div className="w-full studio-subcard p-4 space-y-2 text-[12px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-studio-text">Rights &amp; license proof</span>
                    <StatusBadge tone={activeLicense?.requiresAttribution ? "yellow" : "green"}>
                      <ShieldCheck className="h-3 w-3" />
                      {activeAsset.rights?.commercial_use_allowed ? "Commercial cleared" : "Rights recorded"}
                    </StatusBadge>
                  </div>
                  {activeLicense && (
                    <div className="text-studio-muted space-y-1">
                      <div>
                        License: <strong className="text-studio-text">{activeLicense.licenseName}</strong> ({activeLicense.licensorName})
                      </div>
                      {activeLicense.requiresAttribution && (
                        <div className="rounded-[6px] border border-[#F0BD70]/25 bg-[#F0BD70]/10 px-2.5 py-1.5 text-[11px] text-studio-amber">
                          Attribution required
                          {activeLicense.attributionText ? `: ${activeLicense.attributionText}` : " — credit the creator in your YouTube description."}
                        </div>
                      )}
                    </div>
                  )}
                  <details className="pt-1">
                    <summary className="cursor-pointer text-[11px] text-studio-subtle hover:text-studio-text">
                      File details
                    </summary>
                    <div className="mt-2 grid grid-cols-2 gap-1.5 text-[11px] font-mono text-studio-muted">
                      <div>Provider: {activeAsset.provider || "local"}</div>
                      <div>Format: {activeAsset.mime_type}</div>
                      <div>Size: {Number(activeAsset.file_size_bytes || 0).toLocaleString()} bytes</div>
                    </div>
                  </details>
                </div>
              </>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
