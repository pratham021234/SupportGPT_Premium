"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, Play, Plus, ShieldAlert } from "lucide-react";
import { SlaSubnav } from "@/components/sla/sla-subnav";
import { ActionButton } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  EscalationActionType,
  EscalationClockFilter,
  EscalationExecutionResponse,
  EscalationRuleResponse,
  EscalationTriggerType,
  SlaRuntimeStatusResponse,
  TicketPriority,
} from "@/types/tickets";

export function EscalationsView() {
  const { user } = useAuth();
  const canRead = hasAnyOrgPermission(user, ["escalations.read", "escalations.manage"]);
  const canManage = hasOrgPermission(user, "escalations.manage");

  const [rules, setRules] = useState<EscalationRuleResponse[]>([]);
  const [executions, setExecutions] = useState<EscalationExecutionResponse[]>([]);
  const [runtimeStatus, setRuntimeStatus] = useState<SlaRuntimeStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [evalMessage, setEvalMessage] = useState<string | null>(null);
  const [evaluating, setEvaluating] = useState(false);

  const [name, setName] = useState("");
  const [triggerType, setTriggerType] = useState<EscalationTriggerType>("sla_breach");
  const [clockType, setClockType] = useState<EscalationClockFilter>("any");
  const [delayMinutes, setDelayMinutes] = useState("0");
  const [actionType, setActionType] = useState<EscalationActionType>("raise_priority");
  const [targetPriority, setTargetPriority] = useState<TicketPriority>("urgent");
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      if (!canRead) return;
      setLoading(true);
      setError(null);
      try {
        const [rRes, eRes, rtRes] = await Promise.all([
          apiClient.fetchEscalationRules(signal),
          apiClient.fetchEscalationExecutions({ limit: 30 }, signal),
          apiClient.fetchSlaRuntimeStatus(signal),
        ]);
        setRules(rRes.items);
        setExecutions(eRes.items);
        setRuntimeStatus(rtRes);
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Could not load escalation rules.");
      } finally {
        setLoading(false);
      }
    },
    [canRead],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const t = window.setTimeout(() => void loadAll(ctrl.signal), 0);
    return () => {
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [loadAll]);

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.createEscalationRule({
        name: name.trim(),
        trigger_type: triggerType,
        clock_type: clockType,
        delay_minutes: triggerType === "time_after_breach" ? Number(delayMinutes || 0) : 0,
        action_type: actionType,
        target_priority: actionType === "raise_priority" ? targetPriority : null,
      });
      setName("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create escalation rule.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRunEvaluation = async () => {
    setEvaluating(true);
    setError(null);
    try {
      const res = await apiClient.evaluateEscalations();
      setEvalMessage(
        `Evaluated: ${res.warnings_triggered} warnings, ${res.breaches_detected} breaches, ${res.escalations_completed} escalations completed, ${res.escalations_failed} failed.`,
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed.");
    } finally {
      setEvaluating(false);
    }
  };

  if (!canRead) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-secondary">
        Your role does not include escalation viewing permissions.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SlaSubnav />

      {/* Truthful Background Worker & Notifier Health Banner */}
      {runtimeStatus && (
        <div className="rounded-2xl border border-line bg-surface p-4 shadow-sg-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-accent" />
              <span className="font-semibold text-ink">Background Worker & Notification Status</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize ${
                  runtimeStatus.worker_status === "healthy"
                    ? "bg-ok-soft text-ok"
                    : "bg-warn-soft text-warn"
                }`}
              >
                Worker: {runtimeStatus.worker_status.replace("_", " ")}
              </span>
              <span className="rounded-full bg-elevated px-2 py-0.5 text-[10px] text-ink-secondary">
                Redis: {runtimeStatus.redis_status}
              </span>
              <span className="rounded-full bg-elevated px-2 py-0.5 text-[10px] text-ink-secondary">
                External Notifier:{" "}
                {runtimeStatus.notification_provider_configured ? "Configured" : "Not configured"}
              </span>
            </div>
            <p className="text-ink-muted">{runtimeStatus.detail}</p>
          </div>
          {canManage && (
            <ActionButton
              type="button"
              size="sm"
              variant="outline"
              disabled={evaluating}
              onClick={() => void handleRunEvaluation()}
              className="gap-1.5 shrink-0"
            >
              <Play className="h-3.5 w-3.5" />
              <span>{evaluating ? "Evaluating..." : "Run Evaluation Now"}</span>
            </ActionButton>
          )}
        </div>
      )}

      {evalMessage && (
        <div className="rounded-xl border border-ok/30 bg-ok-soft p-3 text-xs text-ok">
          {evalMessage}
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-xl border border-danger/30 bg-danger-soft p-3 text-xs text-danger">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 space-y-5">
          <section className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-accent" />
              <span>Escalation Rules ({rules.length})</span>
            </h2>
            {loading && rules.length === 0 ? (
              <p className="text-xs text-ink-muted">Loading escalation rules...</p>
            ) : rules.length === 0 ? (
              <p className="text-xs text-ink-muted">No escalation rules configured yet.</p>
            ) : (
              <div className="space-y-2.5">
                {rules.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-line bg-canvas p-3 text-xs"
                  >
                    <div className="space-y-0.5">
                      <p className="font-semibold text-ink">
                        {r.name}{" "}
                        <span
                          className={`ml-1.5 rounded-full px-2 py-0.5 text-[10px] ${
                            r.is_active ? "bg-ok-soft text-ok" : "bg-elevated text-ink-muted"
                          }`}
                        >
                          {r.is_active ? "Active" : "Paused"}
                        </span>
                      </p>
                      <p className="text-ink-muted">
                        Trigger: {r.trigger_type} ({r.clock_type}) · Action: {r.action_type}
                        {r.target_priority ? ` -> ${r.target_priority}` : ""}
                      </p>
                    </div>
                    {canManage && (
                      <ActionButton
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          void apiClient
                            .updateEscalationRule(r.id, { is_active: !r.is_active })
                            .then(() => loadAll())
                        }
                      >
                        {r.is_active ? "Disable" : "Enable"}
                      </ActionButton>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3">
            <h2 className="text-sm font-semibold text-ink">Escalation Execution Ledger ({executions.length})</h2>
            {executions.length === 0 ? (
              <p className="text-xs text-ink-muted">No escalation executions recorded yet.</p>
            ) : (
              <div className="divide-y divide-line text-xs">
                {executions.map((ex) => (
                  <div key={ex.id} className="py-2.5 flex items-start justify-between gap-3">
                    <div>
                      <p className="font-medium text-ink">
                        <span className="font-mono text-accent mr-1.5">{ex.ticket_reference_code || ex.ticket_id}</span>
                        {ex.rule_name || ex.escalation_rule_id}
                      </p>
                      <p className="text-ink-secondary">{ex.action_summary || ex.last_error || "Pending"}</p>
                      <p className="text-[11px] text-ink-muted">
                        Attempts: {ex.attempt_count}/{ex.max_attempts}
                        {ex.next_retry_at ? ` · Next retry: ${new Date(ex.next_retry_at).toLocaleString()}` : ""}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize ${
                        ex.status === "completed"
                          ? "bg-ok-soft text-ok"
                          : ex.status === "failed"
                            ? "bg-danger-soft text-danger"
                            : "bg-elevated text-ink-muted"
                      }`}
                    >
                      {ex.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {canManage && (
          <form
            onSubmit={handleCreateRule}
            className="lg:col-span-5 rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3 text-xs h-fit"
          >
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <Plus className="h-4 w-4 text-accent" />
              <span>Create Escalation Rule</span>
            </h2>
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Rule Name *</span>
              <input
                required
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Escalate FRT Breaches"
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Trigger</span>
                <select
                  value={triggerType}
                  onChange={(e) => setTriggerType(e.target.value as EscalationTriggerType)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                >
                  <option value="sla_warning">SLA Warning</option>
                  <option value="sla_breach">SLA Breach</option>
                  <option value="time_after_breach">Time After Breach</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Clock</span>
                <select
                  value={clockType}
                  onChange={(e) => setClockType(e.target.value as EscalationClockFilter)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                >
                  <option value="any">Any Clock</option>
                  <option value="first_response">First Response</option>
                  <option value="resolution">Resolution</option>
                </select>
              </label>
            </div>
            {triggerType === "time_after_breach" && (
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Delay After Breach (min)</span>
                <input
                  type="number"
                  min={1}
                  value={delayMinutes}
                  onChange={(e) => setDelayMinutes(e.target.value)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                />
              </label>
            )}
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Action</span>
              <select
                value={actionType}
                onChange={(e) => setActionType(e.target.value as EscalationActionType)}
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              >
                <option value="raise_priority">Raise Ticket Priority</option>
                <option value="record_notification">Log Notification Event</option>
              </select>
            </label>
            {actionType === "raise_priority" && (
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Target Priority</span>
                <select
                  value={targetPriority}
                  onChange={(e) => setTargetPriority(e.target.value as TicketPriority)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                >
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>
            )}
            <ActionButton type="submit" size="sm" disabled={submitting}>
              {submitting ? "Saving Rule..." : "Save Escalation Rule"}
            </ActionButton>
          </form>
        )}
      </div>
    </div>
  );
}
