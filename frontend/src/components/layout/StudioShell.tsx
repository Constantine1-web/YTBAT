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
  Menu,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  UploadCloud,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import type { HealthResponse, OverviewStats } from "@/lib/types";

interface WorkspaceGroup {
  code: string;
  name: string;
  items: Array<{
    href: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    badgeKey?: "awaiting_approval";
  }>;
}

const WORKSPACE_GROUPS: WorkspaceGroup[] = [
  {
    code: "01",
    name: "Command Centre",
    items: [{ href: "/", label: "Overview & Health", icon: LayoutDashboard }],
  },
  {
    code: "02",
    name: "Editorial Studio",
    items: [{ href: "/planner", label: "Topic Planner & Briefs", icon: Lightbulb }],
  },
  {
    code: "03",
    name: "Production Studio",
    items: [
      { href: "/studio", label: "Scene & Timeline Studio", icon: Clapperboard },
      { href: "/library", label: "Media & Video Library", icon: Film },
    ],
  },
  {
    code: "04",
    name: "Publishing & Insights",
    items: [
      { href: "/review", label: "Supervised Review Queue", icon: CheckSquare, badgeKey: "awaiting_approval" },
      { href: "/publishing", label: "YouTube Publishing", icon: UploadCloud },
      { href: "/analytics", label: "Analytics & Feedback", icon: BarChart3 },
    ],
  },
];

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (pathname === "/login") return;
    setMobileOpen(false);
    apiRequest<HealthResponse>("/api/v1/health").then(setHealth).catch(() => setHealth(null));
    apiRequest<OverviewStats>("/api/v1/overview").then(setOverview).catch(() => setOverview(null));
  }, [pathname]);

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

  const railContent = (
    <>
      <div className="overflow-y-auto flex-1">
        <div className="px-5 py-4 border-b border-studio-border flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-studio-accent/15 border border-studio-accent/40 flex items-center justify-center text-studio-accent">
              <Clapperboard className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">YT Automation</div>
              <div className="text-[10px] uppercase tracking-widest text-slate-400">Shorts Studio</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1 text-slate-400 hover:text-white"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* 4 Unified Workspaces */}
        <nav className="p-3 space-y-4">
          {WORKSPACE_GROUPS.map((group) => (
            <div key={group.code} className="space-y-1">
              <div className="px-2.5 flex items-center gap-2 text-[10px] font-mono uppercase tracking-wider text-slate-500">
                <span className="text-studio-accent/80">{group.code}</span>
                <span>{group.name}</span>
              </div>
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                      active
                        ? "bg-studio-elevated text-white border border-studio-border"
                        : "text-slate-400 hover:text-slate-200 hover:bg-studio-elevated/50"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className={`h-4 w-4 ${active ? "text-studio-accent" : "text-slate-500"}`} />
                      {item.label}
                    </span>
                    {item.badgeKey === "awaiting_approval" && overview && overview.awaiting_approval > 0 && (
                      <span className="px-1.5 py-0.5 text-[10px] rounded-full bg-amber-500/20 text-amber-300 font-mono">
                        {overview.awaiting_approval}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          ))}

          {/* System Utility Links */}
          <div className="pt-2 border-t border-studio-border/60 space-y-1">
            <div className="px-2.5 text-[10px] font-mono uppercase tracking-wider text-slate-500">System</div>
            <Link
              href="/onboarding"
              className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                pathname.startsWith("/onboarding")
                  ? "bg-studio-elevated text-white border border-studio-border"
                  : "text-slate-400 hover:text-slate-200 hover:bg-studio-elevated/50"
              }`}
            >
              <SlidersHorizontal className="h-4 w-4 text-slate-500" />
              Channel & Voice Profile
            </Link>
            <Link
              href="/settings"
              className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                pathname.startsWith("/settings")
                  ? "bg-studio-elevated text-white border border-studio-border"
                  : "text-slate-400 hover:text-slate-200 hover:bg-studio-elevated/50"
              }`}
            >
              <Settings className="h-4 w-4 text-slate-500" />
              Billing, Models & Music
            </Link>
          </div>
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
    </>
  );

  return (
    <div className="min-h-screen bg-studio-bg text-slate-100 flex">
      {/* Desktop Persistent Rail */}
      <aside className="hidden lg:flex w-64 shrink-0 border-r border-studio-border bg-studio-surface flex-col justify-between">
        {railContent}
      </aside>

      {/* Mobile Drawer Rail */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <aside className="w-64 border-r border-studio-border bg-studio-surface flex flex-col justify-between">
            {railContent}
          </aside>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-studio-border bg-studio-surface/70 backdrop-blur px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 text-xs text-slate-400 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded border border-studio-border text-slate-300"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <Activity className="h-4 w-4 text-studio-emerald shrink-0" />
            <span className="truncate">
              API:{" "}
              <strong className={health?.status === "ok" ? "text-emerald-400" : "text-amber-400"}>
                {health ? health.status.toUpperCase() : "CONNECTING"}
              </strong>
            </span>
            <span className="hidden sm:inline text-slate-600">|</span>
            <span className="hidden sm:inline">
              FFmpeg:{" "}
              <strong className={health?.ffmpeg_available ? "text-emerald-400" : "text-amber-400"}>
                {health?.ffmpeg_available ? "READY" : "NOT ON PATH"}
              </strong>
            </span>
            <span className="hidden md:inline text-slate-600">|</span>
            <span className="hidden md:inline">9:16 • 1080×1920 • 30 FPS</span>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <Link
              href="/onboarding"
              className="hidden sm:inline-block text-xs px-3 py-1.5 rounded-md border border-studio-border bg-studio-elevated hover:border-slate-500 text-slate-200 transition-colors"
            >
              Channel Setup
            </Link>
            <Link
              href="/planner"
              className="text-xs px-3 py-1.5 rounded-md bg-studio-accent hover:bg-violet-500 text-white font-medium shadow-md shadow-violet-500/20 transition-colors"
            >
              + New Production
            </Link>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
