"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  CheckSquare,
  Clapperboard,
  Compass,
  LogOut,
  Menu,
  Plus,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import { ToastProvider } from "@/components/ui/ToastProvider";
import type { ChannelProfile, HealthResponse, OverviewStats } from "@/lib/types";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  matchPrefixes?: string[];
  badgeKey?: "awaiting_approval";
}

const SIDEBAR_NAV: NavItem[] = [
  { href: "/", label: "Command Center", icon: Sparkles },
  { href: "/planner", label: "Content Planner", icon: Compass },
  {
    href: "/studio",
    label: "Production Studio",
    icon: Clapperboard,
    matchPrefixes: ["/studio", "/library"],
  },
  {
    href: "/review",
    label: "Review & Publish",
    icon: CheckSquare,
    matchPrefixes: ["/review", "/publishing"],
    badgeKey: "awaiting_approval",
  },
  { href: "/analytics", label: "Growth & Intelligence", icon: BarChart3 },
  {
    href: "/settings",
    label: "Channel Settings",
    icon: Settings,
    matchPrefixes: ["/settings", "/onboarding"],
  },
];

function resolveWorkspaceLabel(pathname: string): string {
  if (pathname === "/") return "Command Center";
  if (pathname.startsWith("/planner")) return "Content Planner";
  if (pathname.startsWith("/library")) return "Production Studio · Media Vault";
  if (pathname.startsWith("/studio")) return "Production Studio";
  if (pathname.startsWith("/review") || pathname.startsWith("/publishing")) return "Review & Publish";
  if (pathname.startsWith("/analytics")) return "Growth & Intelligence";
  if (pathname.startsWith("/settings") || pathname.startsWith("/onboarding")) return "Channel Settings";
  return "Command Center";
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
    if (pathname === "/login") return;

    const refresh = () => {
      apiRequest<HealthResponse>("/api/v1/health").then(setHealth).catch(() => setHealth(null));
      apiRequest<OverviewStats>("/api/v1/overview").then(setOverview).catch(() => setOverview(null));
      apiRequest<ChannelProfile | null>("/api/v1/channel").then(setChannel).catch(() => setChannel(null));
    };

    refresh();
    const timer = setInterval(refresh, 15000);
    return () => clearInterval(timer);
  }, [pathname]);

  const handleSignOut = async () => {
    const supabase = getSupabaseClient();
    if (supabase) await supabase.auth.signOut();
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("ytbat_dev_token");
    }
    router.push("/login");
  };

  if (pathname === "/login") {
    return <ToastProvider>{children}</ToastProvider>;
  }

  const isNavActive = (item: NavItem) => {
    if (item.href === "/") return pathname === "/";
    if (item.matchPrefixes) {
      return item.matchPrefixes.some((p) => pathname.startsWith(p));
    }
    return pathname.startsWith(item.href);
  };

  const currentWorkspace = resolveWorkspaceLabel(pathname);
  const pendingReviewCount = overview?.awaiting_approval ?? 0;
  const freeMode = (overview?.monthly_budget_usd ?? 0) === 0;
  const engineReady = health?.status === "ok";

  const sidebarContent = (
    <div className="flex flex-col justify-between h-full">
      <div className="space-y-6">
        {/* Brand */}
        <Link href="/" className="flex items-center gap-3 px-2 py-1 group">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#6C4FF0] to-[#8A6CFF] flex items-center justify-center shadow-[0_8px_20px_rgba(108,79,240,0.35)] shrink-0">
            <Clapperboard className="h-4.5 w-4.5 text-white" />
          </div>
          <div className="min-w-0">
            <div className="text-[14px] font-semibold tracking-tight text-studio-text truncate">
              YTBAT Studio
            </div>
            <div className="text-[11px] text-studio-subtle truncate">Autonomous Shorts</div>
          </div>
        </Link>

        {/* Six primary destinations */}
        <nav aria-label="Workspace navigation" className="space-y-1">
          <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-studio-subtle">
            Workspaces
          </div>
          {SIDEBAR_NAV.map((item) => {
            const Icon = item.icon;
            const active = isNavActive(item);
            const badge = item.badgeKey === "awaiting_approval" ? pendingReviewCount : 0;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center justify-between gap-2.5 rounded-[11px] px-3 py-2.5 text-[13px] font-medium transition-all border ${
                  active
                    ? "bg-gradient-to-r from-[#241E42] to-[#1A172F] text-white border-[#8A6CFF]/45 shadow-[0_6px_18px_rgba(138,108,255,0.12)]"
                    : "border-transparent text-studio-muted hover:text-studio-text hover:bg-studio-panel2/80"
                }`}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#C7B8FF]" : "text-studio-subtle"}`} />
                  <span className="truncate">{item.label}</span>
                </span>
                {badge > 0 && (
                  <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-[#2C2416] border border-[#4B3C1F] px-1.5 text-[10px] font-semibold text-[#F2CA77]">
                    {badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Bottom Plan / Channel Status + Exit */}
      <div className="space-y-2.5 pt-4 border-t border-[#1F1D2C]">
        <div className="rounded-[14px] border border-studio-border bg-studio-surface p-3 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
              Creator plan
            </span>
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                freeMode
                  ? "bg-[#142B24] text-[#83EDC3] border-[#264C3F]"
                  : "bg-[#211B3A] text-[#C7B8FF] border-[#3D3169]"
              }`}
            >
              {freeMode ? "$0 mode" : `$${overview?.monthly_budget_usd}/mo`}
            </span>
          </div>
          <div className="text-[12px] font-semibold text-studio-text truncate">
            {channel?.channel_name || "Set up your channel"}
          </div>
          <div className="text-[11px] text-studio-muted truncate">
            {channel?.niche || "Free tools · Local render"}
          </div>
        </div>

        <button
          type="button"
          onClick={handleSignOut}
          className="w-full flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-[12px] font-medium text-studio-subtle hover:text-[#FF9AA8] hover:bg-studio-panel2 transition-colors"
        >
          <LogOut className="h-3.5 w-3.5" />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  );

  return (
    <ToastProvider>
      <div className="min-h-screen flex bg-studio-bg text-studio-text">
        {/* Persistent 244px Desktop Sidebar */}
        <aside className="hidden lg:block w-[244px] shrink-0 bg-[#0E0D17] border-r border-[#1F1D2C] p-4 sticky top-0 h-screen overflow-y-auto">
          {sidebarContent}
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <aside className="w-[260px] bg-[#0E0D17] border-r border-[#1F1D2C] p-4 flex flex-col justify-between">
              <div className="flex items-center justify-end pb-2 lg:hidden">
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation menu"
                  className="p-1.5 rounded-lg text-studio-muted hover:text-white hover:bg-studio-panel2"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto">{sidebarContent}</div>
            </aside>
            <div className="flex-1 bg-black/70 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
          </div>
        )}

        {/* Right Main Column */}
        <div className="flex-1 min-w-0 flex flex-col">
          {/* Sticky 66px Breadcrumb Topbar */}
          <header className="sticky top-0 z-30 h-[66px] bg-[#0B0A12]/85 backdrop-blur-md border-b border-[#1E1C2C] px-4 sm:px-6 flex items-center justify-between gap-3 shrink-0">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="lg:hidden p-2 rounded-lg border border-studio-border bg-studio-surface text-studio-muted hover:text-white"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="flex items-center gap-2 text-[13px] min-w-0">
                <span className="text-studio-subtle hidden sm:inline">YTBAT Studio</span>
                <span className="text-studio-subtle hidden sm:inline">/</span>
                <span className="font-semibold text-studio-text truncate">{currentWorkspace}</span>
              </div>
            </div>

            <div className="flex items-center gap-2.5 shrink-0">
              {channel && (
                <Link
                  href="/settings"
                  className="hidden md:inline-flex items-center gap-2 rounded-full border border-studio-border bg-studio-surface px-3 py-1.5 text-[11px] font-medium text-studio-muted hover:text-studio-text hover:border-[#3e3957] transition-colors max-w-[240px]"
                >
                  <span className="h-2 w-2 rounded-full bg-studio-accent shrink-0" />
                  <span className="truncate">{channel.niche}</span>
                </Link>
              )}

              <div
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium ${
                  engineReady
                    ? "bg-[#142B24]/90 border-[#264C3F] text-[#83EDC3]"
                    : "bg-[#2C2416]/90 border-[#4B3C1F] text-[#F2CA77]"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    engineReady ? "bg-[#42D6A0]" : "bg-[#F1C46B]"
                  }`}
                />
                <span className="hidden sm:inline">{engineReady ? "All systems ready" : "Connecting studio"}</span>
                <span className="sm:hidden">{engineReady ? "Ready" : "Sync"}</span>
              </div>

              {pathname !== "/" && (
                <Link href="/?pitch=1" className="studio-btn-primary text-[11px] py-1.5 px-3">
                  <Plus className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Pitch Short</span>
                </Link>
              )}
            </div>
          </header>

          {/* Main Workspace Canvas */}
          <main className="flex-1 min-w-0 px-4 sm:px-6 py-5 sm:py-6">{children}</main>
        </div>
      </div>
    </ToastProvider>
  );
}
