"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CalendarClock, CheckCircle2, ExternalLink, Globe, RefreshCw, Sparkles, UploadCloud } from "lucide-react";
import { apiRequest } from "@/lib/api";

function PublishingManagerContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [conn, setConn] = useState<Record<string, any> | null>(null);
  const [uploads, setUploads] = useState<Array<Record<string, any>>>([]);
  const [calendar, setCalendar] = useState<Record<string, any> | null>(null);
  const [analysis, setAnalysis] = useState<Record<string, any> | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [applyingNiche, setApplyingNiche] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    apiRequest<Record<string, any>>("/api/v1/youtube/connection")
      .then((data) => {
        setConn(data);
        if (data?.latest_analysis) {
          setAnalysis(data.latest_analysis);
        }
      })
      .catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/youtube/uploads").then(setUploads).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/youtube/calendar").then(setCalendar).catch(() => null);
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
      apiRequest<{ channel_title?: string; channel_id?: string; analysis?: Record<string, any> | null }>("/api/v1/youtube/oauth/callback", {
        method: "POST",
        body: JSON.stringify({ code, state }),
      })
        .then((res) => {
          if (res.analysis) setAnalysis(res.analysis);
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

  const handleAnalyzeChannel = async () => {
    setError(null);
    setStatusMsg(null);
    setAnalyzing(true);
    try {
      const res = await apiRequest<Record<string, any>>("/api/v1/youtube/analyze-channel", { method: "POST" });
      setAnalysis(res);
      setStatusMsg(`Analyzed "${res.youtube_channel_title || "YouTube Channel"}": detected niche "${res.detected_niche}".`);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Channel analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleApplyDetectedNiche = async (preset: {
    niche: string;
    target_audience?: string;
    editorial_direction?: string;
    brand_voice_tone?: string;
  }) => {
    setError(null);
    setApplyingNiche(true);
    try {
      await apiRequest("/api/v1/channel/switch-niche", {
        method: "POST",
        body: JSON.stringify({
          niche: preset.niche,
          target_audience: preset.target_audience,
          editorial_direction: preset.editorial_direction,
          brand_voice_tone: preset.brand_voice_tone,
          channel_name: analysis?.youtube_channel_title || conn?.channel_title || undefined,
          youtube_channel_id: analysis?.youtube_channel_id || conn?.channel_id || undefined,
          youtube_channel_title: analysis?.youtube_channel_title || conn?.channel_title || undefined,
        }),
      });
      setStatusMsg(`Studio switched to "${preset.niche}" cleanly.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to apply niche.");
    } finally {
      setApplyingNiche(false);
    }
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

      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-xs uppercase text-slate-400">Connected Channel</div>
            <div className="text-lg font-medium text-white mt-1">
              {conn?.connected ? conn.channel_title || conn.channel_id : "Not Connected"}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {conn?.connected && (
              <button
                type="button"
                disabled={analyzing}
                onClick={handleAnalyzeChannel}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-elevated hover:bg-violet-500/20 border border-studio-accent/40 text-xs font-medium text-violet-200 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5 text-violet-400" />
                {analyzing ? "Analyzing Uploads..." : "Analyze Channel & Detect Niche"}
              </button>
            )}
            <span className={`px-3 py-1 rounded-full text-xs font-mono ${conn?.connected ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"}`}>
              {conn?.connected ? "OAUTH CONNECTED" : "DISCONNECTED"}
            </span>
          </div>
        </div>

        {analysis && (
          <div className="rounded-xl border border-violet-500/30 bg-studio-bg/90 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="text-[11px] font-mono uppercase text-violet-300">
                  Detected Channel Niche ({analysis.analyzed_video_count ?? 0} recent uploads scanned)
                </div>
                <div className="text-sm font-semibold text-white">{analysis.detected_niche}</div>
              </div>
              <button
                type="button"
                disabled={applyingNiche}
                onClick={() =>
                  handleApplyDetectedNiche({
                    niche: analysis.detected_niche,
                    target_audience: analysis.target_audience,
                    editorial_direction: analysis.editorial_direction,
                    brand_voice_tone: analysis.brand_voice_tone,
                  })
                }
                className="px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white disabled:opacity-50"
              >
                {applyingNiche ? "Applying..." : "Apply Primary Niche"}
              </button>
            </div>
            {analysis.channel_summary && <p className="text-xs text-slate-300 leading-relaxed">{analysis.channel_summary}</p>}
            {Array.isArray(analysis.recent_video_themes) && analysis.recent_video_themes.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {analysis.recent_video_themes.map((theme: string, i: number) => (
                  <span
                    key={`${theme}-${i}`}
                    className="px-2 py-0.5 rounded-md bg-studio-surface border border-studio-border text-[11px] text-slate-300"
                  >
                    {theme}
                  </span>
                ))}
              </div>
            )}
            {Array.isArray(analysis.suggested_niches) && analysis.suggested_niches.length > 0 && (
              <div className="pt-2 border-t border-studio-border/60 space-y-2">
                <div className="text-[10px] font-mono uppercase text-slate-400">
                  Sub-Niche & Growth Pivots (Click to Switch)
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {analysis.suggested_niches.map((opt: any, idx: number) => (
                    <div
                      key={`${opt.niche}-${idx}`}
                      className="rounded-lg border border-studio-border bg-studio-surface p-2.5 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-white truncate">{opt.label || opt.niche}</div>
                        <div className="text-[11px] text-slate-400 truncate">{opt.niche}</div>
                      </div>
                      <button
                        type="button"
                        disabled={applyingNiche}
                        onClick={() => handleApplyDetectedNiche(opt)}
                        className="shrink-0 px-2.5 py-1 rounded bg-studio-elevated hover:bg-studio-accent text-[11px] text-slate-200 hover:text-white border border-studio-border"
                      >
                        Apply to Channel
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-violet-400" />
            Publishing Calendar &amp; Peak Release Windows
          </h2>
          {calendar?.dna_summary && <span className="text-[11px] text-slate-400">{calendar.dna_summary}</span>}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="rounded-lg border border-indigo-500/35 bg-studio-bg p-3.5 space-y-2">
            <div className="font-mono uppercase text-[11px] text-indigo-300">
              Scheduled Drops ({calendar?.scheduled?.length || 0})
            </div>
            {(calendar?.scheduled || []).length === 0 ? (
              <p className="text-slate-500">No upcoming scheduled Shorts.</p>
            ) : (
              (calendar?.scheduled || []).map((item: any) => (
                <div key={item.id} className="rounded border border-studio-border bg-studio-surface p-2 space-y-0.5">
                  <div className="font-medium text-white truncate">{item.title}</div>
                  <div className="font-mono text-[10px] text-indigo-300">
                    {new Date(item.scheduled_publish_at).toLocaleString()}
                  </div>
                </div>
              ))
            )}
          </div>
          <div className="rounded-lg border border-amber-500/35 bg-studio-bg p-3.5 space-y-2">
            <div className="font-mono uppercase text-[11px] text-amber-300">
              Ready Private Uploads ({calendar?.private_ready?.length || 0})
            </div>
            {(calendar?.private_ready || []).length === 0 ? (
              <p className="text-slate-500">No private uploads waiting for release slot.</p>
            ) : (
              (calendar?.private_ready || []).map((item: any) => (
                <div key={item.id} className="rounded border border-studio-border bg-studio-surface p-2 space-y-0.5">
                  <div className="font-medium text-white truncate">{item.title}</div>
                  <div className="font-mono text-[10px] text-slate-400">
                    Processing: {item.processing_status} • Assign slot in Review Queue
                  </div>
                </div>
              ))
            )}
          </div>
          <div className="rounded-lg border border-emerald-500/35 bg-studio-bg p-3.5 space-y-2">
            <div className="font-mono uppercase text-[11px] text-emerald-300">
              AI Peak Drop Recommendations
            </div>
            {(calendar?.recommended_peak_slots || []).slice(0, 3).map((slot: any, idx: number) => (
              <div key={idx} className="rounded border border-studio-border bg-studio-surface p-2 space-y-0.5">
                <div className="flex items-center justify-between font-mono text-[11px]">
                  <span className="text-white">{slot.label}</span>
                  <span className="text-emerald-300">Score {slot.score}</span>
                </div>
                <div className="text-[10px] text-slate-400 line-clamp-2">{slot.reason}</div>
              </div>
            ))}
          </div>
        </div>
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
