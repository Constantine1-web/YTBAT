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
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Settings,
  ShieldCheck,
  UploadCloud,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import type { HealthResponse, OverviewStats } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/planner", label: "Content Planner", icon: Lightbulb },
  { href: "/studio", label: "Production Studio", icon: Clapperboard },
  { href: "/library", label: "Video Library", icon: Film },
  { href: "/review", label: "Review Queue", icon: CheckSquare },
  { href: "/publishing", label: "Publishing Manager", icon: UploadCloud },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);

  useEffect(() => {
    if (pathname === "/login") return;
    apiRequest<HealthResponse>("/api/v1/health").then(setHealth).catch(() => setHealth(null));
    apiRequest<OverviewStats>("/api/v1/overview").then(setOverview).catch(() => setOverview(null));
  }, [pathname]);

  if (pathname === "/login") {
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

  return (
    <div className="min-h-screen bg-studio-bg text-slate-100 flex">
      {/* Persistent Studio Rail */}
      <aside className="w-64 shrink-0 border-r border-studio-border bg-studio-surface flex flex-col justify-between">
        <div>
          <div className="px-5 py-5 border-b border-studio-border flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-studio-accent/15 border border-studio-accent/40 flex items-center justify-center text-studio-accent">
              <Clapperboard className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">YT Automation</div>
              <div className="text-[11px] uppercase tracking-widest text-slate-400">Shorts Studio</div>
            </div>
          </div>

          <nav className="p-3 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    active
                      ? "bg-studio-elevated text-white border border-studio-border"
                      : "text-slate-400 hover:text-slate-200 hover:bg-studio-elevated/50"
                  }`}
                >
                  <span className="flex items-center gap-3">
                    <Icon className={`h-4 w-4 ${active ? "text-studio-accent" : "text-slate-500"}`} />
                    {item.label}
                  </span>
                  {item.href === "/review" && overview && overview.awaiting_approval > 0 && (
                    <span className="px-1.5 py-0.5 text-[11px] rounded-full bg-amber-500/20 text-amber-300 font-mono">
                      {overview.awaiting_approval}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Budget & Supervised Safety Footer */}
        <div className="p-4 border-t border-studio-border space-y-3">
          <div className="rounded-lg bg-studio-bg border border-studio-border p-3 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400">Monthly Spend</span>
              <span className="font-mono text-slate-200">
                ${overview ? overview.monthly_expenditure_usd.toFixed(2) : "0.00"} / $
                {overview ? overview.monthly_budget_usd.toFixed(2) : "10.00"}
              </span>
            </div>
            <div className="h-1.5 w-full bg-studio-elevated rounded-full overflow-hidden">
              <div
                className={`h-full transition-all ${
                  budgetPct >= 90 ? "bg-studio-accent" : budgetPct >= 70 ? "bg-studio-amber" : "bg-studio-emerald"
                }`}
                style={{ width: `${budgetPct}%` }}
              />
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-emerald-400">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>Supervised Publishing Active</span>
            </div>
          </div>

          <button
            onClick={handleSignOut}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-slate-400 hover:text-white hover:bg-studio-elevated border border-transparent hover:border-studio-border transition-colors"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-studio-border bg-studio-surface/70 backdrop-blur px-6 flex items-center justify-between">
          <div className="flex items-center gap-3 text-xs text-slate-400">
            <Activity className="h-4 w-4 text-studio-emerald" />
            <span>
              API:{" "}
              <strong className={health?.status === "ok" ? "text-emerald-400" : "text-amber-400"}>
                {health ? health.status.toUpperCase() : "CONNECTING"}
              </strong>
            </span>
            <span className="text-slate-600">|</span>
            <span>
              FFmpeg:{" "}
              <strong className={health?.ffmpeg_available ? "text-emerald-400" : "text-amber-400"}>
                {health?.ffmpeg_available ? "READY" : "NOT ON PATH"}
              </strong>
            </span>
            <span className="text-slate-600">|</span>
            <span>Format: 9:16 • 1080×1920 • 30 FPS</span>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/onboarding"
              className="text-xs px-3 py-1.5 rounded-md border border-studio-border bg-studio-elevated hover:border-slate-500 text-slate-200 transition-colors"
            >
              Channel Setup
            </Link>
            <Link
              href="/planner"
              className="text-xs px-3 py-1.5 rounded-md bg-studio-accent hover:bg-red-500 text-white font-medium transition-colors"
            >
              + New Production
            </Link>
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
