"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Clapperboard, Lock, ShieldCheck } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const supabase = getSupabaseClient();

  const handleSupabaseLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!supabase) {
      setError("Supabase URL/Anon Key are not configured in .env. Configure Supabase Auth or enable DEV_AUTH_BYPASS in local development.");
      return;
    }
    setLoading(true);
    const { error: authErr } = await supabase.auth.signInWithPassword({ email, password });
    setLoading(false);
    if (authErr) {
      setError(authErr.message);
      return;
    }
    router.push("/");
  };

  const handleContinueLocalDev = () => {
    router.push("/");
  };

  return (
    <div className="min-h-screen bg-studio-bg flex items-center justify-center p-6">
      <div className="w-full max-w-md rounded-2xl border border-studio-border bg-studio-surface p-8 space-y-6 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-studio-accent/15 border border-studio-accent/40 flex items-center justify-center text-studio-accent">
            <Clapperboard className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-white">YouTube Automation Studio</h1>
            <p className="text-xs text-slate-400">Single-Owner Supervised Shorts Control Centre</p>
          </div>
        </div>

        <form onSubmit={handleSupabaseLogin} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Owner Email</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              placeholder="owner@channel.com"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3.5 py-2.5 text-sm text-white focus:border-studio-accent focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              placeholder="••••••••"
              className="w-full rounded-lg border border-studio-border bg-studio-bg px-3.5 py-2.5 text-sm text-white focus:border-studio-accent focus:outline-none"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-studio-accent hover:bg-violet-500 py-2.5 text-sm font-medium text-white transition-colors disabled:opacity-50"
          >
            <Lock className="h-4 w-4" />
            {loading ? "Signing in..." : "Sign in with Supabase Auth"}
          </button>
        </form>

        {!supabase && (
          <div className="border-t border-studio-border pt-4 space-y-3">
            <div className="flex items-start gap-2 text-xs text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg p-3">
              <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                Supabase env keys are not set yet. If running locally with{" "}
                <code className="font-mono">DEV_AUTH_BYPASS=true</code>, you can enter the local studio.
              </span>
            </div>
            <button
              type="button"
              onClick={handleContinueLocalDev}
              className="w-full rounded-lg border border-studio-border bg-studio-elevated hover:border-slate-500 py-2 text-xs font-medium text-slate-200"
            >
              Enter Local Development Studio
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
