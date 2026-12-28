"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Bell,
  Calendar,
  CheckSquare,
  ChevronDown,
  Clapperboard,
  Compass,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Menu,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  RefreshCw,
  Settings,
  X,
  Youtube,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import { ToastProvider } from "@/components/ui/ToastProvider";
import { SwitchNicheModal } from "@/components/layout/SwitchNicheModal";
import { formatRelativeTime } from "@/lib/status";
import type { CalendarData, ChannelProfile, HealthResponse, OverviewStats } from "@/lib/types";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  matchPrefixes?: string[];
  badgeKey?: "review" | "calendar";
}

const MAIN_NAV: NavItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/planner", label: "Discover Topics", icon: Compass },
  {
    href: "/studio",
    label: "Production Studio",
    icon: Clapperboard,
    matchPrefixes: ["/studio", "/library"],
  },
  {
    href: "/review",
    label: "Review Queue",
    icon: CheckSquare,
    badgeKey: "review",
  },
  {
    href: "/publishing",
    label: "Publishing Calendar",
    icon: Calendar,
    badgeKey: "calendar",
  },
  { href: "/analytics", label: "Channel Insights", icon: BarChart3 },
];

const BOTTOM_NAV: NavItem[] = [
  {
    href: "/settings",
    label: "Studio Settings",
    icon: Settings,
    matchPrefixes: ["/settings", "/onboarding"],
  },
  { href: "/help", label: "Help & Guides", icon: HelpCircle },
];

function resolveWorkspaceLabel(pathname: string): string {
  if (pathname === "/") return "Overview";
  if (pathname.startsWith("/planner")) return "Discover Topics";
  if (pathname.startsWith("/library")) return "Media Vault";
  if (pathname.startsWith("/studio")) return "Production Studio";
  if (pathname.startsWith("/review")) return "Review Queue";
  if (pathname.startsWith("/publishing")) return "Publishing Calendar";
  if (pathname.startsWith("/analytics")) return "Channel Insights";
  if (pathname.startsWith("/settings") || pathname.startsWith("/onboarding")) return "Studio Settings";
  if (pathname.startsWith("/help")) return "Help & Guides";
  return "Overview";
}

