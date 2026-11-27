"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Calculator, CheckCircle2, Plus, Timer } from "lucide-react";
import { SlaSubnav } from "@/components/sla/sla-subnav";
import { ActionButton } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  BusinessCalendarResponse,
  SlaDeadlinePreviewResponse,
  SlaPolicyResponse,
  SlaReopenMode,
  SlaTimingMode,
  TicketPriority,
} from "@/types/tickets";

export function SlaPoliciesView() {
  const { user } = useAuth();
  const canRead = hasAnyOrgPermission(user, ["sla.read", "sla.manage"]);
  const canManage = hasOrgPermission(user, "sla.manage");

  const [policies, setPolicies] = useState<SlaPolicyResponse[]>([]);
  const [calendars, setCalendars] = useState<BusinessCalendarResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create Policy Form
  const [name, setName] = useState("");
  const [priority, setPriority] = useState<TicketPriority | "">("");
  const [category, setCategory] = useState("");
  const [frtMinutes, setFrtMinutes] = useState("60");
  const [resMinutes, setResMinutes] = useState("480");
  const [warningPct, setWarningPct] = useState("80");
  const [timingMode, setTimingMode] = useState<SlaTimingMode>("business_hours");
  const [calendarId, setCalendarId] = useState("");
  const [pausePending, setPausePending] = useState(true);
  const [pauseOnHold, setPauseOnHold] = useState(true);
  const [reopenMode, setReopenMode] = useState<SlaReopenMode>("restart_resolution");
  const [submitting, setSubmitting] = useState(false);

  // Live Simulator
  const [previewPriority, setPreviewPriority] = useState<TicketPriority>("medium");
  const [previewCategory, setPreviewCategory] = useState("");
  const [previewResult, setPreviewResult] = useState<SlaDeadlinePreviewResponse | null>(null);
  const [simulating, setSimulating] = useState(false);

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      if (!canRead) return;
      setLoading(true);
      setError(null);
      try {
        const [pRes, cRes] = await Promise.all([
          apiClient.fetchSlaPolicies(signal),
          apiClient.fetchSlaCalendars(signal),
        ]);
        setPolicies(pRes.items);
        setCalendars(cRes.items);
        if (cRes.items.length > 0 && !calendarId) {
          const def = cRes.items.find((c) => c.is_default) ?? cRes.items[0]!;
          setCalendarId(def.id);
        }
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Could not load SLA configuration.");
      } finally {
        setLoading(false);
      }
    },
    [canRead, calendarId],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const t = window.setTimeout(() => void loadAll(ctrl.signal), 0);
    return () => {
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [loadAll]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiClient.createSlaPolicy({
        name: name.trim(),
        priority: priority || null,
        category: category.trim() || null,
        first_response_minutes: frtMinutes ? Number(frtMinutes) : null,
        resolution_minutes: Number(resMinutes),
        warning_threshold_percent: Number(warningPct),
        timing_mode: timingMode,
        pause_on_pending: pausePending,
        pause_on_on_hold: pauseOnHold,
        reopen_sla_mode: reopenMode,
        calendar_id: timingMode === "business_hours" && calendarId ? calendarId : null,
      });
      setName("");
      setCategory("");
      setNotice("SLA policy saved.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save SLA policy.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleActive = async (pol: SlaPolicyResponse) => {
    setError(null);
    try {
      await apiClient.updateSlaPolicy(pol.id, { is_active: !pol.is_active });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update policy.");
    }
  };

  const handlePreview = async () => {
    setSimulating(true);
    setError(null);
    try {
      const res = await apiClient.previewSlaDeadlines({
        priority: previewPriority,
        category: previewCategory.trim() || null,
        calendar_id: calendarId || null,
      });
      setPreviewResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not simulate SLA deadlines.");
    } finally {
      setSimulating(false);
    }
  };

  if (!canRead) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-secondary">
        Your role does not include SLA viewing permissions.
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
      {notice && (
        <div className="rounded-xl border border-ok/30 bg-ok-soft p-3 text-xs text-ok flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4" />
          <span>{notice}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Policies Table + Create Form */}
        <div className="lg:col-span-8 space-y-5">
          <section className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <Timer className="h-4 w-4 text-accent" />
              <span>Configured SLA Policies ({policies.length})</span>
            </h2>

            {loading && policies.length === 0 ? (
              <p className="text-xs text-ink-muted">Loading SLA policies...</p>
            ) : policies.length === 0 ? (
              <p className="text-xs text-ink-muted">
                No SLA policies configured yet. Create a Business Hours Calendar first if using business-hours mode.
              </p>
            ) : (
              <div className="space-y-2.5">
                {policies.map((pol) => (
                  <div
                    key={pol.id}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-line bg-canvas p-3.5 text-xs"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-ink">{pol.name}</span>
                        <span className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                          v{pol.policy_version}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            pol.is_active ? "bg-ok-soft text-ok" : "bg-elevated text-ink-muted"
                          }`}
                        >
                          {pol.is_active ? "Active" : "Paused"}
                        </span>
                      </div>
                      <p className="text-ink-secondary">
                        Match: {pol.priority ? `Priority=${pol.priority}` : "Any priority"} ·{" "}
                        {pol.category ? `Category=${pol.category}` : "Any category"}
                      </p>
                      <p className="text-[11px] text-ink-muted">
                        FRT: {pol.first_response_minutes ? `${pol.first_response_minutes}m` : "None"} ·
                        Resolution: {pol.resolution_minutes}m · Warn @ {pol.warning_threshold_percent}% ·{" "}
                        {pol.timing_mode === "business_hours"
                          ? `Business (${pol.calendar_name || "Default Calendar"})`
                          : "24x7 Calendar"}
                      </p>
                    </div>
                    {canManage && (
                      <ActionButton
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => void handleToggleActive(pol)}
                      >
                        {pol.is_active ? "Disable" : "Enable"}
                      </ActionButton>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {canManage && (
            <form
              onSubmit={handleCreate}
              className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-4 text-xs"
            >
              <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
                <Plus className="h-4 w-4 text-accent" />
                <span>Create SLA Policy</span>
              </h2>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <label className="flex flex-col gap-1 sm:col-span-1">
                  <span className="font-medium text-ink-secondary">Policy Name *</span>
                  <input
                    required
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Enterprise Urgent SLA"
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Priority Scope</span>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as TicketPriority | "")}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  >
                    <option value="">All Priorities (Fallback)</option>
                    <option value="urgent">Urgent</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Category Scope</span>
                  <input
                    type="text"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="Optional (e.g. billing)"
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                </label>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">First Response (min)</span>
                  <input
                    type="number"
                    min={1}
                    value={frtMinutes}
                    onChange={(e) => setFrtMinutes(e.target.value)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Resolution (min) *</span>
                  <input
                    required
                    type="number"
                    min={1}
                    value={resMinutes}
                    onChange={(e) => setResMinutes(e.target.value)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Warning %</span>
                  <input
                    required
                    type="number"
                    min={1}
                    max={99}
                    value={warningPct}
                    onChange={(e) => setWarningPct(e.target.value)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Timing Mode</span>
                  <select
                    value={timingMode}
                    onChange={(e) => setTimingMode(e.target.value as SlaTimingMode)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  >
                    <option value="business_hours">Business Hours</option>
                    <option value="calendar_hours">24x7 Calendar</option>
                  </select>
                </label>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {timingMode === "business_hours" && (
                  <label className="flex flex-col gap-1">
                    <span className="font-medium text-ink-secondary">Business Calendar *</span>
                    <select
                      required
                      value={calendarId}
                      onChange={(e) => setCalendarId(e.target.value)}
                      className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                    >
                      {calendars.length === 0 ? (
                        <option value="">Create a Business Calendar first</option>
                      ) : (
                        calendars.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name} ({c.timezone})
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                )}

                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">On Ticket Reopen</span>
                  <select
                    value={reopenMode}
                    onChange={(e) => setReopenMode(e.target.value as SlaReopenMode)}
                    className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                  >
                    <option value="restart_resolution">Start Fresh Resolution Cycle</option>
                    <option value="continue_paused">Continue Remaining Time</option>
                  </select>
                </label>
              </div>

              <div className="flex flex-wrap gap-4">
                <label className="inline-flex items-center gap-2 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={pausePending}
                    onChange={(e) => setPausePending(e.target.checked)}
                  />
                  <span>Pause clock on Pending</span>
                </label>
                <label className="inline-flex items-center gap-2 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={pauseOnHold}
                    onChange={(e) => setPauseOnHold(e.target.checked)}
                  />
                  <span>Pause clock on On Hold</span>
                </label>
              </div>

              <ActionButton type="submit" size="sm" disabled={submitting}>
                {submitting ? "Saving Policy..." : "Save SLA Policy"}
              </ActionButton>
            </form>
          )}
        </div>

        {/* SLA Deadline Simulator */}
        <aside className="lg:col-span-4 rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3.5 text-xs h-fit">
          <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
            <Calculator className="h-4 w-4 text-accent" />
            <span>SLA Deadline Simulator</span>
          </h2>
          <p className="text-ink-muted">
            Test which policy matches and calculate exact warning & breach timestamps in UTC and calendar local time.
          </p>

          <label className="flex flex-col gap-1">
            <span className="font-medium text-ink-secondary">Ticket Priority</span>
            <select
              value={previewPriority}
              onChange={(e) => setPreviewPriority(e.target.value as TicketPriority)}
              className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-medium text-ink-secondary">Category (Optional)</span>
            <input
              type="text"
              value={previewCategory}
              onChange={(e) => setPreviewCategory(e.target.value)}
              placeholder="e.g. billing"
              className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
            />
          </label>

          <ActionButton
            type="button"
            size="sm"
            variant="outline"
            className="w-full"
            disabled={simulating}
            onClick={() => void handlePreview()}
          >
            {simulating ? "Calculating..." : "Simulate Deadlines"}
          </ActionButton>

          {previewResult && (
            <div className="rounded-xl border border-line bg-canvas p-3 space-y-1.5">
              <p className="font-semibold text-ink">
                Matched: {previewResult.matched_policy_name || "Ad-hoc default target"}
              </p>
              <p className="text-ink-muted">
                Mode: {previewResult.timing_mode} ({previewResult.calendar_timezone})
              </p>
              {previewResult.first_response_due_at && (
                <p className="font-mono text-[11px] text-ink-secondary">
                  FRT Due: {new Date(previewResult.first_response_due_at).toLocaleString()}
                </p>
              )}
              <p className="font-mono text-[11px] text-ink-secondary">
                Resolution Warn: {new Date(previewResult.resolution_warning_at).toLocaleString()}
              </p>
              <p className="font-mono text-[11px] font-semibold text-ink">
                Resolution Due: {new Date(previewResult.resolution_due_at).toLocaleString()}
              </p>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
