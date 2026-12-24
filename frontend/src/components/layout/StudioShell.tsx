"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  CheckSquare,
  Clapperboard,
  Film,
  Lightbulb,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import type { ChannelProfile, HealthResponse, OverviewStats } from "@/lib/types";

interface RailLink {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badgeKey?: "awaiting_approval";
}

const PRIMARY_RAIL_LINKS: RailLink[] = [
  { href: "/", label: "Autopilot", icon: Sparkles },
  { href: "/studio", label: "Studio", icon: Clapperboard },
  { href: "/planner", label: "Planner", icon: Lightbulb },
  { href: "/library", label: "Media", icon: Film },
  { href: "/review", label: "Review", icon: CheckSquare, badgeKey: "awaiting_approval" },
  { href: "/publishing", label: "Publish", icon: UploadCloud },
  { href: "/analytics", label: "Insights", icon: BarChart3 },
];

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (pathname === "/login") return;
    setMobileOpen(false);
    apiRequest<HealthResponse>("/api/v1/health").then(setHealth).catch(() => setHealth(null));
    apiRequest<OverviewStats>("/api/v1/overview").then(setOverview).catch(() => setOverview(null));
    apiRequest<ChannelProfile | null>("/api/v1/channel").then(setChannel).catch(() => setChannel(null));
  }, [pathname]);

  // Full-bleed NLE editor owns its own topbar & tool rail; /login is standalone
  if (pathname === "/login" || (pathname.startsWith("/studio/") && pathname !== "/studio")) {
    return <>{children}</>;
  }

  const handleSignOut = async () => {
    const supabase = getSupabaseClient();
    if (supabase) {
      await supabase.auth.signOut();
    }
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("ytbat_dev_token");
    }
    router.push("/login");
  };

  const budgetPct =
    overview && overview.monthly_budget_usd > 0
      ? Math.min(100, (overview.monthly_expenditure_usd / overview.monthly_budget_usd) * 100)
      : 0;

  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

  return (
    <div className="min-h-screen bg-studio-bg text-slate-100 flex flex-col">
      {/* NOVACUT-STYLE COMPACT TOP MENUBAR (48px across all sections) */}
      <header className="h-12 shrink-0 border-b border-studio-border bg-studio-surface/95 backdrop-blur px-3.5 flex items-center justify-between gap-3 z-30">
        {/* Left: Brand Mark + Quick Workspace Links + Health */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="lg:hidden p-1.5 rounded-lg border border-studio-border text-slate-300"
            aria-label="Open navigation"
          >
            <Menu className="h-4 w-4" />
          </button>

          <Link href="/" className="flex items-center gap-2 shrink-0 group">
            <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-violet-500/30">
              <Clapperboard className="h-4 w-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight text-white group-hover:text-violet-300 transition-colors">
              YTBAT AI
            </span>
          </Link>

          <span className="hidden md:inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-studio-bg border border-studio-border text-[10px] font-mono text-slate-400">
            <Activity className={`h-3 w-3 ${health?.status === "ok" ? "text-emerald-400" : "text-amber-400"}`} />
            {health?.status === "ok" ? "Engine Ready" : "Connecting"}
            {health?.ffmpeg_available ? " • FFmpeg" : ""}
          </span>
        </div>

        {/* Center: Channel Context Pill */}
        <div className="hidden sm:flex items-center gap-2 px-3 py-1 rounded-lg bg-studio-elevated/70 border border-studio-border/80 text-xs text-slate-200 max-w-xs truncate">
          <span className="h-2 w-2 rounded-full bg-emerald-400 shrink-0" />
          <span className="truncate font-medium">
            {channel ? `${channel.youtube_channel_title || channel.channel_name}` : "Setup Channel"}
          </span>
          {channel && <span className="text-slate-500 truncate hidden lg:inline">• {channel.niche}</span>}
        </div>

        {/* Right: Spend Gauge + Supervised Safety + Primary Action */}
        <div className="flex items-center gap-2 shrink-0">
          <div
            title={`Monthly spend $${overview ? overview.monthly_expenditure_usd.toFixed(2) : "0.00"} of $${overview ? overview.monthly_budget_usd.toFixed(2) : "10.00"}`}
            className="hidden xl:flex items-center gap-2 px-2.5 py-1 rounded-lg bg-studio-bg border border-studio-border text-[11px] font-mono text-slate-300"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            <span>
              ${overview ? overview.monthly_expenditure_usd.toFixed(2) : "0.00"} / $
              {overview ? overview.monthly_budget_usd.toFixed(0) : "10"}
            </span>
            <div className="w-10 h-1 rounded-full bg-studio-elevated overflow-hidden">
              <div className="h-full bg-emerald-400" style={{ width: `${budgetPct}%` }} />
            </div>
          </div>

          <Link
            href="/review"
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-studio-border bg-studio-elevated hover:border-violet-400/50 text-xs text-slate-200 transition-colors"
          >
            Review
            {overview && overview.awaiting_approval > 0 && (
              <span className="px-1.5 py-0.2 rounded-full bg-amber-500/25 text-amber-200 font-mono text-[10px]">
                {overview.awaiting_approval}
              </span>
            )}
          </Link>

          <Link
            href="/?pitch=1"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-studio-accent hover:bg-violet-500 text-xs font-semibold text-white shadow-md shadow-violet-500/25 transition-colors"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Auto-Pitch Short
          </Link>
        </div>
      </header>

      {/* BODY: SLIM 72px VERTICAL ICON TOOL RAIL + FULL WORKSPACE CANVAS */}
      <div className="flex-1 flex min-h-0">
        {/* Desktop Slim Icon Rail (Exact NovaCut AI Chrome) */}
        <aside className="hidden lg:flex w-[74px] shrink-0 border-r border-studio-border bg-studio-surface flex-col items-center justify-between py-2.5 px-1.5">
          <nav className="w-full space-y-1">
            {PRIMARY_RAIL_LINKS.map((item) => {
              const Icon = item.icon;
              const active = isActive(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`relative w-full py-2 px-1 rounded-xl flex flex-col items-center justify-center gap-1 transition-all ${
                    active
                      ? "bg-studio-accent/20 text-violet-200 border border-studio-accent/45 shadow-inner shadow-violet-500/20"
                      : "text-slate-400 hover:text-slate-100 hover:bg-studio-elevated/60 border border-transparent"
                  }`}
                >
                  <Icon className={`h-4 w-4 ${active ? "text-violet-300" : ""}`} />
                  <span className="text-[10px] font-medium leading-none">{item.label}</span>
                  {item.badgeKey === "awaiting_approval" && overview && overview.awaiting_approval > 0 && (
                    <span className="absolute top-1.5 right-2 h-2 w-2 rounded-full bg-amber-400 ring-2 ring-studio-surface" />
                  )}
                </Link>
              );
            })}
          </nav>

          <div className="w-full pt-2 border-t border-studio-border/60 space-y-1">
            <Link
              href="/onboarding"
              className={`w-full py-2 px-1 rounded-xl flex flex-col items-center justify-center gap-1 transition-all ${
                pathname.startsWith("/onboarding")
                  ? "bg-studio-accent/20 text-violet-200 border border-studio-accent/45"
                  : "text-slate-400 hover:text-slate-100 hover:bg-studio-elevated/60"
              }`}
            >
              <SlidersHorizontal className="h-4 w-4" />
              <span className="text-[10px] font-medium leading-none">Channel</span>
            </Link>
            <Link
              href="/settings"
              className={`w-full py-2 px-1 rounded-xl flex flex-col items-center justify-center gap-1 transition-all ${
                pathname.startsWith("/settings")
                  ? "bg-studio-accent/20 text-violet-200 border border-studio-accent/45"
                  : "text-slate-400 hover:text-slate-100 hover:bg-studio-elevated/60"
              }`}
            >
              <Settings className="h-4 w-4" />
              <span className="text-[10px] font-medium leading-none">Settings</span>
            </Link>
            <button
              onClick={handleSignOut}
              title="Sign Out"
              className="w-full py-2 px-1 rounded-xl flex flex-col items-center justify-center gap-1 text-slate-500 hover:text-red-300 hover:bg-studio-elevated/60 transition-colors"
            >
              <LogOut className="h-4 w-4" />
              <span className="text-[10px] font-medium leading-none">Exit</span>
            </button>
          </div>
        </aside>

        {/* Mobile Drawer Navigation */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <aside className="w-56 border-r border-studio-border bg-studio-surface p-3 flex flex-col justify-between">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between px-2 pb-2 border-b border-studio-border">
                  <span className="text-xs font-semibold text-white">YTBAT Studio</span>
                  <button type="button" onClick={() => setMobileOpen(false)} className="text-slate-400 hover:text-white">
                    <X className="h-4 w-4" />
                  </button>
                </div>
                {[...PRIMARY_RAIL_LINKS, { href: "/onboarding", label: "Channel & Voice", icon: SlidersHorizontal }, { href: "/settings", label: "Settings & Music", icon: Settings }].map(
                  (item) => {
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium ${
                          isActive(item.href)
                            ? "bg-studio-accent/20 text-violet-200 border border-studio-accent/40"
                            : "text-slate-300 hover:bg-studio-elevated"
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                        {item.label}
                      </Link>
                    );
                  }
                )}
              </div>
              <button
                onClick={handleSignOut}
                className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs text-slate-400 hover:text-white"
              >
                <LogOut className="h-4 w-4" />
                Sign Out
              </button>
            </aside>
            <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
          </div>
        )}

        {/* MAIN WORKSPACE CANVAS */}
        <main className="flex-1 min-w-0 overflow-y-auto p-3.5 sm:p-5">{children}</main>
      </div>
    </div>
  );
}
