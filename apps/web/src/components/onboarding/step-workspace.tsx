"use client";

import { AlertCircle, ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, fetchWorkspaceSetup, updateWorkspaceSetup } from "@/lib/api-client";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

export function StepWorkspace() {
  const router = useRouter();
  const { user } = useAuth();
  const { refreshState } = useOnboarding();
  const canManage = hasOrgPermission(user, "organization.settings.manage");

  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [defaultLanguage, setDefaultLanguage] = useState("en");
  const [timezone, setTimezone] = useState("UTC");
  const [autoGreet, setAutoGreet] = useState(true);
  const [requireCitations, setRequireCitations] = useState(true);
  const [accentColor, setAccentColor] = useState("#1D4ED8");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const ws = await fetchWorkspaceSetup();
        if (!active) return;
        setVersion(ws.onboarding_version);
        setName(ws.name);
        setDescription(ws.description);
        setDefaultLanguage(ws.default_language);
        setTimezone(ws.timezone);
        setAutoGreet(ws.default_support_settings?.auto_greet !== false);
        setRequireCitations(ws.default_support_settings?.require_citations !== false);
        const rawAccent = ws.branding_config?.accent_color;
        if (typeof rawAccent === "string" && rawAccent.trim()) {
          setAccentColor(rawAccent);
        }
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load workspace.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (name.trim().length < 2) {
      setError("Workspace name must be at least 2 characters.");
      return;
    }
    setSaving(true);
    try {
      const updated = await updateWorkspaceSetup({
        name: name.trim(),
        description: description.trim(),
        default_language: defaultLanguage,
        timezone: timezone.trim(),
        default_support_settings: {
          auto_greet: autoGreet,
          require_citations: requireCitations,
        },
        branding_config: {
          accent_color: accentColor,
        },
        expected_version: version,
      });
      setVersion(updated.onboarding_version);
      setNotice("Default workspace saved.");
      await refreshState();
      router.push("/app/onboarding/team");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not save workspace setup.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading default workspace configuration...</span>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8"
    >
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 3 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">Workspace Setup</h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Configure your primary support workspace inside your organization boundary.
        </p>
      </div>

      {!canManage && (
        <div className="rounded-xl border border-warn/30 bg-warn/10 p-3.5 text-xs text-ink">
          Read-only view: permission <code className="font-mono">organization.settings.manage</code>{" "}
          is required to modify workspace configuration.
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

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Workspace Name *</span>
          <input
            type="text"
            disabled={!canManage}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Workspace Accent Reference</span>
          <input
            type="text"
            disabled={!canManage}
            value={accentColor}
            onChange={(e) => setAccentColor(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 font-mono text-xs text-ink disabled:opacity-65"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Default Language *</span>
          <select
            disabled={!canManage}
            value={defaultLanguage}
            onChange={(e) => setDefaultLanguage(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          >
            <option value="en">English (en)</option>
            <option value="es">Spanish (es)</option>
            <option value="fr">French (fr)</option>
            <option value="de">German (de)</option>
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Workspace Time Zone *</span>
          <input
            type="text"
            disabled={!canManage}
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>
      </div>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Workspace Description</span>
        <textarea
          rows={2}
          disabled={!canManage}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      <div className="space-y-2 rounded-xl border border-line bg-canvas p-4">
        <p className="text-xs font-semibold text-ink">Default Support Behavior</p>
        <label className="flex items-center gap-2.5 text-xs text-ink-secondary">
          <input
            type="checkbox"
            disabled={!canManage}
            checked={autoGreet}
            onChange={(e) => setAutoGreet(e.target.checked)}
            className="h-4 w-4 rounded border-line-strong text-accent"
          />
          <span>Display workspace welcome greeting when a customer starts a session</span>
        </label>
        <label className="flex items-center gap-2.5 text-xs text-ink-secondary">
          <input
            type="checkbox"
            disabled={!canManage}
            checked={requireCitations}
            onChange={(e) => setRequireCitations(e.target.checked)}
            className="h-4 w-4 rounded border-line-strong text-accent"
          />
          <span>Require knowledge-source citation verification before answering</span>
        </label>
      </div>

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="submit" disabled={!canManage || saving}>
          <span>{saving ? "Saving..." : "Save & Continue"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </form>
  );
}
