"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clapperboard, Film, Mic, Music2, Search, ShieldCheck, Upload } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio, AuthorizedImage, AuthorizedVideo } from "@/components/media/AuthorizedMedia";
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
        if (rows[0]) {
          setSelectedProdId(rows[0].id);
        }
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
    <div className="max-w-[1600px] mx-auto space-y-4">
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* LEFT PANE: NOVACUT PROJECT MEDIA VAULT */}
        <section className="xl:col-span-7 rounded-2xl border border-studio-border bg-studio-surface flex flex-col overflow-hidden min-h-[580px]">
          <div className="p-4 border-b border-studio-border/80 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h1 className="text-base font-semibold text-white">Project Media Vault</h1>
                <p className="text-[11px] text-slate-400">
                  Finished 9:16 Shorts, archival footage, narration stems &amp; licensed royalty-free music.
                </p>
              </div>
              <select
                aria-label="Filter by production"
                value={selectedProdId || ""}
                onChange={(e) => setSelectedProdId(e.target.value)}
                className="rounded-lg border border-studio-border bg-studio-bg px-3 py-1.5 text-xs text-white max-w-[240px]"
              >
                {productions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search media, music tracks, providers..."
                  className="w-full rounded-lg border border-studio-border bg-studio-bg pl-8 pr-3 py-1.5 text-xs text-white focus:border-studio-accent focus:outline-none"
                />
              </div>
              <Link
                href="/settings"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-md shadow-violet-500/20"
              >
                <Upload className="h-3.5 w-3.5" />
                Upload Music
              </Link>
            </div>

            <div className="flex items-center gap-4 text-xs border-b border-studio-border/50 pb-1.5">
              {(
                [
                  { id: "all", label: "All" },
                  { id: "video", label: "Video" },
                  { id: "audio", label: "Audio & Music" },
                  { id: "images", label: "Images & Covers" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilter(tab.id)}
                  className={`pb-2 -mb-[7px] border-b-2 transition-colors ${
                    filter === tab.id
                      ? "border-studio-accent text-violet-300 font-semibold"
                      : "border-transparent text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-4 max-h-[580px]">
            {visibleAssets.length === 0 ? (
              <div className="py-16 text-center text-xs text-slate-500">
                No matching media assets stored for this filter yet.
              </div>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
                {visibleAssets.map((a) => {
                  const type = String(a.asset_type || "");
                  const isVid = type.includes("video");
                  const isAudio = type.includes("audio") || type.includes("music");
                  const isImg = type.includes("image") || type.includes("thumbnail");
                  const isSel = activeAsset?.id === a.id;
                  const fname = String(a.storage_key || type).split("/").pop() || type;
                  return (
                    <button
                      key={a.id}
                      type="button"
                      onClick={() => setActiveAsset(a)}
                      className={`text-left rounded-xl border overflow-hidden bg-studio-bg transition-all ${
                        isSel
                          ? "border-studio-accent ring-2 ring-studio-accent/40 shadow-lg shadow-violet-500/15"
                          : "border-studio-border hover:border-violet-400/50"
                      }`}
                    >
                      <div className="relative w-full aspect-[4/3] bg-black overflow-hidden">
                        {isImg ? (
                          <AuthorizedImage assetId={a.id} alt={fname} className="w-full h-full object-cover" />
                        ) : isVid ? (
                          <AuthorizedVideo assetId={a.id} controls={false} className="w-full h-full object-cover" />
                        ) : (
                          <div
                            className={`w-full h-full flex items-center justify-center bg-gradient-to-br ${
                              type === "music_track"
                                ? "from-violet-700/60 via-indigo-900/60 to-studio-surface"
                                : "from-emerald-800/50 via-teal-950/60 to-studio-surface"
                            }`}
                          >
                            {type === "music_track" ? (
                              <Music2 className="h-7 w-7 text-violet-300" />
                            ) : (
                              <Mic className="h-7 w-7 text-emerald-300" />
                            )}
                          </div>
                        )}
                        <span className="absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded bg-black/75 border border-white/10 text-[9px] font-mono text-white">
                          {isAudio ? (type === "music_track" ? "MUSIC" : "AUDIO") : isVid ? "VIDEO" : "IMAGE"}
                        </span>
                        {a.duration_sec && (
                          <span className="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/75 text-[9px] font-mono text-white">
                            {Number(a.duration_sec).toFixed(1)}s
                          </span>
                        )}
                      </div>
                      <div className="p-2 space-y-0.5">
                        <div className="text-[11px] font-medium text-white truncate">{fname}</div>
                        <div className="text-[10px] font-mono text-slate-400 truncate">
                          {a.provider || "local"} • {Math.round(Number(a.file_size_bytes || 0) / 1024)} KB
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        {/* RIGHT PANE: ASSET PREVIEW STAGE & LICENSE VERIFICATION */}
        <section className="xl:col-span-5 rounded-2xl border border-studio-border bg-[#08070E] flex flex-col overflow-hidden min-h-[580px]">
          <div className="h-11 px-4 border-b border-studio-border/80 bg-studio-surface/70 flex items-center justify-between">
            <span className="text-xs font-semibold text-white truncate">
              {activeAsset ? String(activeAsset.storage_key || activeAsset.asset_type).split("/").pop() : "Asset Monitor"}
            </span>
            {detail?.production?.id && (
              <Link
                href={`/studio/${detail.production.id}`}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-studio-border bg-studio-elevated hover:border-violet-400/50 text-[11px] text-slate-200"
              >
                <Clapperboard className="h-3 w-3" /> Open NLE Studio
              </Link>
            )}
          </div>

          <div className="flex-1 p-5 flex flex-col items-center justify-center gap-4">
            {!activeAsset ? (
              <div className="text-center text-xs text-slate-500 space-y-2">
                <Film className="h-8 w-8 text-slate-600 mx-auto" />
                <p>Select any video, clip, cover, or music track on the left to inspect it.</p>
              </div>
            ) : (
              <>
                {String(activeAsset.asset_type).includes("video") ? (
                  <AuthorizedVideo
                    assetId={activeAsset.id}
                    className="w-60 aspect-[9/16] rounded-xl border border-studio-border bg-black shadow-2xl shadow-violet-500/20"
                  />
                ) : String(activeAsset.asset_type).includes("audio") || String(activeAsset.asset_type).includes("music") ? (
                  <div className="w-full max-w-md rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
                    <div className="flex items-center gap-2 text-xs font-semibold text-violet-300">
                      <Music2 className="h-4 w-4" />
                      {String(activeAsset.asset_type)}
                    </div>
                    <AuthorizedAudio assetId={activeAsset.id} />
                  </div>
                ) : String(activeAsset.asset_type).includes("image") || String(activeAsset.asset_type).includes("thumbnail") ? (
                  <AuthorizedImage
                    assetId={activeAsset.id}
                    alt={String(activeAsset.asset_type)}
                    className="max-h-96 w-auto rounded-xl border border-studio-border bg-black object-contain"
                  />
                ) : (
                  <div className="rounded-xl border border-studio-border bg-studio-surface p-4 text-xs text-slate-300 font-mono">
                    {activeAsset.asset_type} ({activeAsset.mime_type})
                  </div>
                )}

                <div className="w-full rounded-xl border border-studio-border bg-studio-surface p-4 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">Rights &amp; Technical Metadata</span>
                    <span className="inline-flex items-center gap-1 text-emerald-300 font-mono text-[10px]">
                      <ShieldCheck className="h-3.5 w-3.5" />
                      {activeAsset.rights?.commercial_use_allowed ? "COMMERCIAL CLEARED" : "RECORDED"}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-slate-400">
                    <div>Provider: {activeAsset.provider || "local"}</div>
                    <div>Model: {activeAsset.model || "—"}</div>
                    <div>MIME: {activeAsset.mime_type}</div>
                    <div>Size: {Number(activeAsset.file_size_bytes || 0).toLocaleString()} bytes</div>
                  </div>
                  {activeAsset.rights && (
                    <div className="pt-2 border-t border-studio-border text-[11px] text-slate-300 space-y-1">
                      <div>
                        License: <strong className="text-white">{activeAsset.rights.license_name}</strong> (
                        {activeAsset.rights.licensor_name})
                      </div>
                      {activeAsset.rights.attribution_text && (
                        <div className="text-amber-200/90">Attribution: {activeAsset.rights.attribution_text}</div>
                      )}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
