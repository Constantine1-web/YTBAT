"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clapperboard, Film, Mic, Music2, Search, ShieldCheck, Upload } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import { getBadgeClasses } from "@/lib/status";
import type { Production } from "@/lib/types";

type LibFilter = "all" | "video" | "images" | "audio";

export default function VideoLibraryPage() {
  const [productions, setProductions] = useState<Production[]>([]);
  const [selectedProdId, setSelectedProdId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, any> | null>(null);
  const [musicLibrary, setMusicLibrary] = useState<Array<Record<string, any>>>([]);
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
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library")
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
  const combinedAssets = [
    ...prodAssets,
    ...musicLibrary.filter((m) => !prodAssets.some((pa) => pa.id === m.id)),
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

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#A995FF]">
            Production Studio · Media Vault
          </div>
          <h1 className="text-[24px] font-semibold tracking-tight text-studio-text mt-1">Media &amp; rights vault</h1>
          <p className="text-[13px] text-studio-muted mt-1">
            Inspect rendered 9:16 cuts, scene clips, voiceover stems, covers, and cleared music licences.
          </p>
        </div>
        <Link href="/studio" className="studio-btn">
          <Clapperboard className="h-3.5 w-3.5" />
          <span>Back to Production Studio</span>
        </Link>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <section className="xl:col-span-7 studio-card overflow-hidden flex flex-col min-h-[560px]">
          <div className="p-4 border-b border-studio-border space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="h-3.5 w-3.5 text-studio-subtle absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search clips, music tracks, sources..."
                  className="studio-input pl-8 py-1.5 text-[12px]"
                />
              </div>
              <select
                aria-label="Filter by Short"
                value={selectedProdId || ""}
                onChange={(e) => setSelectedProdId(e.target.value)}
                className="studio-input w-auto max-w-[240px] py-1.5 text-[12px]"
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
                    className={`rounded-full border px-3 py-1 text-[11px] font-medium transition-colors ${
                      filter === t.id
                        ? "bg-[#211B3A] border-[#8A6CFF]/50 text-white"
                        : "bg-studio-panel2 border-studio-border text-studio-muted hover:text-white"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
              <Link href="/settings" className="studio-btn text-[11px] py-1">
                <Upload className="h-3 w-3" />
                <span>Add cleared music</span>
              </Link>
            </div>
          </div>

          <div className="p-4 grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 max-h-[580px] overflow-y-auto">
            {visibleAssets.length === 0 ? (
              <p className="col-span-full text-[13px] text-studio-subtle py-12 text-center">
                No assets match the current filter.
              </p>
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
                    className={`text-left studio-subcard overflow-hidden transition-all ${
                      active ? "border-[#8A6CFF] ring-2 ring-[#8A6CFF]/30" : "hover:border-[#49426A]"
                    }`}
                  >
                    <div className="h-24 bg-[#0D0C15] relative flex items-center justify-center">
                      {isImg ? (
                        <AuthorizedImage assetId={a.id} alt={fname} className="w-full h-full object-cover" />
                      ) : isAudio ? (
                        <div className="flex flex-col items-center gap-1 text-[#83EDC3]">
                          {type === "music_track" ? <Music2 className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                          <span className="text-[10px]">Audio</span>
                        </div>
                      ) : (
                        <Film className="h-5 w-5 text-[#C7B8FF]" />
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
              {activeAsset ? String(activeAsset.storage_key || activeAsset.asset_type).split("/").pop() : "Preview monitor"}
            </span>
            {detail?.production?.id && (
              <Link href={`/studio/${detail.production.id}`} className="studio-btn text-[11px] py-1">
                <Clapperboard className="h-3 w-3" />
                <span>Open in Studio</span>
              </Link>
            )}
          </div>

          <div className="flex-1 p-5 flex flex-col items-center justify-center gap-4">
            {!activeAsset ? (
              <p className="text-[12px] text-studio-subtle">Select any clip, image, or audio file to inspect.</p>
            ) : (
              <>
                {String(activeAsset.asset_type).includes("video") ? (
                  <AuthorizedVideo
                    assetId={activeAsset.id}
                    className="w-56 aspect-[9/16] rounded-[18px] border-[4px] border-[#29263A] bg-black"
                  />
                ) : String(activeAsset.asset_type).includes("audio") || String(activeAsset.asset_type).includes("music") ? (
                  <div className="w-full studio-subcard p-4 space-y-3">
                    <div className="text-[12px] font-semibold text-[#C7B8FF]">Audio track preview</div>
                    <AuthorizedAudio assetId={activeAsset.id} />
                  </div>
                ) : (
                  <AuthorizedImage
                    assetId={activeAsset.id}
                    alt={String(activeAsset.asset_type)}
                    className="max-h-80 rounded-[14px] border border-studio-border bg-black object-contain"
                  />
                )}

                <div className="w-full studio-subcard p-4 space-y-2 text-[12px]">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-studio-text">Rights &amp; file details</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${getBadgeClasses("green")}`}>
                      <ShieldCheck className="inline h-3 w-3 mr-1" />
                      {activeAsset.rights?.commercial_use_allowed ? "Commercial cleared" : "Rights recorded"}
                    </span>
                  </div>
                  {activeAsset.rights && (
                    <div className="text-studio-muted space-y-1">
                      <div>
                        Licence: <strong className="text-studio-text">{activeAsset.rights.license_name}</strong> ({activeAsset.rights.licensor_name})
                      </div>
                      {activeAsset.rights.attribution_text && (
                        <div className="text-[#F2CA77]">Attribution: {activeAsset.rights.attribution_text}</div>
                      )}
                    </div>
                  )}
                  <details className="pt-1">
                    <summary className="cursor-pointer text-[11px] text-studio-subtle hover:text-studio-text">
                      Advanced file details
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
