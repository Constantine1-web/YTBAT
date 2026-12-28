"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Clapperboard, KeyRound, Lock, Mail, ShieldCheck } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";

type LoginMode = "password" | "magic_link" | "reset_request" | "set_new_password";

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
      setError("Supabase URL/Anon Key are not configured in .env.");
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
    setInfoMsg(`One-click sign-in link sent to ${email.trim()}. Check your inbox and spam folder.`);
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
    setInfoMsg(`Password reset email sent to ${email.trim()}. Open the link in your email to set a new password.`);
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
    setTimeout(() => router.push("/"), 700);
  };

  return (
    <div className="min-h-screen bg-studio-bg flex items-center justify-center p-5">
      <div className="studio-card w-full max-w-md p-7 space-y-5">
        <div className="flex items-center gap-3.5">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-[#6C4FF0] to-[#8A6CFF] flex items-center justify-center text-white shadow-[0_8px_20px_rgba(108,79,240,0.35)] shrink-0">
            <Clapperboard className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-[18px] font-semibold text-studio-text">YTBAT Studio</h1>
            <p className="text-[12px] text-studio-muted">Single-Owner Supervised Shorts Control Centre</p>
          </div>
        </div>

        {supabase && mode !== "set_new_password" && (
          <div className="grid grid-cols-3 gap-1 rounded-[12px] border border-studio-border bg-studio-panel2 p-1 text-[11px] font-medium">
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
                className={`rounded-[9px] py-1.5 transition-colors ${
                  mode === t.id ? "bg-[#211B3A] text-white" : "text-studio-muted hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}

        {infoMsg && (
          <div className="rounded-[10px] border border-[#264C3F] bg-[#142B24] p-3 text-[12px] text-[#83EDC3]">
            {infoMsg}
          </div>
        )}
        {error && (
          <div className="rounded-[10px] border border-[#522432] bg-[#2F171F]/90 p-3 text-[12px] text-[#FF9AA8]">
            {error}
          </div>
        )}

        {mode === "password" && (
          <form onSubmit={handlePasswordSignIn} className="space-y-4">
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1.5">Owner email</label>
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
              <label className="block text-[11px] font-medium text-studio-subtle mb-1.5">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                placeholder="••••••••"
                className="studio-input"
              />
            </div>

            <button type="submit" disabled={loading} className="studio-btn-primary w-full py-2.5 text-[13px]">
              <Lock className="h-4 w-4" />
              <span>{loading ? "Signing in..." : "Sign in to Studio"}</span>
            </button>
          </form>
        )}

        {mode === "magic_link" && (
          <form onSubmit={handleMagicLink} className="space-y-4">
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1.5">Owner email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="you@example.com"
                className="studio-input"
              />
            </div>
            <p className="text-[11px] text-studio-muted">
              Sign in without typing your password by clicking the secure Supabase link emailed to your owner address.
            </p>
            <button type="submit" disabled={loading} className="studio-btn-primary w-full py-2.5 text-[13px]">
              <Mail className="h-4 w-4" />
              <span>{loading ? "Sending link..." : "Send sign-in email link"}</span>
            </button>
          </form>
        )}

        {mode === "reset_request" && (
          <form onSubmit={handleResetRequest} className="space-y-4">
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1.5">Owner email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="you@example.com"
                className="studio-input"
              />
            </div>
            <p className="text-[11px] text-studio-muted">
              We&apos;ll send a Supabase recovery link so you can choose a new password for your owner account.
            </p>
            <button type="submit" disabled={loading} className="studio-btn-primary w-full py-2.5 text-[13px]">
              <KeyRound className="h-4 w-4" />
              <span>{loading ? "Sending reset email..." : "Send password reset email"}</span>
            </button>
          </form>
        )}

        {mode === "set_new_password" && (
          <form onSubmit={handleUpdatePassword} className="space-y-4">
            <div>
              <label className="block text-[11px] font-medium text-studio-subtle mb-1.5">New password</label>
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
            <button type="submit" disabled={loading} className="studio-btn-primary w-full py-2.5 text-[13px]">
              <KeyRound className="h-4 w-4" />
              <span>{loading ? "Updating password..." : "Save new password & enter Studio"}</span>
            </button>
          </form>
        )}

        {!supabase && (
          <div className="border-t border-studio-border pt-4 space-y-3">
            <div className="flex items-start gap-2 text-[12px] text-[#F2CA77] bg-[#2C2416]/70 border border-[#4B3C1F] rounded-lg p-3">
              <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                Supabase env keys are not set yet. If running locally with <code className="font-mono">DEV_AUTH_BYPASS=true</code>, you can enter locally.
              </span>
            </div>
            <button type="button" onClick={() => router.push("/")} className="studio-btn w-full">
              Enter Local Development Studio
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
