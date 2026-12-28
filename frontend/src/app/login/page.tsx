"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Clapperboard, KeyRound, Lock, Mail, ShieldCheck } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";
import { Button } from "@/components/ui/Button";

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
    <div className="min-h-screen bg-studio-bg flex items-center justify-center p-5">
      <div className="studio-card w-full max-w-md p-7 space-y-5">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-[10px] bg-studio-accent text-[#0D0E13] flex items-center justify-center shrink-0">
            <Clapperboard className="h-5 w-5 stroke-[2.2]" />
          </div>
          <div>
            <h1 className="text-[18px] font-semibold text-studio-text leading-tight">YTBAT Studio</h1>
            <p className="text-[12px] text-studio-muted">Editorial Control Room · Single-Owner Access</p>
          </div>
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
          <div className="rounded-[8px] border border-[#65D9AF]/30 bg-[#65D9AF]/10 p-3 text-[12px] text-studio-emerald">
            {infoMsg}
          </div>
        )}
        {error && (
          <div className="rounded-[8px] border border-[#F17E8F]/30 bg-[#F17E8F]/10 p-3 text-[12px] text-studio-danger">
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
            <div className="flex items-start gap-2 text-[12px] text-studio-amber bg-[#F0BD70]/10 border border-[#F0BD70]/25 rounded-[8px] p-3">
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
      </div>
    </div>
  );
}
