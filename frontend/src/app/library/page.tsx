"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiRequest } from "@/lib/api";
import { AuthorizedVideo } from "@/components/media/AuthorizedMedia";
import type { Production } from "@/lib/types";

export default function VideoLibraryPage() {
  const [productions, setProductions] = useState<Production[]>([]);
  const [selected, setSelected] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    apiRequest<Production[]>("/api/v1/productions").then((rows) => {
      setProductions(rows);
      if (rows[0]) {
        apiRequest<Record<string, any>>(`/api/v1/productions/${rows[0].id}`).then(setSelected);
      }
    }).catch(() => null);
  }, []);

  const selectProd = (id: string) => {
    apiRequest<Record<string, any>>(`/api/v1/productions/${id}`).then(setSelected);
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Video Library</h1>
        <p className="text-sm text-slate-400">
          Inspect finished Shorts, previous script versions, scene assets, narration, music, and thumbnails.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="rounded-xl border border-studio-border bg-studio-surface p-4 space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Productions</h2>
          {productions.map((p) => (
            <button
              key={p.id}
              onClick={() => selectProd(p.id)}
              className="w-full text-left p-3 rounded-lg border border-studio-border bg-studio-bg hover:border-slate-500 space-y-1"
            >
              <div className="text-sm font-medium text-white">{p.title}</div>
              <div className="text-[11px] font-mono text-slate-400">{p.state}</div>
            </button>
          ))}
        </div>

        <div className="lg:col-span-2 rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
          {!selected ? (
            <p className="text-sm text-slate-500">Select a production to inspect its media archive.</p>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-medium text-white">{selected.production.title}</h2>
                <Link href={`/studio/${selected.production.id}`} className="text-xs text-studio-sky underline">
                  Open Studio Detail
                </Link>
              </div>

              {selected.production.final_video_asset_id && (
                <AuthorizedVideo
                  assetId={selected.production.final_video_asset_id}
                  className="w-60 aspect-[9/16] rounded-lg border border-studio-border bg-black"
                />
              )}

              <div>
                <h3 className="text-xs font-semibold uppercase text-slate-400 mb-2">Stored Assets</h3>
                <div className="space-y-2">
                  {(selected.assets || []).map((a: any) => (
                    <div key={a.id} className="flex items-center justify-between text-xs bg-studio-bg border border-studio-border rounded px-3 py-2">
                      <span className="font-mono text-slate-200">{a.asset_type} ({a.mime_type})</span>
                      <span className="text-slate-400">{a.provider || "local"} • {a.file_size_bytes} bytes</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
