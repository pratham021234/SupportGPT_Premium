"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CalendarDays, Plus, Trash2 } from "lucide-react";
import { SlaSubnav } from "@/components/sla/sla-subnav";
import { ActionButton } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { BusinessCalendarResponse, WorkingInterval } from "@/types/tickets";

const DAY_LABELS: Record<string, string> = {
  "0": "Monday",
  "1": "Tuesday",
  "2": "Wednesday",
  "3": "Thursday",
  "4": "Friday",
  "5": "Saturday",
  "6": "Sunday",
};

function defaultWeekdaySchedule(): Record<string, WorkingInterval[]> {
  return {
    "0": [{ start: "09:00", end: "17:00" }],
    "1": [{ start: "09:00", end: "17:00" }],
    "2": [{ start: "09:00", end: "17:00" }],
    "3": [{ start: "09:00", end: "17:00" }],
    "4": [{ start: "09:00", end: "17:00" }],
    "5": [],
    "6": [],
  };
}

export function SlaCalendarsView() {
  const { user } = useAuth();
  const canRead = hasAnyOrgPermission(user, ["sla.read", "sla.manage"]);
  const canManage = hasOrgPermission(user, "sla.manage");

  const [calendars, setCalendars] = useState<BusinessCalendarResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState("America/New_York");
  const [isDefault, setIsDefault] = useState(true);
  const [startHour, setStartHour] = useState("09:00");
  const [endHour, setEndHour] = useState("17:00");
  const [includeWeekends, setIncludeWeekends] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [holidayCalId, setHolidayCalId] = useState("");
  const [holidayDate, setHolidayDate] = useState("");
  const [holidayName, setHolidayName] = useState("");

  const loadCalendars = useCallback(
    async (signal?: AbortSignal) => {
      if (!canRead) return;
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.fetchSlaCalendars(signal);
        setCalendars(res.items);
        if (res.items.length > 0 && !holidayCalId) {
          setHolidayCalId(res.items[0]!.id);
        }
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Could not load calendars.");
      } finally {
        setLoading(false);
      }
    },
    [canRead, holidayCalId],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const t = window.setTimeout(() => void loadCalendars(ctrl.signal), 0);
    return () => {
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [loadCalendars]);

  const handleCreateCalendar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const sched = defaultWeekdaySchedule();
      const iv = [{ start: startHour, end: endHour }];
      for (const d of ["0", "1", "2", "3", "4"]) sched[d] = iv;
      if (includeWeekends) {
        sched["5"] = iv;
        sched["6"] = iv;
      }
      await apiClient.createSlaCalendar({
        name: name.trim(),
        timezone: timezone.trim(),
        is_default: isDefault,
        weekly_schedule: sched,
      });
      setName("");
      await loadCalendars();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save calendar.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddHoliday = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!holidayCalId || !holidayDate || !holidayName.trim()) return;
    setError(null);
    try {
      await apiClient.addCalendarHoliday(holidayCalId, {
        holiday_date: holidayDate,
        name: holidayName.trim(),
        is_closed: true,
      });
      setHolidayDate("");
      setHolidayName("");
      await loadCalendars();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add holiday.");
    }
  };

  if (!canRead) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-secondary">
        Your role does not include business calendar viewing permissions.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SlaSubnav />

      {error && (
        <div role="alert" className="rounded-xl border border-danger/30 bg-danger-soft p-3 text-xs text-danger">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 space-y-4">
          <section className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <CalendarDays className="h-4 w-4 text-accent" />
              <span>Business Hours Calendars ({calendars.length})</span>
            </h2>

            {loading && calendars.length === 0 ? (
              <p className="text-xs text-ink-muted">Loading calendars...</p>
            ) : calendars.length === 0 ? (
              <p className="text-xs text-ink-muted">No custom business calendars configured yet.</p>
            ) : (
              <div className="space-y-3">
                {calendars.map((cal) => (
                  <div key={cal.id} className="rounded-xl border border-line bg-canvas p-3.5 text-xs space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-ink">{cal.name}</span>
                        <span className="ml-2 font-mono text-[11px] text-ink-muted">{cal.timezone}</span>
                      </div>
                      {cal.is_default && (
                        <span className="rounded-full bg-accent/10 px-2 py-0.5 text-[10px] font-semibold text-accent">
                          Default
                        </span>
                      )}
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 text-[11px] text-ink-secondary">
                      {Object.entries(DAY_LABELS).map(([k, label]) => {
                        const ivs = cal.weekly_schedule[k] ?? [];
                        return (
                          <div key={k} className="rounded border border-line/70 bg-surface px-2 py-1">
                            <span className="font-medium">{label.slice(0, 3)}: </span>
                            {ivs.length === 0 ? "Closed" : ivs.map((i) => `${i.start}-${i.end}`).join(", ")}
                          </div>
                        );
                      })}
                    </div>

                    {cal.holidays.length > 0 && (
                      <div className="pt-1.5 border-t border-line/70 space-y-1">
                        <p className="text-[11px] font-medium text-ink-muted">Holidays:</p>
                        {cal.holidays.map((h) => (
                          <div key={h.id} className="flex items-center justify-between text-[11px]">
                            <span>
                              <span className="font-mono">{h.holiday_date}</span> — {h.name} (Closed)
                            </span>
                            {canManage && (
                              <button
                                type="button"
                                aria-label={`Delete holiday ${h.name}`}
                                onClick={() =>
                                  void apiClient.deleteCalendarHoliday(cal.id, h.id).then(() => loadCalendars())
                                }
                                className="text-ink-muted hover:text-danger"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {canManage && (
          <div className="lg:col-span-5 space-y-4 text-xs">
            <form
              onSubmit={handleCreateCalendar}
              className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3"
            >
              <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
                <Plus className="h-4 w-4 text-accent" />
                <span>Create Business Calendar</span>
              </h2>
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Calendar Name *</span>
                <input
                  required
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. US Eastern Support"
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">IANA Timezone *</span>
                <input
                  required
                  type="text"
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  placeholder="America/New_York"
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 font-mono text-ink"
                />
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Open (HH:MM)</span>
                  <input
                    required
                    type="text"
                    value={startHour}
                    onChange={(e) => setStartHour(e.target.value)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 font-mono text-ink"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Close (HH:MM)</span>
                  <input
                    required
                    type="text"
                    value={endHour}
                    onChange={(e) => setEndHour(e.target.value)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 font-mono text-ink"
                  />
                </label>
              </div>
              <label className="inline-flex items-center gap-2 text-ink-secondary">
                <input
                  type="checkbox"
                  checked={includeWeekends}
                  onChange={(e) => setIncludeWeekends(e.target.checked)}
                />
                <span>Include Saturday & Sunday</span>
              </label>
              <label className="inline-flex items-center gap-2 text-ink-secondary ml-4">
                <input
                  type="checkbox"
                  checked={isDefault}
                  onChange={(e) => setIsDefault(e.target.checked)}
                />
                <span>Set as Default</span>
              </label>
              <div>
                <ActionButton type="submit" size="sm" disabled={submitting}>
                  {submitting ? "Creating..." : "Create Calendar"}
                </ActionButton>
              </div>
            </form>

            {calendars.length > 0 && (
              <form
                onSubmit={handleAddHoliday}
                className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3"
              >
                <h2 className="text-sm font-semibold text-ink">Add Holiday Closure</h2>
                <select
                  aria-label="Target calendar"
                  value={holidayCalId}
                  onChange={(e) => setHolidayCalId(e.target.value)}
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                >
                  {calendars.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    required
                    type="date"
                    aria-label="Holiday date"
                    value={holidayDate}
                    onChange={(e) => setHolidayDate(e.target.value)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                  <input
                    required
                    type="text"
                    aria-label="Holiday name"
                    value={holidayName}
                    onChange={(e) => setHolidayName(e.target.value)}
                    placeholder="Holiday name"
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                </div>
                <ActionButton type="submit" size="sm" variant="outline">
                  Add Holiday
                </ActionButton>
              </form>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
