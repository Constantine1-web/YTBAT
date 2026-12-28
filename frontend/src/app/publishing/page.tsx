"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { CalendarClock, RefreshCw } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { WorkspaceHeader } from "@/components/ui/WorkspaceHeader";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { ErrorBanner } from "@/components/ui/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { YouTubeConnectionBar } from "@/components/review/YouTubeConnectionBar";
import { PublishingCalendar } from "@/components/publishing/PublishingCalendar";
import { useToast } from "@/components/ui/ToastProvider";
import type { CalendarData, CalendarEntry, PeakSlot } from "@/lib/types";

function PublishingCalendarContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const [calendar, setCalendar] = useState<CalendarData | null>(null);
  const [conn, setConn] = useState<Record<string, any> | null>(null);
  const [analysis, setAnalysis] = useState<Record<string, any> | null>(null);
  const [peakSlots, setPeakSlots] = useState<PeakSlot[]>([]);
  const [analyzing, setAnalyzing] = useState(false);
  const [applyingNiche, setApplyingNiche] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Schedule modal state for private-ready items
  const [scheduleTarget, setScheduleTarget] = useState<CalendarEntry | null>(null);
  const [scheduledAt, setScheduledAt] = useState("");
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(() => {
    apiRequest<CalendarData>("/api/v1/youtube/calendar")
      .then((c) => {
        setCalendar(c);
        setErrMsg(null);
      })
      .catch((e) => setErrMsg(e instanceof Error ? e.message : "Could not load publishing calendar."));
    apiRequest<Record<string, any>>("/api/v1/youtube/connection")
      .then((d) => {
        setConn(d);
        if (d?.latest_analysis) setAnalysis(d.latest_analysis);
      })
      .catch(() => null);
    apiRequest<PeakSlot[]>("/api/v1/analytics/peak-slots?count=4").then(setPeakSlots).catch(() => null);
  }, []);

  // Preserve YouTube OAuth callback handling on /publishing
  useEffect(() => {
    const code = searchParams.get("oauth_code");
    const state = searchParams.get("oauth_state");
    const oauthErr = searchParams.get("oauth_error");
    if (oauthErr) {
      setErrMsg(`YouTube OAuth declined or failed: ${oauthErr}`);
      router.replace("/publishing");
      return;
    }
    if (code) {
      if (!state) {
        setErrMsg("OAuth callback missing security verification state. Reconnect YouTube Channel.");
        router.replace("/publishing");
        return;
      }
      apiRequest<{ channel_title?: string; channel_id?: string; analysis?: Record<string, any> | null }>(
        "/api/v1/youtube/oauth/callback",
        { method: "POST", body: JSON.stringify({ code, state }) }
      )
        .then((res) => {
          if (res.analysis) setAnalysis(res.analysis);
          showToast(`Connected YouTube channel: ${res.channel_title || res.channel_id}`, "success");
          router.replace("/publishing");
          loadAll();
        })
        .catch((err) => {
          setErrMsg(err instanceof Error ? err.message : "OAuth exchange failed.");
          router.replace("/publishing");
        });
      return;
    }
    loadAll();
  }, [searchParams, router, loadAll, showToast]);

  const handleOpenScheduleModal = (item: CalendarEntry) => {
    setScheduleTarget(item);
    setScheduledAt(peakSlots[0]?.datetime_local_input || "");
  };

  const handleConfirmSchedule = async () => {
    if (!scheduleTarget || !scheduledAt) return;
    const dt = new Date(scheduledAt);
    if (Number.isNaN(dt.getTime()) || dt.getTime() <= Date.now() + 60_000) {
      showToast("Pick a release time at least 1 minute in the future.", "error");
      return;
    }
    setBusy(true);
    try {
      await apiRequest(`/api/v1/reviews/${scheduleTarget.production_id}/stage-two`, {
        method: "POST",
        body: JSON.stringify({
          decision: "approved",
          notes: `Scheduled from Publishing Calendar for ${dt.toISOString()}`,
        }),
      });
      await apiRequest(`/api/v1/youtube/productions/${scheduleTarget.production_id}/publish`, {
        method: "POST",
        body: JSON.stringify({ publish_at: dt.toISOString() }),
      });
      showToast(`Scheduled "${scheduleTarget.title}" for ${dt.toLocaleString()}.`, "success");
      setScheduleTarget(null);
      loadAll();
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Scheduling failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-[1440px] mx-auto space-y-5">
      <WorkspaceHeader
        eyebrow="Publishing Calendar"
        title="Plan your release schedule"
        subtitle="Track scheduled Shorts, assign drop times to processed private uploads, and see past releases across day, week, or month."
        actions={
          <>
            <Button size="sm" onClick={loadAll} icon={<RefreshCw className="h-3.5 w-3.5" />}>
              Refresh
            </Button>
            <Link href="/review" className="studio-btn-primary text-[12px]">
              Open Review Queue
            </Link>
          </>
        }
      />

      {errMsg && <ErrorBanner message={errMsg} onRetry={loadAll} onDismiss={() => setErrMsg(null)} />}

      <YouTubeConnectionBar
        conn={conn}
        analysis={analysis}
        analyzing={analyzing}
        applyingNiche={applyingNiche}
        onConnect={async () => {
          try {
            const res = await apiRequest<{ authorization_url: string }>("/api/v1/youtube/oauth/start");
            window.location.href = res.authorization_url;
          } catch (e) {
            setErrMsg(e instanceof Error ? e.message : "OAuth start failed.");
          }
        }}
        onAnalyze={async () => {
          setAnalyzing(true);
          try {
            const res = await apiRequest<Record<string, any>>("/api/v1/youtube/analyze-channel", { method: "POST" });
            setAnalysis(res);
            showToast(`Detected niche: "${res.detected_niche}".`, "success");
          } catch (e) {
            setErrMsg(e instanceof Error ? e.message : "Channel analysis failed.");
          } finally {
            setAnalyzing(false);
          }
        }}
        onApplyNiche={async (preset) => {
          setApplyingNiche(true);
          try {
            await apiRequest("/api/v1/channel/switch-niche", {
              method: "POST",
              body: JSON.stringify({ ...preset }),
            });
            showToast(`Updated niche to "${preset.niche}".`, "success");
          } catch (e) {
            setErrMsg(e instanceof Error ? e.message : "Failed to switch niche.");
          } finally {
            setApplyingNiche(false);
          }
        }}
      />

      <PublishingCalendar
        calendar={calendar}
        onSchedulePrivateItem={handleOpenScheduleModal}
      />

      <Modal
        open={Boolean(scheduleTarget)}
        onClose={() => setScheduleTarget(null)}
        title="Schedule Drop Time"
        subtitle={scheduleTarget ? `Set a public release slot for "${scheduleTarget.title}".` : ""}
      >
        <div className="space-y-4">
          {peakSlots.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-studio-subtle">
                Recommended windows
              </div>
              {peakSlots.map((slot, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setScheduledAt(slot.datetime_local_input || "")}
                  className="w-full text-left studio-subcard p-2.5 flex items-center justify-between gap-2 hover:border-studio-accent/60 transition-colors"
                >
                  <div>
                    <div className="text-[12px] font-semibold text-studio-text">{slot.label}</div>
                    <div className="text-[11px] text-studio-muted">{slot.reason}</div>
                  </div>
                  <StatusBadge tone={idx === 0 ? "green" : "blue"}>{slot.score}</StatusBadge>
                </button>
              ))}
            </div>
          )}

          <div>
            <label className="block text-[12px] font-medium text-studio-text mb-1.5">
              Manual date &amp; time
            </label>
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={(e) => setScheduledAt(e.target.value)}
              className="studio-input"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" onClick={() => setScheduleTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              loading={busy}
              onClick={handleConfirmSchedule}
              icon={<CalendarClock className="h-4 w-4" />}
            >
              Confirm Schedule
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export default function PublishingManagerPage() {
  return (
    <Suspense fallback={<div className="text-[13px] text-studio-muted p-4">Loading Publishing Calendar...</div>}>
      <PublishingCalendarContent />
    </Suspense>
  );
}
