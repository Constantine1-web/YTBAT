"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CalendarClock, CheckCircle2, ExternalLink, Globe, RefreshCw, UploadCloud } from "lucide-react";
import { apiRequest } from "@/lib/api";

function PublishingManagerContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [conn, setConn] = useState<Record<string, any> | null>(null);
  const [uploads, setUploads] = useState<Array<Record<string, any>>>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<Record<string, any>>("/api/v1/youtube/connection").then(setConn).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/youtube/uploads").then(setUploads).catch(() => null);
  };

  useEffect(() => {
    const code = searchParams.get("oauth_code");
    const state = searchParams.get("oauth_state");
    const oauthErr = searchParams.get("oauth_error");
    if (oauthErr) {
      setError(`YouTube OAuth declined or failed: ${oauthErr}`);
      router.replace("/publishing");
      return;
    }
    if (code) {
      if (!state) {
        setError("YouTube OAuth callback missing CSRF state parameter. Please click Connect YouTube Channel again.");
        router.replace("/publishing");
        return;
      }
      apiRequest<{ channel_title?: string; channel_id?: string }>("/api/v1/youtube/oauth/callback", {
        method: "POST",
        body: JSON.stringify({ code, state }),
      })
        .then((res) => {
          setStatusMsg(`Connected YouTube channel: ${res.channel_title || res.channel_id || "Authorized"}`);
          router.replace("/publishing");
          load();
        })
        .catch((err) => {
          setError(err instanceof Error ? err.message : "OAuth token exchange failed.");
          router.replace("/publishing");
        });
      return;
    }
    load();
  }, [searchParams, router]);

  const handleConnectYouTube = async () => {
    setError(null);
    try {
      const res = await apiRequest<{ authorization_url: string }>("/api/v1/youtube/oauth/start");
      window.location.href = res.authorization_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "OAuth start failed.");
    }
  };

  const handlePoll = async (productionId: string) => {
    await apiRequest(`/api/v1/youtube/productions/${productionId}/poll-processing`, { method: "POST" });
    load();
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Publishing Manager</h1>
          <p className="text-sm text-slate-400">
            Connected YouTube channel, private uploads, processing verification, and public history.
          </p>
        </div>
        <button
          onClick={handleConnectYouTube}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-medium text-white"
        >
          <UploadCloud className="h-4 w-4" />
          {conn?.connected ? "Reconnect YouTube OAuth" : "Connect YouTube Channel"}
        </button>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/40 text-xs text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4" />
          {statusMsg}
        </div>
      )}
      {error && <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/40 text-xs text-red-300">{error}</div>}

      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 flex items-center justify-between">
        <div>
          <div className="text-xs uppercase text-slate-400">Connected Channel</div>
          <div className="text-lg font-medium text-white mt-1">
            {conn?.connected ? conn.channel_title || conn.channel_id : "Not Connected"}
          </div>
        </div>
        <span className={`px-3 py-1 rounded-full text-xs font-mono ${conn?.connected ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"}`}>
          {conn?.connected ? "OAUTH CONNECTED" : "DISCONNECTED"}
        </span>
      </div>

      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider">YouTube Uploads & Processing</h2>
        {uploads.length === 0 ? (
          <p className="text-sm text-slate-500">No uploads yet. Approve a completed production in the Review Queue.</p>
        ) : (
          <div className="space-y-3">
            {uploads.map((u) => (
              <div key={u.id} className="rounded-lg border border-studio-border bg-studio-bg p-4 flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="text-sm font-medium text-white">{u.submitted_title}</div>
                  <div className="text-xs text-slate-400 font-mono">
                    Privacy: {u.privacy_status} • Processing: {u.processing_status} • Synthetic Disclosure:{" "}
                    {String(u.contains_synthetic_media)}
                  </div>
                  {u.scheduled_publish_at && (
                    <div className="inline-flex items-center gap-1.5 mt-1 px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[11px] font-mono">
                      <CalendarClock className="h-3.5 w-3.5" />
                      SCHEDULED: {new Date(u.scheduled_publish_at).toLocaleString()}
                    </div>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  {u.processing_status !== "succeeded" && (
                    <button
                      onClick={() => handlePoll(u.production_id)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-studio-border text-xs text-slate-200"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Check Processing
                    </button>
                  )}
                  {u.youtube_url && (
                    <a
                      href={u.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-studio-elevated text-xs text-studio-sky"
                    >
                      {u.privacy_status === "public" ? <Globe className="h-3.5 w-3.5" /> : null}
                      View on YouTube
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function PublishingManagerPage() {
  return (
    <Suspense fallback={<div className="text-sm text-slate-400">Loading Publishing Manager...</div>}>
      <PublishingManagerContent />
    </Suspense>
  );
}
