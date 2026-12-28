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
  FolderKanban,
  HelpCircle,
  LogOut,
  MessageSquareMore,
  Plus,
  RefreshCw,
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
  badgeKey?: "review";
}

const STUDIO_NAV: NavItem[] = [
  {
    href: "/",
    label: "Editor",
    shortLabel: "Editor",
    icon: Clapperboard,
    exact: true,
    matchPrefixes: ["/studio/"],
  },
  {
    href: "/studio",
    label: "Projects",
    shortLabel: "Projects",
    icon: FolderKanban,
    exact: true,
    matchPrefixes: ["/library"],
  },
  { href: "/planner", label: "Discover", shortLabel: "Discover", icon: Compass },
  {
    href: "/review",
    label: "Review",
    shortLabel: "Review",
    icon: CheckSquare,
    badgeKey: "review",
  },
  { href: "/publishing", label: "Calendar", shortLabel: "Calendar", icon: Calendar },
  { href: "/analytics", label: "Insights", shortLabel: "Insights", icon: BarChart3 },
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

  const [channelPopoverOpen, setChannelPopoverOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [nicheModalOpen, setNicheModalOpen] = useState(false);
  const [discoveryOpen, setDiscoveryOpen] = useState(false);
  const [newShortOpen, setNewShortOpen] = useState(false);

  const notifRef = useRef<HTMLDivElement | null>(null);
  const channelRef = useRef<HTMLDivElement | null>(null);
  const autoPromptedRef = useRef(false);

  const isLoginRoute = pathname === "/login";
  const isEditorRoute = pathname === "/" || pathname.startsWith("/studio/");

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

  // Fetch once on mount / auth route change — NOT on every page switch!
  useEffect(() => {
    if (isLoginRoute) return;
    refreshShell();

    const onRefresh = () => refreshShell();
    const onOpenDiscovery = () => setDiscoveryOpen(true);
    const onOpenNewShort = () => setNewShortOpen(true);
    const onVisibility = () => {
      if (document.visibilityState === "visible") refreshShell();
    };

    window.addEventListener("ytbat:refresh", onRefresh);
    window.addEventListener("ytbat:open-discovery", onOpenDiscovery);
    window.addEventListener("ytbat:open-new-short", onOpenNewShort);
    document.addEventListener("visibilitychange", onVisibility);

    const timer = setInterval(() => {
      if (document.visibilityState === "visible") refreshShell();
    }, 30000);

    return () => {
      clearInterval(timer);
      window.removeEventListener("ytbat:refresh", onRefresh);
      window.removeEventListener("ytbat:open-discovery", onOpenDiscovery);
      window.removeEventListener("ytbat:open-new-short", onOpenNewShort);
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
    if (item.exact && pathname === item.href) return true;
    if (item.matchPrefixes && item.matchPrefixes.some((p) => pathname.startsWith(p))) return true;
    if (!item.exact && pathname.startsWith(item.href)) return true;
    return false;
  };

  const reviewCount = overview?.awaiting_approval ?? 0;
  const failedCount = overview?.failed_jobs ?? 0;
  const notifCount = failedCount + (reviewCount > 0 ? 1 : 0);
  const freeMode = (overview?.monthly_budget_usd ?? 0) === 0;
  const engineReady = health?.status === "ok";

  return (
    <ToastProvider>
      <div className="min-h-screen w-full bg-[#0E0E10] text-[#F5F5F7] flex flex-col">
        {/* Compact 48px Top Studio Bar (CapCut / VeoStudio / Descript Chrome) */}
        <header className="sticky top-0 z-40 h-12 shrink-0 bg-[#111114] border-b border-[#242429] px-2.5 sm:px-3 flex items-center justify-between gap-2">
          {/* Left: Brand + Active Channel Selector */}
          <div className="flex items-center gap-2 min-w-0">
            <Link
              href="/"
              prefetch
              className="flex items-center gap-2 shrink-0 pr-1"
              aria-label="YTBAT Studio Home"
            >
              <span className="h-7 w-7 rounded-[6px] bg-[#F5F5F7] text-[#0E0E10] flex items-center justify-center shrink-0">
                <Clapperboard className="h-3.5 w-3.5 stroke-[2.4]" />
              </span>
              <span className="hidden sm:inline text-[13px] font-semibold tracking-tight text-[#F5F5F7]">
                YTBAT
              </span>
            </Link>

            <span className="hidden sm:inline-block h-4 w-px bg-[#242429]" aria-hidden="true" />

            <div ref={channelRef} className="relative min-w-0">
              <button
                type="button"
                onClick={() => setChannelPopoverOpen((v) => !v)}
                className="flex items-center gap-1.5 rounded-[6px] px-2 py-1 text-[12px] text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#1B1B20] transition-colors max-w-[180px]"
                aria-expanded={channelPopoverOpen}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full shrink-0 ${
                    channel?.youtube_channel_id ? "bg-[#2CE5A0]" : "bg-[#F59E0B]"
                  }`}
                />
                <span className="truncate font-medium text-[#F5F5F7]">
                  {channel?.channel_name || "Set up channel"}
                </span>
                <ChevronDown className="h-3 w-3 shrink-0 text-[#71717A]" />
              </button>

              {channelPopoverOpen && (
                <div className="absolute left-0 mt-1.5 w-64 rounded-[8px] border border-[#34343D] bg-[#17171C] p-3 shadow-2xl z-50 space-y-2.5">
                  <div className="space-y-0.5">
                    <div className="text-[12px] font-semibold text-[#F5F5F7] truncate">
                      {channel?.channel_name || "No channel configured"}
                    </div>
                    <div className="text-[11px] text-[#71717A] truncate">
                      {channel?.niche || "Run Discovery Q&A to set your niche & style"}
                    </div>
                  </div>
                  <div className="border-t border-[#242429] pt-2 space-y-0.5">
                    <button
                      type="button"
                      onClick={() => {
                        setChannelPopoverOpen(false);
                        setDiscoveryOpen(true);
                      }}
                      className="w-full flex items-center gap-2 rounded-[6px] px-2 py-1.5 text-[12px] text-[#F5F5F7] hover:bg-[#23232A] transition-colors"
                    >
                      <MessageSquareMore className="h-3.5 w-3.5 text-[#A1A1AA]" />
                      <span>Channel Discovery Q&amp;A</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setChannelPopoverOpen(false);
                        setNicheModalOpen(true);
                      }}
                      className="w-full flex items-center gap-2 rounded-[6px] px-2 py-1.5 text-[12px] text-[#F5F5F7] hover:bg-[#23232A] transition-colors"
                    >
                      <RefreshCw className="h-3.5 w-3.5 text-[#A1A1AA]" />
                      <span>Switch niche</span>
                    </button>
                    <Link
                      href="/review"
                      prefetch
                      onClick={() => setChannelPopoverOpen(false)}
                      className="w-full flex items-center gap-2 rounded-[6px] px-2 py-1.5 text-[12px] text-[#F5F5F7] hover:bg-[#23232A] transition-colors"
                    >
                      <Youtube className="h-3.5 w-3.5 text-[#EF4444]" />
                      <span>{channel?.youtube_channel_id ? "YouTube connection" : "Connect YouTube"}</span>
                    </Link>
                    <Link
                      href="/settings"
                      prefetch
                      onClick={() => setChannelPopoverOpen(false)}
                      className="w-full flex items-center gap-2 rounded-[6px] px-2 py-1.5 text-[12px] text-[#F5F5F7] hover:bg-[#23232A] transition-colors"
                    >
                      <Settings className="h-3.5 w-3.5 text-[#A1A1AA]" />
                      <span>Studio settings</span>
                    </Link>
                    <button
                      type="button"
                      onClick={handleSignOut}
                      className="w-full flex items-center gap-2 rounded-[6px] px-2 py-1.5 text-[12px] text-[#EF4444] hover:bg-[#EF4444]/10 transition-colors"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      <span>Sign out</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Center: Segmented Workspace Switcher (VeoStudio style) */}
          <nav
            aria-label="Workspace switcher"
            className="hidden md:flex items-center gap-0.5 rounded-[7px] bg-[#18181D] border border-[#242429] p-0.5"
          >
            {STUDIO_NAV.map((item) => {
              const Icon = item.icon;
              const active = isNavActive(item);
              const badge = item.badgeKey === "review" ? reviewCount : 0;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  prefetch
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-[5px] text-[12px] font-medium transition-colors whitespace-nowrap ${
                    active
                      ? "bg-[#2A2A32] text-[#F5F5F7]"
                      : "text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#202026]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" />
                  <span>{item.shortLabel}</span>
                  {badge > 0 && (
                    <span className="ml-0.5 inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#F5F5F7] px-1 text-[10px] font-semibold text-[#0E0E10]">
                      {badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Right: Status Pills + Notifications + Crisp White + New Short */}
          <div className="flex items-center gap-1.5 shrink-0">
            <span
              className="hidden xl:inline-flex items-center gap-1.5 rounded-[5px] border border-[#242429] bg-[#18181D] px-2 py-1 text-[11px] font-mono text-[#A1A1AA]"
              title={engineReady ? "Local rendering engine online" : "Checking engine status"}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${engineReady ? "bg-[#2CE5A0]" : "bg-[#F59E0B]"}`}
              />
              {freeMode ? "$0 Free" : "Budget"}
            </span>

            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Notifications"
                className="relative h-7 w-7 rounded-[6px] text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-[#1B1B20] flex items-center justify-center transition-colors"
              >
                <Bell className="h-3.5 w-3.5" />
                {notifCount > 0 && (
                  <span className="absolute top-1 right-1 h-1.5 w-1.5 rounded-full bg-[#EF4444]" />
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-1.5 w-72 rounded-[8px] border border-[#34343D] bg-[#17171C] shadow-2xl overflow-hidden z-50">
                  <div className="px-3 py-2 border-b border-[#242429] flex items-center justify-between">
                    <span className="text-[12px] font-semibold text-[#F5F5F7]">Activity</span>
                    <button
                      type="button"
                      onClick={refreshShell}
                      className="text-[11px] text-[#A1A1AA] hover:text-[#F5F5F7]"
                    >
                      Refresh
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-[#242429]">
                    {reviewCount > 0 && (
                      <Link
                        href="/review"
                        onClick={() => setNotifOpen(false)}
                        className="block px-3 py-2.5 hover:bg-[#202026] transition-colors"
                      >
                        <div className="text-[12px] font-medium text-[#F5F5F7]">
                          {reviewCount} Short{reviewCount === 1 ? "" : "s"} waiting for review
                        </div>
                        <div className="text-[11px] text-[#71717A] mt-0.5">Open Review Queue →</div>
                      </Link>
                    )}
                    {(overview?.recent_activity || []).slice(0, 6).map((act) => (
                      <div key={act.id} className="px-3 py-2 text-[11px]">
                        <div className="text-[#F5F5F7]">{formatActivityAction(act.action)}</div>
                        <div className="text-[#71717A] mt-0.5">{formatRelativeTime(act.created_at)}</div>
                      </div>
                    ))}
                    {reviewCount === 0 && (overview?.recent_activity || []).length === 0 && (
                      <div className="px-3 py-5 text-center text-[12px] text-[#71717A]">All caught up.</div>
                    )}
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => setNewShortOpen(true)}
              aria-label="Create New Short"
              className="studio-btn-primary h-7 !px-2.5 !py-0 text-[12px]"
            >
              <Plus className="h-3.5 w-3.5 stroke-[2.5]" />
              <span className="hidden sm:inline">New Short</span>
            </button>
          </div>
        </header>

        {/* Body Row: Slim 56px Left Icon Dock + Full-Viewport Workspace */}
        <div className="flex flex-1 min-h-0 w-full">
          <aside
            aria-label="Studio tools"
            className="hidden md:flex sticky top-12 h-[calc(100vh-48px)] w-14 shrink-0 flex-col items-center justify-between bg-[#111114] border-r border-[#242429] py-2 overflow-visible z-30"
          >
            <div className="flex flex-col items-center gap-1 w-full px-1">
              {STUDIO_NAV.map((item) => {
                const Icon = item.icon;
                const active = isNavActive(item);
                const badge = item.badgeKey === "review" ? reviewCount : 0;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    prefetch
                    title={item.label}
                    aria-label={item.label}
                    className={`relative w-full py-1.5 rounded-[6px] flex flex-col items-center justify-center gap-0.5 transition-colors ${
                      active
                        ? "bg-[#23232A] text-[#F5F5F7]"
                        : "text-[#71717A] hover:text-[#F5F5F7] hover:bg-[#1B1B20]"
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="text-[9px] font-medium leading-none tracking-tight">
                      {item.shortLabel}
                    </span>
                    {badge > 0 && (
                      <span
                        className="absolute top-1 right-1.5 h-1.5 w-1.5 rounded-full bg-[#EF4444]"
                        aria-hidden="true"
                      />
                    )}
                  </Link>
                );
              })}
            </div>

            <div className="flex flex-col items-center gap-1 w-full px-1 pt-2 border-t border-[#242429]">
              <button
                type="button"
                onClick={() => setDiscoveryOpen(true)}
                title="Channel Discovery Q&A"
                aria-label="Channel Discovery Q&A"
                className="w-full py-1.5 rounded-[6px] flex flex-col items-center justify-center gap-0.5 text-[#71717A] hover:text-[#F5F5F7] hover:bg-[#1B1B20] transition-colors"
              >
                <MessageSquareMore className="h-4 w-4" />
                <span className="text-[9px] font-medium leading-none">Q&amp;A</span>
              </button>
              <Link
                href="/settings"
                prefetch
                title="Settings"
                aria-label="Settings"
                className={`w-full py-1.5 rounded-[6px] flex flex-col items-center justify-center gap-0.5 transition-colors ${
                  pathname.startsWith("/settings")
                    ? "bg-[#23232A] text-[#F5F5F7]"
                    : "text-[#71717A] hover:text-[#F5F5F7] hover:bg-[#1B1B20]"
                }`}
              >
                <Settings className="h-4 w-4" />
                <span className="text-[9px] font-medium leading-none">Config</span>
              </Link>
              <Link
                href="/help"
                prefetch
                title="Help & Guides"
                aria-label="Help & Guides"
                className={`w-full py-1.5 rounded-[6px] flex flex-col items-center justify-center gap-0.5 transition-colors ${
                  pathname.startsWith("/help")
                    ? "bg-[#23232A] text-[#F5F5F7]"
                    : "text-[#71717A] hover:text-[#F5F5F7] hover:bg-[#1B1B20]"
                }`}
              >
                <HelpCircle className="h-4 w-4" />
                <span className="text-[9px] font-medium leading-none">Help</span>
              </Link>
            </div>
          </aside>

          <main
            className={
              isEditorRoute
                ? "flex-1 min-w-0 lg:h-[calc(100vh-48px)] lg:overflow-hidden bg-[#0E0E10] pb-16 md:pb-0"
                : "flex-1 min-w-0 bg-[#0E0E10] px-4 sm:px-6 lg:px-8 py-5 pb-20 md:pb-8 overflow-y-auto"
            }
          >
            {children}
          </main>
        </div>

        {/* Mobile Bottom Navigation */}
        <nav
          aria-label="Mobile navigation"
          className="md:hidden fixed bottom-0 left-0 right-0 z-40 h-14 bg-[#111114]/95 backdrop-blur border-t border-[#242429] grid grid-cols-5"
        >
          {STUDIO_NAV.slice(0, 5).map((item) => {
            const Icon = item.icon;
            const active = isNavActive(item);
            const badge = item.badgeKey === "review" ? reviewCount : 0;
            return (
              <Link
                key={item.href}
                href={item.href}
                prefetch
                className={`relative flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium ${
                  active ? "text-[#F5F5F7]" : "text-[#71717A]"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{item.shortLabel}</span>
                {badge > 0 && (
                  <span className="absolute top-2 right-5 h-1.5 w-1.5 rounded-full bg-[#EF4444]" />
                )}
              </Link>
            );
          })}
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
