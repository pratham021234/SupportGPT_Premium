"use client";

import { AlertCircle, ArrowRight, CheckCircle2, Headset, Loader2, ShieldAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  fetchHumanSupportConfig,
  updateHumanSupportConfig,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

const TRIGGER_OPTIONS = [
  { key: "low_evidence", label: "Insufficient verified knowledge evidence" },
  { key: "customer_request", label: "Customer requests human representative" },
  { key: "billing_or_account_risk", label: "Account access, refund, or billing sensitivity" },
];

export function StepHumanSupport() {
  const router = useRouter();
  const { user } = useAuth();
  const { refreshState } = useOnboarding();
  const canManage = hasOrgPermission(user, "organization.settings.manage");

  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [activeAgentsCount, setActiveAgentsCount] = useState(0);

  const [supportMode, setSupportMode] = useState<
    "ai_only" | "ai_with_human_handoff" | "human_only"
  >("ai_with_human_handoff");
  const [availabilityStatus, setAvailabilityStatus] = useState<
    "unconfigured" | "configured_business_hours" | "offline"
  >("configured_business_hours");
  const [supportEmail, setSupportEmail] = useState("");
  const [contactInstructions, setContactInstructions] = useState(
    "Escalations create a follow-up thread monitored by your support team during business hours.",
  );
  const [escalationMessage, setEscalationMessage] = useState(
    "We are transferring your inquiry to a human support specialist who will respond as soon as possible.",
  );
  const [triggers, setTriggers] = useState<Set<string>>(
    new Set(["low_evidence", "customer_request"]),
  );
  const [timezone, setTimezone] = useState("UTC");
  const [hoursStart, setHoursStart] = useState("09:00");
  const [hoursEnd, setHoursEnd] = useState("17:00");
  const [assignmentMode, setAssignmentMode] = useState<"unassigned_queue" | "round_robin_future">(
    "unassigned_queue",
  );

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const resp = await fetchHumanSupportConfig();
        if (!active) return;
        setVersion(resp.onboarding_version);
        setActiveAgentsCount(resp.active_support_agents_count);
        if (resp.config) {
          const cfg = resp.config;
          setSupportMode(cfg.support_mode);
          setAvailabilityStatus(cfg.availability_status);
          setSupportEmail(cfg.support_email ?? "");
          setContactInstructions(cfg.contact_instructions);
          setEscalationMessage(cfg.default_escalation_message);
          setTriggers(new Set(cfg.escalation_triggers));
          setTimezone(cfg.timezone);
          setAssignmentMode(cfg.assignment_mode);
          if (typeof cfg.business_hours?.start === "string")
            setHoursStart(cfg.business_hours.start);
          if (typeof cfg.business_hours?.end === "string") setHoursEnd(cfg.business_hours.end);
        }
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Failed to load human support configuration.",
        );
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, []);

  const toggleTrigger = (key: string) => {
    setTriggers((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSaving(true);
    try {
      const humanEnabled = supportMode !== "ai_only";
      const resp = await updateHumanSupportConfig({
        support_mode: supportMode,
        human_support_enabled: humanEnabled,
        availability_status: humanEnabled ? availabilityStatus : "offline",
        support_email: supportEmail.trim() ? supportEmail.trim() : null,
        contact_instructions: contactInstructions.trim(),
        default_escalation_message: escalationMessage.trim(),
        escalation_triggers: Array.from(triggers),
        timezone: timezone.trim(),
        business_hours: {
          days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
          start: hoursStart,
          end: hoursEnd,
        },
        assignment_mode: assignmentMode,
        expected_version: version,
      });
      setVersion(resp.onboarding_version);
      setNotice("Human support settings saved.");
      await refreshState();
      router.push("/app/onboarding/widget");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Could not save human support configuration.",
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading human support settings...</span>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8"
    >
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 8 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          Human Support & Handoff Configuration
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Define whether your workspace operates AI-only, AI with human escalation, or human-only
          support workflows.
        </p>
      </div>

      {activeAgentsCount === 0 && supportMode !== "ai_only" && (
        <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn/10 p-4 text-xs text-ink">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            <strong>No active Support Agent or Support Manager roles assigned yet:</strong>{" "}
            customers will receive your escalation instructions instead of live chat pickup until
            team members are assigned support roles.
          </span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-xl border border-ok/30 bg-ok/10 p-3 text-xs text-ok">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-3">
        {[
          {
            value: "ai_only" as const,
            title: "AI-Only Support",
            desc: "AI responds autonomously and points unresolved queries to email instructions.",
          },
          {
            value: "ai_with_human_handoff" as const,
            title: "AI + Human Handoff",
            desc: "Grounded AI resolves Tier 1 while escalating complex inquiries to human agents.",
          },
          {
            value: "human_only" as const,
            title: "Human-Only Support",
            desc: "Disable autonomous AI replies and route conversations to human team members.",
          },
        ].map((opt) => (
          <button
            key={opt.value}
            type="button"
            disabled={!canManage}
            onClick={() => setSupportMode(opt.value)}
            className={cn(
              "rounded-xl border p-4 text-left transition-colors",
              supportMode === opt.value
                ? "border-accent bg-accent-soft/45"
                : "border-line bg-canvas",
              !canManage && "cursor-not-allowed opacity-70",
            )}
          >
            <p className="text-sm font-semibold text-ink">{opt.title}</p>
            <p className="mt-1 text-xs leading-relaxed text-ink-secondary">{opt.desc}</p>
          </button>
        ))}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Support Availability State</span>
          <select
            disabled={!canManage || supportMode === "ai_only"}
            value={availabilityStatus}
            onChange={(e) =>
              setAvailabilityStatus(
                e.target.value as "unconfigured" | "configured_business_hours" | "offline",
              )
            }
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-55"
          >
            <option value="configured_business_hours">Configured Business Hours</option>
            <option value="unconfigured">Availability Schedule Pending</option>
            <option value="offline">Offline / Async Email Follow-Up</option>
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Support Routing Email</span>
          <input
            type="email"
            disabled={!canManage}
            value={supportEmail}
            onChange={(e) => setSupportEmail(e.target.value)}
            placeholder="team@company.com"
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Support Time Zone</span>
          <input
            type="text"
            disabled={!canManage}
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>

        <div className="grid grid-cols-2 gap-2">
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-ink">Hours Start</span>
            <input
              type="time"
              disabled={!canManage}
              value={hoursStart}
              onChange={(e) => setHoursStart(e.target.value)}
              className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-xs text-ink"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-ink">Hours End</span>
            <input
              type="time"
              disabled={!canManage}
              value={hoursEnd}
              onChange={(e) => setHoursEnd(e.target.value)}
              className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-xs text-ink"
            />
          </label>
        </div>
      </div>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Default Escalation Message *</span>
        <textarea
          rows={2}
          required
          disabled={!canManage}
          value={escalationMessage}
          onChange={(e) => setEscalationMessage(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Customer Contact Instructions</span>
        <textarea
          rows={2}
          disabled={!canManage}
          value={contactInstructions}
          onChange={(e) => setContactInstructions(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      <div className="space-y-2 rounded-xl border border-line bg-canvas p-4">
        <p className="text-xs font-semibold text-ink">Escalation Triggers</p>
        <div className="grid gap-2 sm:grid-cols-2">
          {TRIGGER_OPTIONS.map((t) => (
            <label key={t.key} className="flex items-center gap-2 text-xs text-ink-secondary">
              <input
                type="checkbox"
                disabled={!canManage}
                checked={triggers.has(t.key)}
                onChange={() => toggleTrigger(t.key)}
                className="h-4 w-4 rounded border-line-strong text-accent"
              />
              <span>{t.label}</span>
            </label>
          ))}
        </div>
      </div>

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="submit" disabled={!canManage || saving}>
          <Headset className="h-4 w-4" aria-hidden="true" />
          <span>{saving ? "Saving..." : "Save & Continue"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </form>
  );
}
