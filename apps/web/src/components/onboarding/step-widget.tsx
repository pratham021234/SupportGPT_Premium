"use client";

import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  MessageSquare,
  Palette,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, fetchWidgetConfig, updateWidgetConfig } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

export function StepWidget() {
  const router = useRouter();
  const { user } = useAuth();
  const { refreshState } = useOnboarding();
  const canManage = hasOrgPermission(user, "organization.settings.manage");

  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [displayName, setDisplayName] = useState("SupportGPT Help");
  const [primaryColor, setPrimaryColor] = useState("#1D4ED8");
  const [launcherPosition, setLauncherPosition] = useState<"bottom-right" | "bottom-left">(
    "bottom-right",
  );
  const [greetingMessage, setGreetingMessage] = useState(
    "Hi there! How can our support team assist you today?",
  );
  const [avatarInitial, setAvatarInitial] = useState("S");
  const [appearance, setAppearance] = useState<"light" | "dark" | "system">("light");
  const [suggestionsInput, setSuggestionsInput] = useState(
    "Reset workspace password\nBilling & invoice details",
  );
  const [language, setLanguage] = useState("en");
  const [enabled, setEnabled] = useState(true);
  const [domainsInput, setDomainsInput] = useState("");

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const resp = await fetchWidgetConfig();
        if (!active) return;
        setVersion(resp.onboarding_version);
        if (resp.config) {
          const cfg = resp.config;
          setDisplayName(cfg.display_name);
          setPrimaryColor(cfg.primary_color);
          setLauncherPosition(cfg.launcher_position);
          setGreetingMessage(cfg.greeting_message);
          setAvatarInitial(cfg.assistant_avatar_initial);
          setAppearance(cfg.appearance);
          setSuggestionsInput(cfg.welcome_suggestions.join("\n"));
          setLanguage(cfg.language);
          setEnabled(cfg.enabled);
          setDomainsInput(cfg.allowed_domains.join("\n"));
        }
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError ? err.message : "Failed to load widget customization.",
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

  const parsedSuggestions = suggestionsInput
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 4);

  const parsedDomains = domainsInput
    .split(/[\s,]+/)
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSaving(true);
    try {
      const resp = await updateWidgetConfig({
        display_name: displayName.trim(),
        primary_color: primaryColor.trim(),
        launcher_position: launcherPosition,
        greeting_message: greetingMessage.trim(),
        assistant_avatar_initial: avatarInitial.trim() || "S",
        appearance,
        welcome_suggestions: parsedSuggestions,
        language,
        enabled,
        allowed_domains: parsedDomains,
        expected_version: version,
      });
      setVersion(resp.onboarding_version);
      setNotice("Widget customization saved.");
      await refreshState();
      router.push("/app/onboarding/test-agent");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to save widget configuration.",
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading widget settings...</span>
      </div>
    );
  }

  const darkPreview = appearance === "dark";

  return (
    <form
      onSubmit={handleSubmit}
      className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8"
    >
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 9 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          Chat Widget Customization
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Style your customer chat launcher and inspect the live preview using your saved schema.
        </p>
      </div>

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

      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Widget Display Name *</span>
              <input
                type="text"
                required
                disabled={!canManage}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Avatar Initial (1–4 chars)</span>
              <input
                type="text"
                maxLength={4}
                disabled={!canManage}
                value={avatarInitial}
                onChange={(e) => setAvatarInitial(e.target.value)}
                className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Primary Brand Color (Hex)</span>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  disabled={!canManage}
                  value={/^#[0-9A-Fa-f]{6}$/.test(primaryColor) ? primaryColor : "#1D4ED8"}
                  onChange={(e) => setPrimaryColor(e.target.value.toUpperCase())}
                  aria-label="Color picker"
                  className="h-10 w-12 cursor-pointer rounded-lg border border-line-strong bg-canvas p-1"
                />
                <input
                  type="text"
                  disabled={!canManage}
                  value={primaryColor}
                  onChange={(e) => setPrimaryColor(e.target.value)}
                  className="h-10 flex-1 rounded-xl border border-line-strong bg-canvas px-3 font-mono text-xs text-ink"
                />
              </div>
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Appearance Theme</span>
              <select
                disabled={!canManage}
                value={appearance}
                onChange={(e) => setAppearance(e.target.value as "light" | "dark" | "system")}
                className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
              >
                <option value="light">Light</option>
                <option value="dark">Dark</option>
                <option value="system">System Adaptive</option>
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Launcher Position</span>
              <select
                disabled={!canManage}
                value={launcherPosition}
                onChange={(e) =>
                  setLauncherPosition(e.target.value as "bottom-right" | "bottom-left")
                }
                className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
              >
                <option value="bottom-right">Bottom Right</option>
                <option value="bottom-left">Bottom Left</option>
              </select>
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Widget Language</span>
              <select
                disabled={!canManage}
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
              >
                <option value="en">English (en)</option>
                <option value="es">Spanish (es)</option>
                <option value="fr">French (fr)</option>
              </select>
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-ink">Greeting Message *</span>
            <textarea
              rows={2}
              required
              disabled={!canManage}
              value={greetingMessage}
              onChange={(e) => setGreetingMessage(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink"
            />
          </label>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-ink">Welcome Suggestions (one per line)</span>
            <textarea
              rows={2}
              disabled={!canManage}
              value={suggestionsInput}
              onChange={(e) => setSuggestionsInput(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-xs text-ink"
            />
          </label>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-ink">Allowed Domains (one per line)</span>
            <textarea
              rows={2}
              disabled={!canManage}
              value={domainsInput}
              onChange={(e) => setDomainsInput(e.target.value)}
              placeholder="app.company.com"
              className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 font-mono text-xs text-ink"
            />
          </label>

          <label className="flex items-center gap-2.5 text-xs font-medium text-ink">
            <input
              type="checkbox"
              disabled={!canManage}
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
              className="h-4 w-4 rounded border-line-strong text-accent"
            />
            <span>Widget enabled when public runtime is deployed</span>
          </label>
        </div>

        <div
          aria-label="Live widget preview"
          className="flex flex-col justify-between rounded-2xl border border-line bg-elevated p-5"
        >
          <div className="mb-3 flex items-center justify-between text-xs text-ink-secondary">
            <span className="font-mono uppercase">Live Widget Preview ({launcherPosition})</span>
            <span>{enabled ? "Enabled" : "Disabled"}</span>
          </div>

          <div
            className={cn(
              "shadow-sg-card mx-auto flex w-full max-w-xs flex-col overflow-hidden rounded-2xl border",
              darkPreview
                ? "border-slate-800 bg-slate-950 text-slate-100"
                : "border-slate-200 bg-white text-slate-900",
            )}
          >
            <div
              className="flex items-center gap-3 px-4 py-3 text-white"
              style={{
                backgroundColor: /^#[0-9A-Fa-f]{6}$/.test(primaryColor) ? primaryColor : "#1D4ED8",
              }}
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/20 text-xs font-bold">
                {avatarInitial || "S"}
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold">{displayName || "Support"}</p>
                <p className="text-[11px] opacity-85">{language.toUpperCase()} · Grounded AI</p>
              </div>
            </div>

            <div className="space-y-3 p-4">
              <div
                className={cn(
                  "rounded-xl p-3 text-xs leading-relaxed",
                  darkPreview ? "bg-slate-900 text-slate-200" : "bg-slate-100 text-slate-700",
                )}
              >
                {greetingMessage}
              </div>

              {parsedSuggestions.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {parsedSuggestions.map((s) => (
                    <span
                      key={s}
                      className={cn(
                        "rounded-full border px-2.5 py-1 text-[11px]",
                        darkPreview
                          ? "border-slate-700 bg-slate-900 text-slate-300"
                          : "border-slate-200 bg-white text-slate-700",
                      )}
                    >
                      {s}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div
              className={cn(
                "flex items-center justify-between border-t px-4 py-2.5 text-[11px]",
                darkPreview ? "border-slate-800 text-slate-500" : "border-slate-100 text-slate-400",
              )}
            >
              <span>Type a support question...</span>
              <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
            </div>
          </div>

          <div
            className={cn(
              "mt-4 flex",
              launcherPosition === "bottom-left" ? "justify-start" : "justify-end",
            )}
          >
            <span
              className="shadow-sg-sm inline-flex h-10 w-10 items-center justify-center rounded-full text-xs font-bold text-white"
              style={{
                backgroundColor: /^#[0-9A-Fa-f]{6}$/.test(primaryColor) ? primaryColor : "#1D4ED8",
              }}
            >
              {avatarInitial || "S"}
            </span>
          </div>
        </div>
      </div>

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="submit" disabled={!canManage || saving}>
          <Palette className="h-4 w-4" aria-hidden="true" />
          <span>{saving ? "Saving..." : "Save & Continue"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </form>
  );
}
