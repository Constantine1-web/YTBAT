"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  ChevronDown,
  Clapperboard,
  Compass,
  HelpCircle,
  Home,
  LogOut,
  MessageSquareMore,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  RefreshCw,
  Send,
  Settings,
  Youtube,
} from "lucide-react";
import { apiRequest, clearCachedAuthToken } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import { ToastProvider } from "@/components/ui/ToastProvider";
import { SwitchNicheModal } from "@/components/layout/SwitchNicheModal";
import { DiscoveryWizardModal } from "@/components/onboarding/DiscoveryWizardModal";
import { NewShortModal } from "@/components/layout/NewShortModal";
import { formatRelativeTime } from "@/lib/status";
import type { ChannelProfile, HealthResponse, OverviewStats } from "@/lib/types";

interface NavItem {
  href: string;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
  matchPrefixes?: string[];
  exact?: boolean;
  badgeKey?: "publish";
}

const PRIMARY_NAV: NavItem[] = [
  {
    href: "/",
    label: "Home",
    shortLabel: "Home",
    icon: Home,
    exact: true,
  },
  {
    href: "/planner",
    label: "Editorial",
    shortLabel: "Editorial",
    icon: Compass,
    matchPrefixes: ["/planner", "/onboarding"],
  },
  {
    href: "/studio",
    label: "Production",
    shortLabel: "Studio",
    icon: Clapperboard,
    matchPrefixes: ["/studio", "/library"],
  },
  {
    href: "/review",
    label: "Publish & Insights",
    shortLabel: "Publish",
    icon: Send,
    matchPrefixes: ["/review", "/publishing", "/analytics"],
    badgeKey: "publish",
  },
];

