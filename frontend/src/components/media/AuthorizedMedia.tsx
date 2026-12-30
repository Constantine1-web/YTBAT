"use client";

import React, { useEffect, useState } from "react";
import { getMediaAssetUrl } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";

async function resolveToken(): Promise<string | null> {
  const supabase = getSupabaseClient();
  if (supabase) {
    const { data } = await supabase.auth.getSession();
    if (data.session?.access_token) return data.session.access_token;
  }
  if (typeof window !== "undefined") {
    return window.localStorage.getItem("ytbat_dev_token");
  }
  return null;
}

function useAuthorizedBlobUrl(assetId: string | null | undefined): string | null {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!assetId) {
      setBlobUrl(null);
      return;
    }
    let active = true;
    let createdUrl: string | null = null;

    (async () => {
      const token = await resolveToken();
      const headers: Record<string, string> = {};
      if (token) headers.Authorization = `Bearer ${token}`;
      const resp = await fetch(getMediaAssetUrl(assetId), { headers });
      if (!resp.ok || !active) return;
      const blob = await resp.blob();
      createdUrl = URL.createObjectURL(blob);
      if (active) setBlobUrl(createdUrl);
    })().catch(() => null);

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [assetId]);

  return blobUrl;
}

export function AuthorizedVideo({
  assetId,
  className,
  videoRef,
  controls = true,
  muted = false,
  playsInline = false,
  preload = "metadata",
  onTimeUpdate,
  onLoadedMetadata,
  onPlay,
  onPause,
  onEnded,
}: {
  assetId: string;
  className?: string;
  videoRef?: React.RefObject<HTMLVideoElement | null>;
  controls?: boolean;
  muted?: boolean;
  playsInline?: boolean;
  preload?: "none" | "metadata" | "auto";
  onTimeUpdate?: React.ReactEventHandler<HTMLVideoElement>;
  onLoadedMetadata?: React.ReactEventHandler<HTMLVideoElement>;
  onPlay?: React.ReactEventHandler<HTMLVideoElement>;
  onPause?: React.ReactEventHandler<HTMLVideoElement>;
  onEnded?: React.ReactEventHandler<HTMLVideoElement>;
}) {
  const src = useAuthorizedBlobUrl(assetId);
  if (!src) {
    return (
      <div className={`${className || ""} flex items-center justify-center text-xs text-slate-500`}>
        Loading video...
      </div>
    );
  }
  return (
    <video
      ref={videoRef}
      controls={controls}
      muted={muted}
      playsInline={playsInline}
      preload={preload}
      className={className}
      src={src}
      onTimeUpdate={onTimeUpdate}
      onLoadedMetadata={onLoadedMetadata}
      onPlay={onPlay}
      onPause={onPause}
      onEnded={onEnded}
    />
  );
}

export function AuthorizedImage({
  assetId,
  alt,
  className,
}: {
  assetId: string;
  alt: string;
  className?: string;
}) {
  const src = useAuthorizedBlobUrl(assetId);
  if (!src) {
    return (
      <div className={`${className || ""} flex items-center justify-center text-xs text-slate-500 bg-studio-bg`}>
        Loading...
      </div>
    );
  }
  return <img alt={alt} className={className} src={src} />;
}

export function AuthorizedAudio({ assetId, className }: { assetId: string; className?: string }) {
  const src = useAuthorizedBlobUrl(assetId);
  if (!src) {
    return (
      <div className={`${className || ""} flex items-center text-xs text-slate-500 py-1`}>
        Loading audio...
      </div>
    );
  }
  return <audio controls className={className || "w-full h-9"} src={src} />;
}
