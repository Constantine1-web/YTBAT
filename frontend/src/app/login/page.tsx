"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Box, Clapperboard, Film, KeyRound, Lock, Mail, ShieldCheck, Volume2 } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import { Button } from "@/components/ui/Button";

type LoginMode = "password" | "magic_link" | "reset_request" | "set_new_password";

const STUDIO_PILLARS = [
  {
    step: "01",
    icon: Box,
    title: "Original Animated Scenes",
    desc: "Script-driven 3-layer animated scenes matching your niche style (Vox, Kurzgesagt, documentary & more).",
  },
  {
    step: "02",
    icon: Film,
    title: "Automated 9:16 Animation",
    desc: "FFmpeg motion sweeps, transitions, and word-synced safe-zone captions.",
  },
  {
    step: "03",
    icon: Volume2,
    title: "Narration & Procedural SFX",
    desc: "Expressive neural voices, sidechain music ducking, and crisp cut SFX.",
  },
  {
    step: "04",
    icon: ShieldCheck,
    title: "Supervised YouTube Gate",
    desc: "Private upload checks first — nothing publishes publicly without you.",
  },
];

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<LoginMode>("password");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const supabase = getSupabaseClient();

  useEffect(() => {
    if (!supabase) return;

    const { data: listener } = supabase.auth.onAuthStateChange((event) => {
      if (event === "PASSWORD_RECOVERY") {
        setMode("set_new_password");
        setInfoMsg("Recovery verified. Choose your new studio password below.");
        setError(null);
      } else if (event === "SIGNED_IN") {
        const hash = typeof window !== "undefined" ? window.location.hash : "";
        const qs = typeof window !== "undefined" ? window.location.search : "";
        if (!hash.includes("type=recovery") && !qs.includes("mode=reset")) {
          router.push("/");
        }
      }
    });

    supabase.auth.getSession().then(({ data }) => {
      const hash = typeof window !== "undefined" ? window.location.hash : "";
      const qs = typeof window !== "undefined" ? window.location.search : "";
      if (hash.includes("type=recovery") || qs.includes("mode=reset")) {
        setMode("set_new_password");
      } else if (data.session) {
        router.push("/");
      }
    });

    return () => {
      listener.subscription.unsubscribe();
    };
  }, [supabase, router]);

  const handlePasswordSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    if (!supabase) {
      setError("Supabase URL/Anon Key are not configured.");
      return;
    }
    setLoading(true);
    const { error: authErr } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    setLoading(false);
    if (authErr) {
      setError(authErr.message);
      return;
    }
    router.push("/");
  };

  const handleMagicLink = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    if (!supabase) return;
    setLoading(true);
    const origin = typeof window !== "undefined" ? window.location.origin : "";
    const { error: otpErr } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: `${origin}/login` },
    });
    setLoading(false);
    if (otpErr) {
      setError(otpErr.message);
      return;
    }
    setInfoMsg(`One-click sign-in link sent to ${email.trim()}. Check your inbox.`);
  };

  const handleResetRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    if (!supabase) return;
    setLoading(true);
    const origin = typeof window !== "undefined" ? window.location.origin : "";
    const { error: resetErr } = await supabase.auth.resetPasswordForEmail(email.trim(), {
      redirectTo: `${origin}/login?mode=reset`,
    });
    setLoading(false);
    if (resetErr) {
      setError(resetErr.message);
      return;
    }
    setInfoMsg(`Password reset email sent to ${email.trim()}.`);
  };

  const handleUpdatePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    if (!supabase) return;
    setLoading(true);
    const { error: updErr } = await supabase.auth.updateUser({ password: newPassword });
    setLoading(false);
    if (updErr) {
      setError(updErr.message);
      return;
    }
    setInfoMsg("Password updated. Entering YTBAT Studio...");
    setTimeout(() => router.push("/"), 600);
  };

  return (
    <div className="min-h-screen bg-studio-bg flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Left Studio Architectural Showcase */}
        <section className="lg:col-span-7 studio-card p-6 sm:p-8 flex flex-col justify-between gap-6 border-studio-borderStrong">
          <div className="space-y-4">
            <div className="inline-flex items-center gap-2 rounded-full border border-studio-accent/35 bg-studio-accent/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.1em] text-studio-accent">
              <Clapperboard className="h-3.5 w-3.5" />
              <span>YTBAT // AI Video Production Studio</span>
            </div>
            <h1 className="text-[28px] sm:text-[34px] font-display font-bold tracking-tight text-studio-text leading-[1.12]">
              Turn ideas into animated YouTube videos automatically.
            </h1>
            <p className="text-[14px] text-studio-muted leading-relaxed max-w-xl">
              Built for solo creators: research verified facts, generate original style-matched motion graphics with Kokoro-82M neural narration, captions and SFX, and publish safely through a two-stage YouTube gate.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {STUDIO_PILLARS.map((p) => {
              const Icon = p.icon;
              return (
                <div key={p.step} className="studio-subcard p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <Icon className="h-4 w-4 text-studio-accent" />
                    <span className="text-[10px] font-mono text-studio-subtle">{p.step}</span>
                  </div>
                  <div className="text-[13px] font-semibold text-studio-text">{p.title}</div>
                  <p className="text-[11px] text-studio-muted leading-relaxed">{p.desc}</p>
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[11px] text-studio-subtle pt-2 border-t border-studio-border">
            <span className="inline-flex items-center gap-1.5 text-studio-emerald font-medium">
              <span className="h-1.5 w-1.5 rounded-full bg-studio-emerald" />
              $0 Free Mode Supported
            </span>
            <span>·</span>
            <span>Single-Owner Protected</span>
            <span>·</span>
            <span>1080 × 1920 @ 30 FPS</span>
          </div>
        </section>

        {/* Right Sign-In Panel */}
        <section className="lg:col-span-5 studio-card p-6 sm:p-8 flex flex-col justify-center space-y-5 border-studio-borderStrong">
          <div>
            <h2 className="text-[20px] font-display font-bold text-studio-text">Owner Sign In</h2>
            <p className="text-[12px] text-studio-muted mt-1">
              Enter your studio credentials to manage your channel.
            </p>
          </div>

          {supabase && mode !== "set_new_password" && (
            <div className="grid grid-cols-3 gap-1 rounded-[8px] border border-studio-border bg-studio-panel2 p-1 text-[11px] font-medium">
              {(
                [
                  { id: "password", label: "Password" },
                  { id: "magic_link", label: "Email link" },
                  { id: "reset_request", label: "Reset pass" },
                ] as const
              ).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setMode(t.id);
                    setError(null);
                    setInfoMsg(null);
                  }}
                  className={`rounded-[6px] py-1.5 transition-colors ${
                    mode === t.id ? "bg-studio-elevated text-studio-text" : "text-studio-muted hover:text-studio-text"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          )}

          {infoMsg && (
            <div className="rounded-[8px] border border-[#2CE5A0]/30 bg-[#2CE5A0]/10 p-3 text-[12px] text-studio-emerald">
              {infoMsg}
            </div>
          )}
          {error && (
            <div className="rounded-[8px] border border-[#F45B69]/30 bg-[#F45B69]/10 p-3 text-[12px] text-studio-danger">
              {error}
            </div>
          )}

          {mode === "password" && (
            <form onSubmit={handlePasswordSignIn} className="space-y-4">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Owner email</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  placeholder="you@example.com"
                  className="studio-input"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  placeholder="••••••••"
                  className="studio-input"
                />
              </div>
              <Button type="submit" variant="primary" loading={loading} icon={<Lock className="h-4 w-4" />} className="w-full">
                Sign in to Studio
              </Button>
            </form>
          )}

          {mode === "magic_link" && (
            <form onSubmit={handleMagicLink} className="space-y-4">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Owner email</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  placeholder="you@example.com"
                  className="studio-input"
                />
              </div>
              <Button type="submit" variant="primary" loading={loading} icon={<Mail className="h-4 w-4" />} className="w-full">
                Send Sign-In Link
              </Button>
            </form>
          )}

          {mode === "reset_request" && (
            <form onSubmit={handleResetRequest} className="space-y-4">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">Owner email</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  placeholder="you@example.com"
                  className="studio-input"
                />
              </div>
              <Button type="submit" variant="primary" loading={loading} icon={<KeyRound className="h-4 w-4" />} className="w-full">
                Send Password Reset Email
              </Button>
            </form>
          )}

          {mode === "set_new_password" && (
            <form onSubmit={handleUpdatePassword} className="space-y-4">
              <div>
                <label className="block text-[11px] font-medium text-studio-subtle mb-1">New password</label>
                <input
                  type="password"
                  minLength={6}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                  placeholder="At least 6 characters"
                  className="studio-input"
                />
              </div>
              <Button type="submit" variant="primary" loading={loading} icon={<KeyRound className="h-4 w-4" />} className="w-full">
                Save New Password
              </Button>
            </form>
          )}

          {!supabase && (
            <div className="border-t border-studio-border pt-4 space-y-3">
              <div className="flex items-start gap-2 text-[12px] text-studio-amber bg-[#F7B955]/10 border border-[#F7B955]/25 rounded-[8px] p-3">
                <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Supabase env keys are not set. If running with <code className="font-mono">DEV_AUTH_BYPASS=true</code>, enter locally.
                </span>
              </div>
              <Button onClick={() => router.push("/")} className="w-full">
                Enter Local Studio
              </Button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
