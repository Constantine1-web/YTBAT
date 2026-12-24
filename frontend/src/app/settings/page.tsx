"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Music, Save, ShieldCheck, Upload } from "lucide-react";
import { apiRequest } from "@/lib/api";

export default function SettingsPage() {
  const [budget, setBudget] = useState<Record<string, any> | null>(null);
  const [pricing, setPricing] = useState<Array<Record<string, any>>>([]);
  const [music, setMusic] = useState<Array<Record<string, any>>>([]);
  const [musicFile, setMusicFile] = useState<File | null>(null);
  const [musicSourceType, setMusicSourceType] = useState("youtube_audio_library");
  const [musicLicenseName, setMusicLicenseName] = useState("YouTube Audio Library License");
  const [musicLicensor, setMusicLicensor] = useState("");
  const [onlineQuery, setOnlineQuery] = useState("dark ambient");
  const [onlineResults, setOnlineResults] = useState<Array<Record<string, any>>>([]);
  const [searchingMusic, setSearchingMusic] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = () => {
    apiRequest<Record<string, any>>("/api/v1/billing/budget").then(setBudget).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/billing/pricing").then(setPricing).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library").then(setMusic).catch(() => null);
  };

  useEffect(() => {
    load();
  }, []);

  const handleSaveBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!budget) return;
    setErrorMsg(null);
    const updated = await apiRequest<Record<string, any>>("/api/v1/billing/budget", {
      method: "PUT",
      body: JSON.stringify(budget),
    });
    setBudget(updated);
    setSavedMsg("Budget and provider safety settings updated.");
  };

  const handleUploadMusic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!musicFile) return;
    setErrorMsg(null);
    setSavedMsg(null);
    const fd = new FormData();
    fd.append("file", musicFile);
    fd.append("source_type", musicSourceType);
    fd.append("license_name", musicLicenseName);
    fd.append("licensor_name", musicLicensor);
    fd.append("commercial_use_allowed", "true");
    try {
      await apiRequest("/api/v1/assets/music-library", { method: "POST", body: fd });
      setMusicFile(null);
      setSavedMsg("Licensed music track added to library.");
      load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to upload music track.");
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Studio Settings & Billing Safeguards</h1>
          <p className="text-sm text-slate-400">
            Configure spending caps, explicit paid-API toggles, provider pricing, and licensed music assets.
          </p>
        </div>
        <Link
          href="/onboarding"
          className="px-4 py-2 rounded-lg border border-studio-border bg-studio-surface text-xs text-white"
        >
          Edit Channel Identity
        </Link>
      </div>

      {savedMsg && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
          {savedMsg}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
          {errorMsg}
        </div>
      )}

      <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-200 space-y-1">
        <div className="font-semibold uppercase tracking-wider text-emerald-300">
          $0 Zero-Billing Mode Supported
        </div>
        <p className="text-slate-300">
          Keep paid toggles unchecked below to run completely free with <strong>Edge Neural TTS</strong> (no card),
          <strong> Openverse/Pexels/Pixabay + FFmpeg Motion Cards</strong> (no card), and{" "}
          <strong>Google AI Studio Free Tier / Groq</strong> (configured in <code className="font-mono">.env</code>).
        </p>
      </div>

      {budget && (
        <form onSubmit={handleSaveBudget} className="rounded-xl border border-studio-border bg-studio-surface p-6 space-y-5">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            Cost Limits & Paid Integration Controls
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Monthly Budget (USD)</label>
              <input
                type="number"
                step="0.5"
                value={budget.monthly_budget_usd}
                onChange={(e) => setBudget({ ...budget, monthly_budget_usd: Number(e.target.value) })}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max Per-Video Cost (USD)</label>
              <input
                type="number"
                step="0.25"
                value={budget.max_cost_per_video_usd}
                onChange={(e) => setBudget({ ...budget, max_cost_per_video_usd: Number(e.target.value) })}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max Video Seconds / Prod</label>
              <input
                type="number"
                value={budget.max_generated_video_seconds}
                onChange={(e) => setBudget({ ...budget, max_generated_video_seconds: Number(e.target.value) })}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Gemini Dev Credits ($)</label>
              <input
                type="number"
                step="0.5"
                value={budget.gemini_developer_credits_balance_usd}
                onChange={(e) =>
                  setBudget({ ...budget, gemini_developer_credits_balance_usd: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-studio-border text-sm">
            <label className="flex items-center gap-2 text-slate-200">
              <input
                type="checkbox"
                checked={budget.allow_paid_api_calls}
                onChange={(e) => setBudget({ ...budget, allow_paid_api_calls: e.target.checked })}
              />
              Allow paid API calls (must be enabled explicitly)
            </label>
            <label className="flex items-center gap-2 text-slate-200">
              <input
                type="checkbox"
                checked={budget.video_generation_enabled}
                onChange={(e) => setBudget({ ...budget, video_generation_enabled: e.target.checked })}
              />
              Enable Google Video Generation API
            </label>
            <label className="flex items-center gap-2 text-slate-200">
              <input
                type="checkbox"
                checked={budget.image_generation_enabled}
                onChange={(e) => setBudget({ ...budget, image_generation_enabled: e.target.checked })}
              />
              Enable Gemini Image Generation API
            </label>
            <label className="flex items-center gap-2 text-slate-200">
              <input
                type="checkbox"
                checked={budget.tts_enabled}
                onChange={(e) => setBudget({ ...budget, tts_enabled: e.target.checked })}
              />
              Enable Google Cloud Text-to-Speech
            </label>
          </div>

          <button
            type="submit"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-studio-accent hover:bg-red-500 text-xs font-medium text-white"
          >
            <Save className="h-4 w-4" />
            Save Safeguards
          </button>
        </form>
      )}

      {/* Configurable Provider Pricing */}
      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Provider Pricing Registry</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="text-slate-400 border-b border-studio-border">
              <tr>
                <th className="py-2 pr-4">Provider</th>
                <th className="py-2 pr-4">Model</th>
                <th className="py-2 pr-4">Operation</th>
                <th className="py-2 pr-4">Unit Price (USD)</th>
                <th className="py-2 pr-4">Free / Month</th>
                <th className="py-2 pr-4">Verified</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border">
              {pricing.map((p) => (
                <tr key={p.id}>
                  <td className="py-2 pr-4 text-white">{p.provider}</td>
                  <td className="py-2 pr-4 text-sky-300">{p.model}</td>
                  <td className="py-2 pr-4 text-slate-300">{p.operation_type}</td>
                  <td className="py-2 pr-4 text-slate-200">${Number(p.unit_price_usd).toFixed(6)} / {p.unit_type}</td>
                  <td className="py-2 pr-4 text-emerald-300">{p.free_monthly_units}</td>
                  <td className="py-2 pr-4 text-slate-400">{new Date(p.last_verified_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Licensed Music Library & Upload */}
      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white uppercase tracking-wider flex items-center gap-2">
          <Music className="h-4 w-4 text-sky-400" />
          Curated Music Library (Rights-Verified)
        </h2>

        {/* Online Royalty-Free Music Auto-Fetch (Openverse CC0 / CC-BY) */}
        <div className="bg-studio-bg border border-studio-border rounded-lg p-4 space-y-3">
          <div className="text-xs font-semibold text-white uppercase">
            Auto-Fetch Online Royalty-Free Music (Openverse CC0 / CC-BY)
          </div>
          <p className="text-[11px] text-slate-400">
            Searches commercial-use CC0 / CC-BY audio only (blocks NC/ND tracks). Attribution is automatically saved and appended when required.
          </p>
          <div className="flex flex-wrap gap-2">
            <input
              value={onlineQuery}
              onChange={(e) => setOnlineQuery(e.target.value)}
              placeholder="Mood or style (e.g. dark ambient suspense)"
              className="flex-1 min-w-[220px] rounded border border-studio-border bg-studio-surface px-3 py-1.5 text-xs text-white"
            />
            <button
              type="button"
              disabled={searchingMusic}
              onClick={async () => {
                setErrorMsg(null);
                setSearchingMusic(true);
                try {
                  const res = await apiRequest<Array<Record<string, any>>>(
                    `/api/v1/assets/music-library/search-online?q=${encodeURIComponent(onlineQuery)}&limit=6`
                  );
                  setOnlineResults(res);
                } catch (err) {
                  setErrorMsg(err instanceof Error ? err.message : "Online music search failed.");
                } finally {
                  setSearchingMusic(false);
                }
              }}
              className="px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white"
            >
              {searchingMusic ? "Searching..." : "Search Free Tracks"}
            </button>
          </div>
          {onlineResults.length > 0 && (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {onlineResults.map((track) => (
                <div
                  key={track.id}
                  className="flex flex-wrap items-center justify-between gap-2 text-xs bg-studio-surface border border-studio-border rounded px-3 py-2"
                >
                  <div className="space-y-0.5">
                    <div className="text-white font-medium">{track.title}</div>
                    <div className="text-[11px] font-mono text-slate-400">
                      {track.creator} • {String(track.license).toUpperCase()} {track.license_version} • Content-ID Risk:{" "}
                      <span className={track.safety?.content_id_risk === "low" ? "text-emerald-300" : "text-amber-300"}>
                        {track.safety?.content_id_risk || "low"}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      setErrorMsg(null);
                      try {
                        await apiRequest("/api/v1/assets/music-library/fetch-online", {
                          method: "POST",
                          body: JSON.stringify(track),
                        });
                        setSavedMsg(`Downloaded "${track.title}" with verified license record.`);
                        load();
                      } catch (err) {
                        setErrorMsg(err instanceof Error ? err.message : "Download failed.");
                      }
                    }}
                    className="px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-xs text-white"
                  >
                    Download & Use
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <form onSubmit={handleUploadMusic} className="grid grid-cols-1 md:grid-cols-4 gap-3 bg-studio-bg border border-studio-border rounded-lg p-4">
          <input
            type="file"
            accept="audio/*"
            required
            onChange={(e) => setMusicFile(e.target.files?.[0] || null)}
            className="text-xs text-slate-300"
          />
          <select
            value={musicSourceType}
            onChange={(e) => setMusicSourceType(e.target.value)}
            className="rounded border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
          >
            <option value="youtube_audio_library">YouTube Audio Library</option>
            <option value="channel_owned">Channel Owned</option>
            <option value="explicitly_licensed">Explicitly Licensed</option>
            <option value="public_domain">Public Domain</option>
          </select>
          <input
            required
            value={musicLicenseName}
            onChange={(e) => setMusicLicenseName(e.target.value)}
            placeholder="License Name"
            className="rounded border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
          />
          <div className="flex gap-2">
            <input
              value={musicLicensor}
              onChange={(e) => setMusicLicensor(e.target.value)}
              placeholder="Licensor / Artist"
              className="flex-1 rounded border border-studio-border bg-studio-surface px-2.5 py-1.5 text-xs text-white"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
            >
              <Upload className="h-3.5 w-3.5" />
              Add
            </button>
          </div>
        </form>

        {music.length === 0 ? (
          <p className="text-xs text-slate-500">No licensed music tracks uploaded yet.</p>
        ) : (
          <div className="space-y-2">
            {music.map((m) => (
              <div key={m.id} className="text-xs font-mono flex justify-between bg-studio-bg border border-studio-border rounded px-3 py-2">
                <span>{m.storage_key}</span>
                <span className="text-emerald-300">{m.source_type} • {m.license_name}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