function formatActivityAction(action: string): string {
  return action
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null>(null);
  const [calendarCount, setCalendarCount] = useState(0);

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [channelPopoverOpen, setChannelPopoverOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [nicheModalOpen, setNicheModalOpen] = useState(false);

  const notifRef = useRef<HTMLDivElement | null>(null);
  const channelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("ytbat_sidebar_collapsed");
      if (saved === "1") setCollapsed(true);
    } catch {
      // ignore storage restrictions
    }
  }, []);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("ytbat_sidebar_collapsed", next ? "1" : "0");
      } catch {
        // ignore
      }
      return next;
    });
  };

  const refreshShell = useCallback(() => {
    if (pathname === "/login") return;
    apiRequest<HealthResponse>("/api/v1/health").then(setHealth).catch(() => setHealth(null));
    apiRequest<OverviewStats>("/api/v1/overview").then(setOverview).catch(() => setOverview(null));
    apiRequest<ChannelProfile | null>("/api/v1/channel").then(setChannel).catch(() => setChannel(null));
    apiRequest<CalendarData>("/api/v1/youtube/calendar")
      .then((cal) => {
        setCalendarCount((cal.scheduled?.length || 0) + (cal.private_ready?.length || 0));
      })
      .catch(() => setCalendarCount(0));
  }, [pathname]);

  useEffect(() => {
    setMobileOpen(false);
    setChannelPopoverOpen(false);
    setNotifOpen(false);
    refreshShell();
    if (pathname === "/login") return;
    const timer = setInterval(refreshShell, 20000);
    return () => clearInterval(timer);
  }, [pathname, refreshShell]);

  useEffect(() => {
    const onClickOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (channelRef.current && !channelRef.current.contains(e.target as Node)) {
        setChannelPopoverOpen(false);
      }
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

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
    if (item.matchPrefixes) return item.matchPrefixes.some((p) => pathname.startsWith(p));
    return pathname.startsWith(item.href);
  };

  const getBadgeCount = (item: NavItem) => {
    if (item.badgeKey === "review") return overview?.awaiting_approval ?? 0;
    if (item.badgeKey === "calendar") return calendarCount;
    return 0;
  };

  const currentWorkspace = resolveWorkspaceLabel(pathname);
  const engineReady = health?.status === "ok";
  const freeMode = (overview?.monthly_budget_usd ?? 0) === 0;
  const failedCount = overview?.failed_jobs ?? 0;
  const notifCount = failedCount + ((overview?.awaiting_approval ?? 0) > 0 ? 1 : 0);

  const renderNavLink = (item: NavItem, isCollapsed: boolean) => {
    const Icon = item.icon;
    const active = isNavActive(item);
    const badge = getBadgeCount(item);
    return (
      <div key={item.href} className="relative group">
        <Link
          href={item.href}
          aria-label={item.label}
          aria-current={active ? "page" : undefined}
          className={`flex items-center ${
            isCollapsed ? "justify-center px-2" : "justify-between px-3"
          } gap-2.5 h-9 rounded-[8px] text-[13px] font-medium transition-colors border ${
            active
              ? "bg-[#FF5E3A]/12 text-[#F7F8FA] border-[#FF5E3A]/35 border-l-2 border-l-[#FF5E3A]"
              : "border-transparent text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
          }`}
        >
          <span className="flex items-center gap-2.5 min-w-0">
            <Icon className={`h-4 w-4 shrink-0 ${active ? "text-studio-accent" : "text-studio-subtle"}`} />
            {!isCollapsed && <span className="truncate">{item.label}</span>}
          </span>
          {!isCollapsed && badge > 0 && (
            <span
              className={`inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1.5 text-[10px] font-semibold ${
                item.badgeKey === "review"
                  ? "bg-[#F0BD70]/15 text-[#F0BD70] border border-[#F0BD70]/25"
                  : "bg-studio-elevated text-studio-muted border border-studio-borderStrong"
              }`}
            >
              {badge}
            </span>
          )}
          {isCollapsed && badge > 0 && (
            <span className="absolute top-1 right-1 h-2 w-2 rounded-full bg-[#F0BD70]" aria-hidden="true" />
          )}
        </Link>
        {isCollapsed && (
          <div
            role="tooltip"
            className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 whitespace-nowrap rounded-[6px] border border-studio-borderStrong bg-studio-elevated px-2.5 py-1 text-[12px] font-medium text-studio-text shadow-lg"
          >
            {item.label}
            {badge > 0 ? ` (${badge})` : ""}
          </div>
        )}
      </div>
    );
  };

  const renderSidebarBody = (isCollapsed: boolean) => (
    <div className="flex flex-col justify-between h-full">
      <div className="space-y-4">
        {/* Brand + Collapse Toggle */}
        <div className={`flex items-center ${isCollapsed ? "justify-center" : "justify-between"} px-1`}>
          <Link href="/" className="flex items-center gap-2.5 min-w-0" aria-label="YTBAT Studio Home">
            <div className="h-8 w-8 rounded-[8px] bg-studio-accent text-white flex items-center justify-center shrink-0 shadow-[0_4px_14px_rgba(255,94,58,0.35)]">
              <Clapperboard className="h-4 w-4 stroke-[2.2]" />
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <div className="text-[14px] font-display font-bold tracking-tight text-studio-text truncate leading-tight">
                  YTBAT // 2.0
                </div>
                <div className="text-[10px] uppercase tracking-[0.08em] text-studio-accent truncate leading-tight">
                  Voxel &amp; Shorts
                </div>
              </div>
            )}
          </Link>
          {!isCollapsed && (
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
              className="hidden lg:inline-flex p-1.5 rounded-[6px] text-studio-subtle hover:text-studio-text hover:bg-studio-panel2 transition-colors"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {isCollapsed && (
          <div className="hidden lg:flex justify-center">
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label="Expand sidebar"
              title="Expand sidebar"
              className="p-1.5 rounded-[6px] text-studio-subtle hover:text-studio-text hover:bg-studio-panel2 transition-colors"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Active YouTube Channel Selector */}
        <div ref={channelRef} className="relative">
          {!isCollapsed ? (
            <button
              type="button"
              onClick={() => setChannelPopoverOpen((v) => !v)}
              aria-expanded={channelPopoverOpen}
              className="w-full rounded-[10px] border border-studio-border bg-studio-surface hover:border-studio-borderStrong p-2.5 flex items-center gap-2.5 text-left transition-colors"
            >
              <div className="h-8 w-8 rounded-[8px] bg-studio-elevated border border-studio-borderStrong flex items-center justify-center text-[13px] font-semibold text-studio-accent shrink-0">
                {(channel?.channel_name || "Y").slice(0, 1).toUpperCase()}
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-[12px] font-semibold text-studio-text truncate">
                  {channel?.channel_name || "Set up channel"}
                </div>
                <div className="flex items-center gap-1.5 text-[11px] text-studio-subtle truncate">
                  <span
                    className={`h-1.5 w-1.5 rounded-full shrink-0 ${
                      channel?.youtube_channel_id ? "bg-studio-emerald" : "bg-studio-amber"
                    }`}
                  />
                  <span className="truncate">
                    {channel?.youtube_channel_id ? "YouTube connected" : "Local studio"}
                  </span>
                </div>
              </div>
              <ChevronDown className="h-3.5 w-3.5 text-studio-subtle shrink-0" />
            </button>
          ) : (
            <div className="relative group flex justify-center">
              <button
                type="button"
                onClick={() => setChannelPopoverOpen((v) => !v)}
                aria-label="Active channel options"
                className="h-9 w-9 rounded-[8px] bg-studio-surface border border-studio-border hover:border-studio-borderStrong flex items-center justify-center text-[13px] font-semibold text-studio-accent"
              >
                {(channel?.channel_name || "Y").slice(0, 1).toUpperCase()}
              </button>
              <div
                role="tooltip"
                className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 whitespace-nowrap rounded-[6px] border border-studio-borderStrong bg-studio-elevated px-2.5 py-1 text-[12px] font-medium text-studio-text shadow-lg"
              >
                {channel?.channel_name || "Set up channel"}
              </div>
            </div>
          )}

          {channelPopoverOpen && (
            <div
              className={`absolute z-50 mt-1.5 w-60 rounded-[10px] border border-studio-borderStrong bg-studio-elevated p-3 shadow-2xl space-y-2.5 ${
                isCollapsed ? "left-full top-0 ml-2.5 mt-0" : "left-0 right-0 w-auto"
              }`}
            >
              <div className="space-y-0.5">
                <div className="text-[12px] font-semibold text-studio-text truncate">
                  {channel?.channel_name || "No channel configured"}
                </div>
                <div className="text-[11px] text-studio-muted truncate">
                  {channel?.channel_handle || channel?.youtube_channel_title || "Single-channel workspace"}
                </div>
                {channel?.niche && (
                  <div className="text-[11px] text-studio-accent truncate pt-0.5">Niche: {channel.niche}</div>
                )}
              </div>
              <div className="border-t border-studio-border pt-2 space-y-1">
                <button
                  type="button"
                  onClick={() => {
                    setChannelPopoverOpen(false);
                    setNicheModalOpen(true);
                  }}
                  className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-text hover:bg-studio-panel2 transition-colors"
                >
                  <RefreshCw className="h-3.5 w-3.5 text-studio-accent" />
                  <span>Switch niche</span>
                </button>
                <Link
                  href="/review"
                  onClick={() => setChannelPopoverOpen(false)}
                  className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-text hover:bg-studio-panel2 transition-colors"
                >
                  <Youtube className="h-3.5 w-3.5 text-studio-danger" />
                  <span>{channel?.youtube_channel_id ? "Manage YouTube" : "Connect YouTube"}</span>
                </Link>
                <Link
                  href="/settings"
                  onClick={() => setChannelPopoverOpen(false)}
                  className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-text hover:bg-studio-panel2 transition-colors"
                >
                  <Settings className="h-3.5 w-3.5 text-studio-subtle" />
                  <span>Channel settings</span>
                </Link>
              </div>
            </div>
          )}
        </div>

        {/* Prominent Create New Short CTA */}
        <div className="relative group">
          <Link
            href="/?pitch=1"
            aria-label="Create New Short"
            className={`studio-btn-primary w-full ${isCollapsed ? "!px-0 h-9 justify-center" : "h-9"}`}
          >
            <Plus className="h-4 w-4 shrink-0" />
            {!isCollapsed && <span>Create New Short</span>}
          </Link>
          {isCollapsed && (
            <div
              role="tooltip"
              className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 whitespace-nowrap rounded-[6px] border border-studio-borderStrong bg-studio-elevated px-2.5 py-1 text-[12px] font-medium text-studio-text shadow-lg"
            >
              Create New Short
            </div>
          )}
        </div>

        {/* Main Navigation */}
        <nav aria-label="Primary navigation" className="space-y-1">
          {!isCollapsed && (
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.1em] text-studio-subtle">
              Studio
            </div>
          )}
          {MAIN_NAV.map((item) => renderNavLink(item, isCollapsed))}
        </nav>
      </div>

      {/* Bottom Utility Navigation */}
      <div className="space-y-2 pt-4 border-t border-studio-border">
        <nav aria-label="Utility navigation" className="space-y-1">
          {BOTTOM_NAV.map((item) => renderNavLink(item, isCollapsed))}
        </nav>

        {!isCollapsed && (
          <div className="rounded-[8px] border border-studio-border bg-studio-surface px-3 py-2 flex items-center justify-between gap-2 text-[11px]">
            <span className="text-studio-muted">Plan</span>
            <span className={`font-semibold ${freeMode ? "text-studio-emerald" : "text-studio-accent"}`}>
              {freeMode ? "FREE MODE" : `$${overview?.monthly_budget_usd}/mo cap`}
            </span>
          </div>
        )}

        <div className="relative group">
          {overview || channel ? (
            <button
              type="button"
              onClick={handleSignOut}
              aria-label="Sign out"
              className={`w-full flex items-center ${
                isCollapsed ? "justify-center px-2" : "px-3"
              } gap-2.5 h-8 rounded-[8px] text-[12px] font-medium text-studio-subtle hover:text-studio-danger hover:bg-studio-panel2 transition-colors`}
            >
              <LogOut className="h-3.5 w-3.5 shrink-0" />
              {!isCollapsed && <span>Sign out</span>}
            </button>
          ) : (
            <Link
              href="/login"
              aria-label="Sign in"
              className={`w-full flex items-center ${
                isCollapsed ? "justify-center px-2" : "px-3"
              } gap-2.5 h-8 rounded-[8px] text-[12px] font-medium text-studio-subtle hover:text-studio-text hover:bg-studio-panel2 transition-colors`}
            >
              <LogOut className="h-3.5 w-3.5 shrink-0 rotate-180" />
              {!isCollapsed && <span>Sign in</span>}
            </Link>
          )}
          {isCollapsed && (
            <div
              role="tooltip"
              className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 whitespace-nowrap rounded-[6px] border border-studio-borderStrong bg-studio-elevated px-2.5 py-1 text-[12px] font-medium text-studio-text shadow-lg"
            >
              {overview || channel ? "Sign out" : "Sign in"}
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <ToastProvider>
      <div className="min-h-screen flex bg-studio-bg text-studio-text">
        {/* Collapsible Desktop Sidebar */}
        <aside
          className={`hidden lg:block shrink-0 bg-studio-sidebar border-r border-studio-border p-3 sticky top-0 h-screen transition-[width] duration-200 z-30 ${
            collapsed ? "w-[72px] overflow-visible" : "w-[252px] overflow-y-auto"
          }`}
        >
          {renderSidebarBody(collapsed)}
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex" role="dialog" aria-modal="true" aria-label="Navigation menu">
            <aside className="w-[272px] max-w-[85vw] bg-studio-sidebar border-r border-studio-borderStrong p-3.5 flex flex-col h-full">
              <div className="flex items-center justify-end pb-2">
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation menu"
                  className="p-1.5 rounded-[8px] text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto">{renderSidebarBody(false)}</div>
            </aside>
            <div className="flex-1 bg-black/65" onClick={() => setMobileOpen(false)} aria-hidden="true" />
          </div>
        )}

        {/* Right Main Column */}
        <div className="flex-1 min-w-0 flex flex-col">
          {/* Sticky 56px Utility Header */}
          <header className="sticky top-0 z-20 h-[56px] bg-studio-bg/95 backdrop-blur-sm border-b border-studio-border px-4 sm:px-6 flex items-center justify-between gap-3 shrink-0">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="lg:hidden p-1.5 rounded-[8px] border border-studio-border bg-studio-surface text-studio-muted hover:text-studio-text"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="flex items-center gap-2 text-[13px] min-w-0">
                <span className="text-studio-subtle hidden sm:inline">YTBAT</span>
                <span className="text-studio-subtle hidden sm:inline">/</span>
                <span className="font-semibold text-studio-text truncate">{currentWorkspace}</span>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {channel?.niche && (
                <button
                  type="button"
                  onClick={() => setNicheModalOpen(true)}
                  className="hidden md:inline-flex items-center gap-1.5 rounded-full border border-studio-border bg-studio-surface hover:border-studio-borderStrong px-2.5 py-1 text-[11px] font-medium text-studio-muted hover:text-studio-text transition-colors max-w-[200px]"
                  title="Switch channel niche"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-studio-accent shrink-0" />
                  <span className="truncate">{channel.niche}</span>
                </button>
              )}

              <div
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                  engineReady
                    ? "bg-[#65D9AF]/10 border-[#65D9AF]/25 text-[#65D9AF]"
                    : "bg-[#F0BD70]/10 border-[#F0BD70]/25 text-[#F0BD70]"
                }`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${engineReady ? "bg-[#65D9AF]" : "bg-[#F0BD70]"}`} />
                <span className="hidden sm:inline">{engineReady ? "Studio ready" : "Connecting"}</span>
              </div>

              {/* Notifications Popover */}
              <div ref={notifRef} className="relative">
                <button
                  type="button"
                  onClick={() => setNotifOpen((v) => !v)}
                  aria-label="Notifications"
                  className="relative p-1.5 rounded-[8px] border border-studio-border bg-studio-surface text-studio-muted hover:text-studio-text hover:bg-studio-panel2 transition-colors"
                >
                  <Bell className="h-4 w-4" />
                  {notifCount > 0 && (
                    <span className="absolute -top-0.5 -right-0.5 h-2 w-2 rounded-full bg-[#F0BD70]" aria-hidden="true" />
                  )}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-[10px] border border-studio-borderStrong bg-studio-elevated shadow-2xl overflow-hidden z-50">
                    <div className="px-3.5 py-2.5 border-b border-studio-border flex items-center justify-between">
                      <span className="text-[12px] font-semibold text-studio-text">Recent studio activity</span>
                      {failedCount > 0 && (
                        <span className="text-[10px] font-semibold text-studio-danger">{failedCount} failed job(s)</span>
                      )}
                    </div>
                    <div className="max-h-72 overflow-y-auto divide-y divide-studio-border">
                      {(overview?.recent_activity || []).length === 0 ? (
                        <div className="px-3.5 py-6 text-center text-[12px] text-studio-subtle">
                          No recent activity yet.
                        </div>
                      ) : (
                        (overview?.recent_activity || []).slice(0, 8).map((ev) => (
                          <div key={ev.id} className="px-3.5 py-2.5 space-y-0.5">
                            <div className="text-[12px] text-studio-text font-medium">
                              {formatActivityAction(ev.action)}
                            </div>
                            <div className="flex items-center justify-between text-[11px] text-studio-subtle">
                              <span className="capitalize">{ev.actor}</span>
                              <span>{formatRelativeTime(ev.created_at)}</span>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              <Link
                href="/help"
                aria-label="Help and guides"
                title="Help & Guides"
                className="p-1.5 rounded-[8px] border border-studio-border bg-studio-surface text-studio-muted hover:text-studio-text hover:bg-studio-panel2 transition-colors"
              >
                <HelpCircle className="h-4 w-4" />
              </Link>
            </div>
          </header>

          {/* Main Workspace Canvas */}
          <main className="flex-1 min-w-0 px-4 sm:px-6 py-5 pb-24 lg:pb-8">{children}</main>
        </div>

        {/* Fixed Mobile Bottom Navigation Bar */}
        <nav
          aria-label="Mobile quick navigation"
          className="lg:hidden fixed bottom-0 inset-x-0 z-30 h-16 bg-studio-sidebar/95 backdrop-blur-md border-t border-studio-border grid grid-cols-5"
        >
          {(
            [
              { href: "/", label: "Overview", icon: LayoutDashboard },
              { href: "/studio", label: "Studio", icon: Clapperboard, match: "/studio" },
              { href: "/review", label: "Review", icon: CheckSquare, badge: overview?.awaiting_approval ?? 0 },
              { href: "/publishing", label: "Calendar", icon: Calendar, badge: calendarCount },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`relative flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium transition-colors ${
                  active ? "text-studio-accent" : "text-studio-subtle hover:text-studio-text"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{item.label}</span>
                {"badge" in item && item.badge > 0 && (
                  <span className="absolute top-1.5 right-3.5 h-2 w-2 rounded-full bg-studio-amber" />
                )}
              </Link>
            );
          })}
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium text-studio-subtle hover:text-studio-text"
          >
            <MoreHorizontal className="h-4 w-4" />
            <span>More</span>
          </button>
        </nav>
      </div>

      <SwitchNicheModal
        open={nicheModalOpen}
        onClose={() => setNicheModalOpen(false)}
        onSwitched={refreshShell}
      />
    </ToastProvider>
  );
}