function formatActivityAction(action: string): string {
  return action.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [channel, setChannel] = useState<ChannelProfile | null | undefined>(undefined);

  const [collapsed, setCollapsed] = useState(false);
  const [channelPopoverOpen, setChannelPopoverOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [nicheModalOpen, setNicheModalOpen] = useState(false);
  const [discoveryOpen, setDiscoveryOpen] = useState(false);
  const [newShortOpen, setNewShortOpen] = useState(false);

  const notifRef = useRef<HTMLDivElement | null>(null);
  const channelRef = useRef<HTMLDivElement | null>(null);
  const autoPromptedRef = useRef(false);

  const isLoginRoute = pathname === "/login";
  const isNleRoute = pathname.startsWith("/studio/");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("ytbat_sidebar_collapsed");
      if (saved === "1") setCollapsed(true);
    } catch {
      // ignore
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
    if (isLoginRoute) return;
    apiRequest<HealthResponse>("/api/v1/health").then(setHealth).catch(() => setHealth(null));
    apiRequest<OverviewStats>("/api/v1/overview").then(setOverview).catch(() => setOverview(null));
    apiRequest<ChannelProfile | null>("/api/v1/channel")
      .then((ch) => {
        setChannel(ch);
        if (ch === null && !autoPromptedRef.current && pathname !== "/onboarding") {
          autoPromptedRef.current = true;
          setDiscoveryOpen(true);
        }
      })
      .catch(() => setChannel(undefined));
  }, [isLoginRoute, pathname]);

  useEffect(() => {
    if (isLoginRoute) return;
    refreshShell();

    const onRefresh = () => refreshShell();
    const onOpenDiscovery = () => setDiscoveryOpen(true);
    const onOpenNewShort = () => setNewShortOpen(true);
    const onOpenSwitchNiche = () => setNicheModalOpen(true);
    const onVisibility = () => {
      if (document.visibilityState === "visible") refreshShell();
    };

    window.addEventListener("ytbat:refresh", onRefresh);
    window.addEventListener("ytbat:open-discovery", onOpenDiscovery);
    window.addEventListener("ytbat:open-new-short", onOpenNewShort);
    window.addEventListener("ytbat:open-switch-niche", onOpenSwitchNiche);
    document.addEventListener("visibilitychange", onVisibility);

    const timer = setInterval(() => {
      if (document.visibilityState === "visible") refreshShell();
    }, 30000);

    return () => {
      clearInterval(timer);
      window.removeEventListener("ytbat:refresh", onRefresh);
      window.removeEventListener("ytbat:open-discovery", onOpenDiscovery);
      window.removeEventListener("ytbat:open-new-short", onOpenNewShort);
      window.removeEventListener("ytbat:open-switch-niche", onOpenSwitchNiche);
      document.removeEventListener("visibilitychange", onVisibility);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLoginRoute]);

  useEffect(() => {
    setChannelPopoverOpen(false);
    setNotifOpen(false);
  }, [pathname]);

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
    clearCachedAuthToken();
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("ytbat_dev_token");
    }
    router.push("/login");
  };

  if (isLoginRoute) {
    return <ToastProvider>{children}</ToastProvider>;
  }

  const isNavActive = (item: NavItem) => {
    if (item.exact) return pathname === item.href;
    if (item.matchPrefixes && item.matchPrefixes.some((p) => pathname.startsWith(p))) return true;
    return pathname.startsWith(item.href);
  };

  const reviewCount = overview?.awaiting_approval ?? 0;
  const failedCount = overview?.failed_jobs ?? 0;
  const notifCount = failedCount + (reviewCount > 0 ? 1 : 0);
  const freeMode = (overview?.monthly_budget_usd ?? 0) === 0;
  const engineReady = health?.status === "ok";

  return (
    <ToastProvider>
      <div className="min-h-screen w-full bg-studio-bg text-studio-text flex flex-col md:flex-row">
        {/* DESKTOP COLLAPSIBLE LEFT SIDEBAR (Single calm navigation hierarchy) */}
        <aside
          aria-label="Primary studio navigation"
          className={`hidden md:flex sticky top-0 h-screen shrink-0 flex-col bg-studio-sidebar border-r border-studio-border transition-[width] duration-200 z-40 ${
            collapsed ? "w-[68px]" : "w-[228px]"
          }`}
        >
          {/* Brand + Collapse Toggle */}
          <div className="h-14 shrink-0 px-3 flex items-center justify-between gap-2 border-b border-studio-border">
            <Link
              href="/"
              prefetch
              className="flex items-center gap-2.5 min-w-0"
              aria-label="YTBAT Studio Home"
            >
              <span className="h-8 w-8 rounded-[8px] bg-[#F4F4F6] text-[#0B0C10] flex items-center justify-center shrink-0">
                <Clapperboard className="h-4 w-4 stroke-[2.3]" />
              </span>
              {!collapsed && (
                <div className="min-w-0">
                  <div className="text-[13px] font-semibold tracking-tight text-studio-text leading-tight">
                    YTBAT Studio
                  </div>
                  <div className="text-[10px] text-studio-subtle leading-tight">AI Creator Control</div>
                </div>
              )}
            </Link>
            {!collapsed && (
              <button
                type="button"
                onClick={toggleCollapsed}
                title="Collapse sidebar"
                aria-label="Collapse sidebar"
                className="h-7 w-7 rounded-[6px] text-studio-subtle hover:text-studio-text hover:bg-studio-panel2 flex items-center justify-center transition-colors"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            )}
          </div>

          {collapsed && (
            <div className="pt-2 px-2 flex justify-center">
              <button
                type="button"
                onClick={toggleCollapsed}
                title="Expand sidebar"
                aria-label="Expand sidebar"
                className="h-8 w-full rounded-[8px] text-studio-subtle hover:text-studio-text hover:bg-studio-panel2 flex items-center justify-center transition-colors"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Active Channel Switcher */}
          <div ref={channelRef} className="relative px-2.5 pt-3">
            <button
              type="button"
              onClick={() => setChannelPopoverOpen((v) => !v)}
              title={channel?.channel_name || "Set up channel"}
              aria-expanded={channelPopoverOpen}
              className={`w-full rounded-[8px] border border-studio-border bg-studio-panel2/70 hover:bg-studio-panel2 hover:border-studio-borderStrong transition-colors flex items-center gap-2 ${
                collapsed ? "justify-center p-2" : "px-2.5 py-2"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full shrink-0 ${
                  channel?.youtube_channel_id ? "bg-studio-emerald" : "bg-studio-amber"
                }`}
              />
              {!collapsed && (
                <>
                  <div className="min-w-0 flex-1 text-left">
                    <div className="text-[12px] font-semibold text-studio-text truncate leading-tight">
                      {channel?.channel_name || "Set up channel"}
                    </div>
                    <div className="text-[10px] text-studio-subtle truncate leading-tight mt-0.5">
                      {channel?.youtube_channel_id ? "YouTube connected" : "Not linked yet"}
                    </div>
                  </div>
                  <ChevronDown className="h-3.5 w-3.5 text-studio-subtle shrink-0" />
                </>
              )}
            </button>

            {channelPopoverOpen && (
              <div className="absolute left-2.5 top-[calc(100%+6px)] w-64 rounded-[10px] border border-studio-borderStrong bg-[#181B24] p-3 shadow-2xl z-50 space-y-2.5">
                <div className="space-y-0.5">
                  <div className="text-[12px] font-semibold text-studio-text truncate">
                    {channel?.channel_name || "No channel configured"}
                  </div>
                  <div className="text-[11px] text-studio-subtle line-clamp-2">
                    {channel?.niche || "Run Discovery Q&A to set your niche & visual style"}
                  </div>
                </div>
                <div className="border-t border-studio-border pt-2 space-y-0.5">
                  <button
                    type="button"
                    onClick={() => {
                      setChannelPopoverOpen(false);
                      setDiscoveryOpen(true);
                    }}
                    className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-text hover:bg-studio-elevated transition-colors"
                  >
                    <MessageSquareMore className="h-3.5 w-3.5 text-studio-muted" />
                    <span>Channel Discovery Q&amp;A</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setChannelPopoverOpen(false);
                      setNicheModalOpen(true);
                    }}
                    className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-text hover:bg-studio-elevated transition-colors"
                  >
                    <RefreshCw className="h-3.5 w-3.5 text-studio-muted" />
                    <span>Switch Niche</span>
                  </button>
                  <Link
                    href="/publishing"
                    prefetch
                    onClick={() => setChannelPopoverOpen(false)}
                    className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-text hover:bg-studio-elevated transition-colors"
                  >
                    <Youtube className="h-3.5 w-3.5 text-studio-danger" />
                    <span>{channel?.youtube_channel_id ? "YouTube connection" : "Connect YouTube"}</span>
                  </Link>
                  <button
                    type="button"
                    onClick={handleSignOut}
                    className="w-full flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-[12px] text-studio-danger hover:bg-studio-danger/10 transition-colors"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span>Sign out</span>
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Prominent Ivory Primary CTA */}
          <div className="px-2.5 pt-2.5 pb-2">
            <button
              type="button"
              onClick={() => setNewShortOpen(true)}
              title="Create New Video"
              aria-label="Create New Video"
              className={`studio-btn-primary w-full h-9 ${collapsed ? "!px-0" : ""}`}
            >
              <Plus className="h-4 w-4 stroke-[2.5] shrink-0" />
              {!collapsed && <span>New Video</span>}
            </button>
          </div>

          {/* 4 Calm Workspaces */}
          <nav className="flex-1 px-2.5 py-2 space-y-1 overflow-y-auto" aria-label="Workspaces">
            {!collapsed && (
              <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.1em] text-studio-subtle">
                Workspaces
              </div>
            )}
            {PRIMARY_NAV.map((item) => {
              const Icon = item.icon;
              const active = isNavActive(item);
              const badge = item.badgeKey === "publish" ? reviewCount : 0;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  prefetch
                  title={collapsed ? item.label : undefined}
                  aria-label={item.label}
                  className={`relative flex items-center gap-2.5 rounded-[8px] text-[13px] font-medium transition-colors ${
                    collapsed ? "justify-center px-0 py-2.5" : "px-2.5 py-2"
                  } ${
                    active
                      ? "bg-[#7C6AE6]/16 text-studio-text border border-[#7C6AE6]/35"
                      : "text-studio-muted hover:text-studio-text hover:bg-studio-panel2 border border-transparent"
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#B6AAFF]" : ""}`} />
                  {!collapsed && <span className="truncate flex-1">{item.label}</span>}
                  {!collapsed && badge > 0 && (
                    <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-studio-amber/20 text-studio-amber px-1.5 text-[10px] font-semibold tabular-nums">
                      {badge}
                    </span>
                  )}
                  {collapsed && badge > 0 && (
                    <span className="absolute top-1.5 right-2 h-2 w-2 rounded-full bg-studio-amber" />
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Bottom Utilities & Free Mode Pill */}
          <div className="shrink-0 px-2.5 py-3 border-t border-studio-border space-y-1">
            {!collapsed && (
              <div
                className="mb-2 rounded-[8px] border border-studio-border bg-studio-panel2/50 px-2.5 py-2 flex items-center justify-between gap-2 text-[11px]"
                title={engineReady ? "Local rendering engine online" : "Checking engine health"}
              >
                <span className="inline-flex items-center gap-1.5 text-studio-muted">
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${engineReady ? "bg-studio-emerald" : "bg-studio-amber"}`}
                  />
                  <span>{freeMode ? "Free Mode" : "Budgeted"}</span>
                </span>
                <span className="font-mono font-medium text-studio-emerald tabular-nums">
                  ${Number(overview?.monthly_expenditure_usd ?? 0).toFixed(2)}
                </span>
              </div>
            )}

            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                title={collapsed ? "Activity" : undefined}
                aria-label="Notifications"
                className={`relative w-full flex items-center gap-2.5 rounded-[8px] text-[12px] font-medium text-studio-muted hover:text-studio-text hover:bg-studio-panel2 transition-colors ${
                  collapsed ? "justify-center py-2" : "px-2.5 py-1.5"
                }`}
              >
                <Bell className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="flex-1 text-left">Activity</span>}
                {notifCount > 0 && (
                  <span className="h-1.5 w-1.5 rounded-full bg-studio-danger shrink-0" />
                )}
              </button>

              {notifOpen && (
                <div
                  className={`absolute bottom-0 ${
                    collapsed ? "left-[calc(100%+10px)]" : "left-[calc(100%+10px)]"
                  } w-72 rounded-[10px] border border-studio-borderStrong bg-[#181B24] shadow-2xl overflow-hidden z-50`}
                >
                  <div className="px-3.5 py-2.5 border-b border-studio-border flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-studio-text">Recent Activity</span>
                    <button
                      type="button"
                      onClick={refreshShell}
                      className="text-[11px] text-studio-muted hover:text-studio-text"
                    >
                      Refresh
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-studio-border">
                    {reviewCount > 0 && (
                      <Link
                        href="/review"
                        onClick={() => setNotifOpen(false)}
                        className="block px-3.5 py-2.5 hover:bg-studio-panel2 transition-colors"
                      >
                        <div className="text-[12px] font-medium text-studio-text">
                          {reviewCount} video{reviewCount === 1 ? "" : "s"} awaiting review
                        </div>
                        <div className="text-[11px] text-studio-amber mt-0.5">Open Review Queue →</div>
                      </Link>
                    )}
                    {(overview?.recent_activity || []).slice(0, 6).map((act) => (
                      <div key={act.id} className="px-3.5 py-2 text-[11px]">
                        <div className="text-studio-text">{formatActivityAction(act.action)}</div>
                        <div className="text-studio-subtle mt-0.5">{formatRelativeTime(act.created_at)}</div>
                      </div>
                    ))}
                    {reviewCount === 0 && (overview?.recent_activity || []).length === 0 && (
                      <div className="px-3.5 py-6 text-center text-[12px] text-studio-subtle">
                        All caught up.
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            <Link
              href="/settings"
              prefetch
              title={collapsed ? "Studio Settings" : undefined}
              aria-label="Studio Settings"
              className={`flex items-center gap-2.5 rounded-[8px] text-[12px] font-medium transition-colors ${
                collapsed ? "justify-center py-2" : "px-2.5 py-1.5"
              } ${
                pathname.startsWith("/settings")
                  ? "bg-studio-elevated text-studio-text"
                  : "text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
              }`}
            >
              <Settings className="h-4 w-4 shrink-0" />
              {!collapsed && <span>Settings</span>}
            </Link>

            <Link
              href="/help"
              prefetch
              title={collapsed ? "Help & Guides" : undefined}
              aria-label="Help & Guides"
              className={`flex items-center gap-2.5 rounded-[8px] text-[12px] font-medium transition-colors ${
                collapsed ? "justify-center py-2" : "px-2.5 py-1.5"
              } ${
                pathname.startsWith("/help")
                  ? "bg-studio-elevated text-studio-text"
                  : "text-studio-muted hover:text-studio-text hover:bg-studio-panel2"
              }`}
            >
              <HelpCircle className="h-4 w-4 shrink-0" />
              {!collapsed && <span>Help &amp; Guides</span>}
            </Link>
          </div>
        </aside>

        {/* MOBILE TOP BAR (< md) */}
        <header className="md:hidden sticky top-0 z-40 h-13 shrink-0 bg-studio-sidebar border-b border-studio-border px-3 py-2 flex items-center justify-between gap-2">
          <Link href="/" prefetch className="flex items-center gap-2 min-w-0">
            <span className="h-7 w-7 rounded-[7px] bg-[#F4F4F6] text-[#0B0C10] flex items-center justify-center shrink-0">
              <Clapperboard className="h-3.5 w-3.5 stroke-[2.3]" />
            </span>
            <span className="text-[13px] font-semibold tracking-tight text-studio-text truncate">
              YTBAT Studio
            </span>
          </Link>
          <div className="flex items-center gap-1.5 shrink-0">
            <Link
              href="/settings"
              aria-label="Settings"
              className="h-8 w-8 rounded-[7px] text-studio-muted hover:text-studio-text flex items-center justify-center"
            >
              <Settings className="h-4 w-4" />
            </Link>
            <button
              type="button"
              onClick={() => setNewShortOpen(true)}
              className="studio-btn-primary h-8 !px-2.5 text-[12px]"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>New</span>
            </button>
          </div>
        </header>

        {/* MAIN WORKSPACE CANVAS */}
        <main
          className={
            isNleRoute
              ? "flex-1 min-w-0 lg:h-screen lg:overflow-hidden bg-studio-bg pb-16 md:pb-0"
              : "flex-1 min-w-0 min-h-screen bg-studio-bg px-4 sm:px-6 lg:px-8 py-6 pb-20 md:pb-10"
          }
        >
          {children}
        </main>

        {/* MOBILE BOTTOM NAVIGATION (< md) */}
        <nav
          aria-label="Mobile navigation"
          className="md:hidden fixed bottom-0 left-0 right-0 z-40 h-14 bg-studio-sidebar/95 backdrop-blur border-t border-studio-border grid grid-cols-5"
        >
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            const active = isNavActive(item);
            const badge = item.badgeKey === "publish" ? reviewCount : 0;
            return (
              <Link
                key={item.href}
                href={item.href}
                prefetch
                className={`relative flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium ${
                  active ? "text-studio-text" : "text-studio-subtle"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-[#B6AAFF]" : ""}`} />
                <span>{item.shortLabel}</span>
                {badge > 0 && (
                  <span className="absolute top-1.5 right-4 h-1.5 w-1.5 rounded-full bg-studio-amber" />
                )}
              </Link>
            );
          })}
          <Link
            href="/help"
            prefetch
            className={`flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium ${
              pathname.startsWith("/help") ? "text-studio-text" : "text-studio-subtle"
            }`}
          >
            <HelpCircle className="h-4 w-4" />
            <span>Help</span>
          </Link>
        </nav>

        <SwitchNicheModal
          open={nicheModalOpen}
          onClose={() => setNicheModalOpen(false)}
          onSwitched={refreshShell}
        />
        <DiscoveryWizardModal
          open={discoveryOpen}
          onClose={() => setDiscoveryOpen(false)}
          existingChannel={channel ?? null}
          onCompleted={refreshShell}
        />
        <NewShortModal
          open={newShortOpen}
          onClose={() => setNewShortOpen(false)}
          channel={channel ?? null}
          onOpenDiscovery={() => {
            setNewShortOpen(false);
            setDiscoveryOpen(true);
          }}
        />
      </div>
    </ToastProvider>
  );
}
