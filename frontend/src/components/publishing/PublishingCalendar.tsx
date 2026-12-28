"use client";

import React, { useMemo, useState } from "react";
import { Calendar as CalendarIcon, ChevronLeft, ChevronRight, ExternalLink, Sparkles } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Button } from "@/components/ui/Button";
import type { CalendarData, CalendarEntry, PeakSlot } from "@/lib/types";

type CalendarView = "day" | "week" | "month";

interface CalendarItem {
  id: string;
  date: Date;
  title: string;
  kind: "scheduled" | "published" | "peak";
  url?: string | null;
  entry?: CalendarEntry;
  slot?: PeakSlot;
}

function sameDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

function startOfWeek(d: Date): Date {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  copy.setDate(copy.getDate() - copy.getDay());
  return copy;
}

interface PublishingCalendarProps {
  calendar: CalendarData | null;
  onSchedulePrivateItem: (item: CalendarEntry) => void;
}

export function PublishingCalendar({ calendar, onSchedulePrivateItem }: PublishingCalendarProps) {
  const [view, setView] = useState<CalendarView>("month");
  const [cursor, setCursor] = useState<Date>(() => new Date());

  const items = useMemo<CalendarItem[]>(() => {
    const out: CalendarItem[] = [];
    for (const s of calendar?.scheduled || []) {
      if (!s.scheduled_publish_at) continue;
      out.push({
        id: `sched-${s.id}`,
        date: new Date(s.scheduled_publish_at),
        title: s.title,
        kind: "scheduled",
        url: s.youtube_url,
        entry: s,
      });
    }
    for (const p of calendar?.published || []) {
      const iso = p.published_at || p.scheduled_publish_at;
      if (!iso) continue;
      out.push({
        id: `pub-${p.id}`,
        date: new Date(iso),
        title: p.title,
        kind: "published",
        url: p.youtube_url,
        entry: p,
      });
    }
    for (const [idx, slot] of (calendar?.recommended_peak_slots || []).entries()) {
      const iso = slot.publish_at || slot.datetime_local_input;
      if (!iso) continue;
      const dt = new Date(iso);
      if (Number.isNaN(dt.getTime())) continue;
      out.push({
        id: `peak-${idx}`,
        date: dt,
        title: `Peak slot · ${slot.label}`,
        kind: "peak",
        slot,
      });
    }
    return out;
  }, [calendar]);

  const shift = (dir: -1 | 1) => {
    setCursor((prev) => {
      const next = new Date(prev);
      if (view === "day") next.setDate(next.getDate() + dir);
      else if (view === "week") next.setDate(next.getDate() + dir * 7);
      else next.setMonth(next.getMonth() + dir);
      return next;
    });
  };

  const monthDays = useMemo(() => {
    const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
    const start = startOfWeek(first);
    return Array.from({ length: 42 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return d;
    });
  }, [cursor]);

  const weekDays = useMemo(() => {
    const start = startOfWeek(cursor);
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return d;
    });
  }, [cursor]);

  const headerLabel =
    view === "month"
      ? cursor.toLocaleDateString(undefined, { month: "long", year: "numeric" })
      : view === "week"
        ? `${weekDays[0].toLocaleDateString(undefined, { month: "short", day: "numeric" })} – ${weekDays[6].toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}`
        : cursor.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" });

  const privateReady = calendar?.private_ready || [];
  const publishedList = calendar?.published || [];

  const renderChip = (it: CalendarItem) => {
    const cls =
      it.kind === "scheduled"
        ? "bg-[#F5F5F7]/15 border-[#F5F5F7]/35 text-[#D1C6FF]"
        : it.kind === "published"
          ? "bg-[#65D9AF]/12 border-[#65D9AF]/30 text-[#65D9AF]"
          : "bg-[#76B9F5]/12 border-[#76B9F5]/25 text-[#76B9F5]";
    const timeStr = it.date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    return (
      <div
        key={it.id}
        className={`rounded-[5px] border px-1.5 py-1 text-[10px] font-medium truncate ${cls}`}
        title={`${it.title} (${timeStr})`}
      >
        <span className="opacity-75 mr-1">{timeStr}</span>
        {it.title}
      </div>
    );
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      {/* Main Calendar Grid */}
      <section className="xl:col-span-8 studio-card overflow-hidden">
        <div className="px-4 py-3 border-b border-studio-border flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => shift(-1)}
              aria-label="Previous period"
              className="p-1.5 rounded-[6px] border border-studio-border bg-studio-panel2 text-studio-muted hover:text-studio-text"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setCursor(new Date())}
              className="studio-btn !py-1 !px-2.5 text-[11px]"
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => shift(1)}
              aria-label="Next period"
              className="p-1.5 rounded-[6px] border border-studio-border bg-studio-panel2 text-studio-muted hover:text-studio-text"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
            <h2 className="text-[14px] font-semibold text-studio-text ml-1">{headerLabel}</h2>
          </div>

          <div className="inline-flex rounded-[8px] border border-studio-border bg-studio-panel2 p-0.5">
            {(["day", "week", "month"] as const).map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => setView(v)}
                className={`rounded-[6px] px-2.5 py-1 text-[11px] font-medium capitalize transition-colors ${
                  view === v ? "bg-studio-elevated text-studio-text" : "text-studio-muted hover:text-studio-text"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
        </div>

        {/* Legend */}
        <div className="px-4 py-2 border-b border-studio-border bg-studio-panel2/30 flex flex-wrap items-center gap-3 text-[11px] text-studio-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-studio-accent" /> Scheduled
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-studio-emerald" /> Live on YouTube
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-studio-sky" /> Recommended peak window
          </span>
        </div>

        {view === "month" && (
          <div className="overflow-x-auto">
            <div className="min-w-[600px]">
              <div className="grid grid-cols-7 border-b border-studio-border text-[11px] font-semibold text-studio-subtle">
                {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
                  <div key={d} className="px-2 py-2 text-center">
                    {d}
                  </div>
                ))}
              </div>
              <div className="grid grid-cols-7 divide-x divide-y divide-studio-border">
                {monthDays.map((day) => {
                  const inMonth = day.getMonth() === cursor.getMonth();
                  const isToday = sameDay(day, new Date());
                  const dayItems = items.filter((it) => sameDay(it.date, day));
                  return (
                    <div
                      key={day.toISOString()}
                      className={`min-h-[92px] p-1.5 space-y-1 ${
                        inMonth ? "bg-studio-surface" : "bg-studio-bg/60"
                      }`}
                    >
                      <div className="flex justify-end">
                        <span
                          className={`text-[11px] font-medium h-5 w-5 rounded-full flex items-center justify-center ${
                            isToday
                              ? "bg-studio-accent text-[#0D0E13] font-bold"
                              : inMonth
                                ? "text-studio-text"
                                : "text-studio-subtle"
                          }`}
                        >
                          {day.getDate()}
                        </span>
                      </div>
                      <div className="space-y-1">{dayItems.slice(0, 3).map(renderChip)}</div>
                      {dayItems.length > 3 && (
                        <div className="text-[9px] text-studio-subtle px-1">+{dayItems.length - 3} more</div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {view === "week" && (
          <div className="overflow-x-auto">
            <div className="grid grid-cols-7 divide-x divide-studio-border min-w-[680px] min-h-[340px]">
              {weekDays.map((day) => {
                const isToday = sameDay(day, new Date());
                const dayItems = items.filter((it) => sameDay(it.date, day));
                return (
                  <div key={day.toISOString()} className="p-2.5 space-y-2">
                    <div className="text-center pb-2 border-b border-studio-border">
                      <div className="text-[10px] uppercase text-studio-subtle">
                        {day.toLocaleDateString(undefined, { weekday: "short" })}
                      </div>
                      <div
                        className={`mt-1 mx-auto h-6 w-6 rounded-full flex items-center justify-center text-[12px] font-semibold ${
                          isToday ? "bg-studio-accent text-[#0D0E13]" : "text-studio-text"
                        }`}
                      >
                        {day.getDate()}
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      {dayItems.length === 0 ? (
                        <div className="text-[10px] text-studio-subtle text-center py-4">—</div>
                      ) : (
                        dayItems.map(renderChip)
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {view === "day" && (
          <div className="p-5 space-y-3 min-h-[340px]">
            {(() => {
              const dayItems = items.filter((it) => sameDay(it.date, cursor));
              if (dayItems.length === 0) {
                return (
                  <div className="py-12 text-center space-y-1 text-[13px] text-studio-muted">
                    <CalendarIcon className="h-6 w-6 mx-auto text-studio-subtle mb-2" />
                    <p>No scheduled or published Shorts on this date.</p>
                  </div>
                );
              }
              return dayItems.map((it) => (
                <div key={it.id} className="studio-subcard p-3.5 flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        tone={it.kind === "scheduled" ? "purple" : it.kind === "published" ? "green" : "blue"}
                      >
                        {it.kind === "scheduled" ? "Scheduled" : it.kind === "published" ? "Live" : "Peak Slot"}
                      </StatusBadge>
                      <span className="text-[11px] font-mono text-studio-subtle">
                        {it.date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}
                      </span>
                    </div>
                    <div className="text-[13px] font-semibold text-studio-text mt-1">{it.title}</div>
                  </div>
                  {it.url && (
                    <a href={it.url} target="_blank" rel="noreferrer" className="studio-btn !py-1 !px-2.5 text-[11px]">
                      <span>Open</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              ));
            })()}
          </div>
        )}
      </section>

      {/* Side Panel: Private Uploads Awaiting Scheduling & Published History */}
      <aside className="xl:col-span-4 space-y-4">
        <section className="studio-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-[14px] font-semibold text-studio-text">Private · Ready to Schedule</h3>
            <StatusBadge tone="yellow">{privateReady.length}</StatusBadge>
          </div>
          {privateReady.length === 0 ? (
            <p className="text-[12px] text-studio-subtle py-2">
              No private uploads are waiting for a release slot right now.
            </p>
          ) : (
            <div className="space-y-2.5">
              {privateReady.map((item) => (
                <div key={item.id} className="studio-subcard p-3 space-y-2">
                  <div className="text-[13px] font-semibold text-studio-text truncate">{item.title}</div>
                  <div className="flex items-center justify-between gap-2 text-[11px] text-studio-muted">
                    <span>
                      {item.processing_status === "succeeded" ? "Processed · Ready" : "Processing on YouTube"}
                    </span>
                    <Button
                      variant="primary"
                      size="sm"
                      disabled={item.processing_status !== "succeeded"}
                      onClick={() => onSchedulePrivateItem(item)}
                    >
                      Schedule
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="studio-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-[14px] font-semibold text-studio-text">Published History</h3>
            <StatusBadge tone="green">{publishedList.length}</StatusBadge>
          </div>
          {publishedList.length === 0 ? (
            <p className="text-[12px] text-studio-subtle py-2">Your live Shorts will appear here.</p>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {publishedList.slice(0, 8).map((u) => (
                <div key={u.id} className="studio-subcard p-3 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[12px] font-semibold text-studio-text truncate">{u.title}</div>
                    <div className="text-[11px] text-studio-subtle">
                      {u.published_at ? new Date(u.published_at).toLocaleDateString() : "Published"}
                    </div>
                  </div>
                  {u.youtube_url && (
                    <a
                      href={u.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      aria-label={`Watch ${u.title} on YouTube`}
                      className="text-studio-emerald hover:opacity-80 shrink-0"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {calendar?.dna_summary && (
          <section className="studio-card p-4 space-y-1.5">
            <div className="text-[12px] font-semibold text-studio-text flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-studio-accent" />
              <span>Timing insight</span>
            </div>
            <p className="text-[12px] text-studio-muted leading-relaxed">{calendar.dna_summary}</p>
          </section>
        )}
      </aside>
    </div>
  );
}
