"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Cpu, Music, RefreshCw, Save, ShieldCheck, Upload } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { AuthorizedAudio } from "@/components/media/AuthorizedMedia";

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
  const [llmPool, setLlmPool] = useState<Record<string, any> | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = () => {
    apiRequest<Record<string, any>>("/api/v1/billing/budget").then(setBudget).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/billing/pricing").then(setPricing).catch(() => null);
    apiRequest<Array<Record<string, any>>>("/api/v1/assets/music-library").then(setMusic).catch(() => null);
    apiRequest<Record<string, any>>("/api/v1/billing/llm-pool").then(setLlmPool).catch(() => null);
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
          <strong>Google AI Studio Free Tier / Gemma / Groq</strong> (configured in <code className="font-mono">.env</code>).
        </p>
      </div>

      {/* Zero-Cost LLM Model Pool & Multi-Provider Failover Status */}
      {llmPool && (
        <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white uppercase tracking-wider flex items-center gap-2">
                <Cpu className="h-4 w-4 text-violet-400" />
                Free AI Model Pool & Failover Headroom ($0)
              </h2>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Automatically rotates across Gemini & Gemma free-tier models with cooldown caching and optional Groq/Ollama failover.
              </p>
            </div>
            <button
              type="button"
              onClick={async () => {
                setErrorMsg(null);
                try {
                  const res = await apiRequest<{ pool: Record<string, any> }>("/api/v1/billing/llm-pool/reset-cooldowns", {
                    method: "POST",
                  });
                  setLlmPool(res.pool);
                  setSavedMsg("Reset all LLM model cooldown timers.");
                } catch (err) {
                  setErrorMsg(err instanceof Error ? err.message : "Failed to reset cooldowns.");
                }
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-studio-border bg-studio-elevated hover:border-violet-400 text-xs text-slate-200"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Reset Cooldowns
            </button>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px] font-mono">
            <span className="px-2.5 py-1 rounded bg-studio-bg border border-studio-border text-slate-300">
              Primary: <strong className="text-white">{llmPool.primary_provider}</strong>
            </span>
            <span className="px-2.5 py-1 rounded bg-studio-bg border border-studio-border text-emerald-300">
              Ready Models: {llmPool.available_gemini_count}/{llmPool.gemini_models?.length || 0}
            </span>
            <span
              className={`px-2.5 py-1 rounded border ${
                llmPool.secondary_openai_compat_configured
                  ? "bg-emerald-500/10 border-emerald-500/35 text-emerald-300"
                  : "bg-studio-bg border-studio-border text-slate-400"
              }`}
            >
              Secondary Failover (Groq/Ollama): {llmPool.secondary_openai_compat_configured ? "ACTIVE" : "Optional (set OPENAI_COMPAT_API_KEY)"}
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {(llmPool.gemini_models || []).map((m: any) => (
              <div
                key={m.model}
                className="rounded-lg border border-studio-border bg-studio-bg px-2.5 py-2 flex items-center justify-between gap-2 text-[11px] font-mono"
              >
                <span className="text-slate-200 truncate" title={m.model}>
                  {m.model}
                </span>
                <span
                  className={`shrink-0 px-1.5 py-0.5 rounded text-[10px] ${
                    m.status === "available"
                      ? "bg-emerald-500/20 text-emerald-300"
                      : "bg-amber-500/20 text-amber-300"
                  }`}
                >
                  {m.status === "available" ? "READY" : `${m.cooldown_sec_remaining}s`}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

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

          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max Regens / Scene</label>
              <input
                type="number"
                min={0}
                max={10}
                value={budget.max_regens_per_scene ?? 2}
                onChange={(e) => setBudget({ ...budget, max_regens_per_scene: Number(e.target.value) })}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max Image Attempts / Prod</label>
              <input
                type="number"
                min={1}
                max={40}
                value={budget.max_image_attempts_per_production ?? 10}
                onChange={(e) => setBudget({ ...budget, max_image_attempts_per_production: Number(e.target.value) })}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max Narration Cost (USD)</label>
              <input
                type="number"
                step="0.05"
                value={budget.max_narration_cost_usd ?? 0.5}
                onChange={(e) => setBudget({ ...budget, max_narration_cost_usd: Number(e.target.value) })}
                className="w-full rounded-lg border border-studio-border bg-studio-bg px-3 py-2 text-sm text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Flow Consumer Credits (Ref)</label>
              <input
                type="number"
                value={budget.flow_consumer_credits_balance ?? 0}
                onChange={(e) => setBudget({ ...budget, flow_consumer_credits_balance: Number(e.target.value) })}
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
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-medium text-white"
          >
            <Save className="h-4 w-4" />
            Save Safeguards
          </button>
        </form>
      )}

      {/* Configurable Provider Pricing (Editable) */}
      <div className="rounded-xl border border-studio-border bg-studio-surface p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wider">Provider Pricing Registry</h2>
          <span className="text-[11px] text-slate-400">Edit unit rates or free monthly allowances inline & click Save</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="text-slate-400 border-b border-studio-border">
              <tr>
                <th className="py-2 pr-3">Provider</th>
                <th className="py-2 pr-3">Model</th>
                <th className="py-2 pr-3">Operation</th>
                <th className="py-2 pr-3">Unit Price (USD)</th>
                <th className="py-2 pr-3">Free / Month</th>
                <th className="py-2 pr-3">Verified</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border">
              {pricing.map((p, idx) => (
                <tr key={p.id}>
                  <td className="py-2 pr-3 text-white">{p.provider}</td>
                  <td className="py-2 pr-3 text-sky-300">{p.model}</td>
                  <td className="py-2 pr-3 text-slate-300">{p.operation_type}</td>
                  <td className="py-2 pr-3">
                    <div className="flex items-center gap-1">
                      <input
                        type="number"
                        step="0.000001"
                        value={p.unit_price_usd}
                        onChange={(e) => {
                          const next = [...pricing];
                          next[idx] = { ...p, unit_price_usd: Number(e.target.value) };
                          setPricing(next);
                        }}
                        className="w-28 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs text-white"
                      />
                      <span className="text-slate-500">/{p.unit_type}</span>
                    </div>
                  </td>
                  <td className="py-2 pr-3">
                    <input
                      type="number"
                      step="1"
                      value={p.free_monthly_units}
                      onChange={(e) => {
                        const next = [...pricing];
                        next[idx] = { ...p, free_monthly_units: Number(e.target.value) };
                        setPricing(next);
                      }}
                      className="w-24 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs text-emerald-300"
                    />
                  </td>
                  <td className="py-2 pr-3 text-slate-400">{new Date(p.last_verified_at).toLocaleDateString()}</td>
                  <td className="py-2">
                    <button
                      type="button"
                      onClick={async () => {
                        setErrorMsg(null);
                        try {
                          await apiRequest("/api/v1/billing/pricing", {
                            method: "PUT",
                            body: JSON.stringify({
                              provider: p.provider,
                              model: p.model,
                              operation_type: p.operation_type,
                              unit_type: p.unit_type,
                              unit_price_usd: Number(p.unit_price_usd),
                              free_monthly_units: Number(p.free_monthly_units),
                              is_estimated: Boolean(p.is_estimated),
                              source_url: p.source_url,
                              notes: p.notes,
                            }),
                          });
                          setSavedMsg(`Updated pricing for ${p.provider}/${p.model}.`);
                          load();
                        } catch (err) {
                          setErrorMsg(err instanceof Error ? err.message : "Failed to save pricing.");
                        }
                      }}
                      className="px-2.5 py-1 rounded bg-studio-elevated border border-studio-border hover:border-slate-500 text-xs text-white font-sans"
                    >
                      Save
                    </button>
                  </td>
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
              <div key={m.id} className="text-xs bg-studio-bg border border-studio-border rounded p-3 space-y-2">
                <div className="font-mono flex flex-wrap justify-between gap-2">
                  <span className="text-slate-200">{m.storage_key}</span>
                  <span className="text-emerald-300">{m.source_type} • {m.license_name}</span>
                </div>
                <AuthorizedAudio assetId={m.id} className="w-full h-8" />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
