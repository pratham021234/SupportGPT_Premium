"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  Check,
  CheckCircle2,
  Clock3,
  Code2,
  Copy,
  Globe,
  Loader2,
  MessageSquare,
  Palette,
  RefreshCw,
  Save,
  Shield,
  Sparkles,
} from "lucide-react";

import { ActionButton } from "@/components/ui/button";
import { EmbedWidgetApp } from "@/components/widget/embed-widget-app";
import {
  ApiClientError,
  fetchAdminWidgetSettings,
  updateAdminWidgetSettings,
} from "@/lib/api-client";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  WidgetAdminConfigResponse,
  WidgetAppearance,
  WidgetLauncherPosition,
  WidgetPublicBootstrap,
} from "@/types/widget";

export function WidgetSettingsView() {
  const { user } = useAuth();
  const canRead = hasAnyOrgPermission(user, ["widget.read", "organization.settings.read"]);
  const canManage = hasAnyOrgPermission(user, ["widget.manage", "organization.settings.manage"]);

  const [data, setData] = useState<WidgetAdminConfigResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Form fields
  const [displayName, setDisplayName] = useState("SupportGPT Assistant");
  const [brandName, setBrandName] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#1B5E4A");
  const [launcherPosition, setLauncherPosition] =
    useState<WidgetLauncherPosition>("bottom_right");
  const [appearance, setAppearance] = useState<WidgetAppearance>("light");
  const [avatarInitial, setAvatarInitial] = useState("S");
  const [companyLogoUrl, setCompanyLogoUrl] = useState("");
  const [greetingMessage, setGreetingMessage] = useState("Hi! How can we help you today?");
  const [welcomeMessage, setWelcomeMessage] = useState("");
  const [offlineMessage, setOfflineMessage] = useState("");
  const [suggestionsInput, setSuggestionsInput] = useState("");
  const [language, setLanguage] = useState("en");
  const [enabled, setEnabled] = useState(true);
  const [aiEnabled, setAiEnabled] = useState(true);
  const [humanHandoffEnabled, setHumanHandoffEnabled] = useState(true);
  const [ticketEscalationEnabled, setTicketEscalationEnabled] = useState(true);
  const [selectedCollections, setSelectedCollections] = useState<string[]>([]);
  const [calendarId, setCalendarId] = useState("");
  const [enforceBusinessHours, setEnforceBusinessHours] = useState(false);
  const [collectVisitorName, setCollectVisitorName] = useState(true);
  const [collectVisitorEmail, setCollectVisitorEmail] = useState(true);
  const [requireVisitorEmail, setRequireVisitorEmail] = useState(false);
  const [domainsInput, setDomainsInput] = useState("");
  const [previewForceOffline, setPreviewForceOffline] = useState(false);

  const hydrateForm = useCallback((resp: WidgetAdminConfigResponse) => {
    const w = resp.widget;
    setDisplayName(w.display_name);
    setBrandName(w.brand_name ?? "");
    setPrimaryColor(w.primary_color);
    setLauncherPosition(w.launcher_position);
    setAppearance(w.appearance);
    setAvatarInitial(w.assistant_avatar_initial);
    setCompanyLogoUrl(w.company_logo_url ?? "");
    setGreetingMessage(w.greeting_message);
    setWelcomeMessage(w.welcome_message ?? "");
    setOfflineMessage(w.offline_message);
    setSuggestionsInput(w.welcome_suggestions.join("\n"));
    setLanguage(w.language);
    setEnabled(w.enabled);
    setAiEnabled(w.ai_enabled);
    setHumanHandoffEnabled(w.human_handoff_enabled);
    setTicketEscalationEnabled(w.ticket_escalation_enabled);
    setSelectedCollections(w.selected_collection_ids);
    setCalendarId(w.business_hours_calendar_id ?? "");
    setEnforceBusinessHours(w.enforce_business_hours);
    setCollectVisitorName(w.collect_visitor_name);
    setCollectVisitorEmail(w.collect_visitor_email);
    setRequireVisitorEmail(w.require_visitor_email);
    setDomainsInput(w.allowed_domains.join("\n"));
  }, []);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await fetchAdminWidgetSettings();
      setData(resp);
      hydrateForm(resp);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to load embeddable widget configuration.",
      );
    } finally {
      setLoading(false);
    }
  }, [hydrateForm]);

  useEffect(() => {
    if (!canRead) {
      return;
    }
    let cancelled = false;
    const ac = new AbortController();
    async function init() {
      try {
        const resp = await fetchAdminWidgetSettings(ac.signal);
        if (!cancelled) {
          setData(resp);
          hydrateForm(resp);
          setError(null);
        }
      } catch (err) {
        if (!cancelled && !ac.signal.aborted) {
          setError(
            err instanceof ApiClientError
              ? err.message
              : "Failed to load embeddable widget configuration.",
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }
    void init();
    return () => {
      cancelled = true;
      ac.abort();
    };
  }, [canRead, hydrateForm]);

  const parsedSuggestions = useMemo(
    () =>
      suggestionsInput
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .slice(0, 5),
    [suggestionsInput],
  );

  const parsedDomains = useMemo(
    () =>
      domainsInput
        .split(/[\n,]/)
        .map((d) => d.trim())
        .filter(Boolean),
    [domainsInput],
  );

  const livePreviewConfig: WidgetPublicBootstrap = useMemo(
    () => ({
      widget_id: data?.widget.public_widget_key ?? "wgt_preview",
      enabled,
      display_name: displayName.trim() || "SupportGPT Assistant",
      brand_name: brandName.trim() || displayName.trim() || "Support",
      primary_color: /^#[0-9a-fA-F]{6}$/.test(primaryColor.trim())
        ? primaryColor.trim()
        : "#1B5E4A",
      launcher_position: launcherPosition,
      appearance,
      greeting_message: greetingMessage.trim() || "Hi! How can we help you today?",
      welcome_message:
        welcomeMessage.trim() ||
        greetingMessage.trim() ||
        "Ask a question or connect with human support.",
      offline_message:
        offlineMessage.trim() ||
        "Our support team is currently offline. Leave your message and email so we can follow up.",
      assistant_avatar_initial: (avatarInitial.trim() || "S").slice(0, 4),
      company_logo_url: companyLogoUrl.trim() || null,
      welcome_suggestions: parsedSuggestions,
      language: language.trim() || "en",
      ai_enabled: aiEnabled,
      human_handoff_enabled: humanHandoffEnabled,
      ticket_escalation_enabled: ticketEscalationEnabled,
      collect_visitor_name: collectVisitorName,
      collect_visitor_email: collectVisitorEmail || requireVisitorEmail,
      require_visitor_email: requireVisitorEmail,
      is_online: previewForceOffline ? false : (data?.currently_open ?? true),
      business_hours_note: data?.business_hours_note ?? null,
    }),
    [
      aiEnabled,
      appearance,
      avatarInitial,
      brandName,
      collectVisitorEmail,
      collectVisitorName,
      companyLogoUrl,
      data?.business_hours_note,
      data?.currently_open,
      data?.widget.public_widget_key,
      displayName,
      enabled,
      greetingMessage,
      humanHandoffEnabled,
      language,
      launcherPosition,
      offlineMessage,
      parsedSuggestions,
      previewForceOffline,
      primaryColor,
      requireVisitorEmail,
      ticketEscalationEnabled,
      welcomeMessage,
    ],
  );

  const toggleCollection = (id: string) => {
    if (!canManage) return;
    setSelectedCollections((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canManage) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateAdminWidgetSettings({
        display_name: displayName.trim(),
        brand_name: brandName.trim() || null,
        primary_color: primaryColor.trim(),
        launcher_position: launcherPosition,
        appearance,
        greeting_message: greetingMessage.trim(),
        welcome_message: welcomeMessage.trim() || null,
        offline_message: offlineMessage.trim(),
        assistant_avatar_initial: (avatarInitial.trim() || "S").slice(0, 4),
        company_logo_url: companyLogoUrl.trim() || null,
        welcome_suggestions: parsedSuggestions,
        language: language.trim() || "en",
        enabled,
        ai_enabled: aiEnabled,
        human_handoff_enabled: humanHandoffEnabled,
        ticket_escalation_enabled: ticketEscalationEnabled,
        allowed_domains: parsedDomains,
        selected_collection_ids: selectedCollections,
        business_hours_calendar_id: calendarId || null,
        enforce_business_hours: enforceBusinessHours,
        collect_visitor_name: collectVisitorName,
        collect_visitor_email: collectVisitorEmail || requireVisitorEmail,
        require_visitor_email: requireVisitorEmail,
        expected_version: data?.widget.version,
      });
      setData(updated);
      hydrateForm(updated);
      setNotice("Widget settings saved and live embed runtime updated.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to save widget configuration.",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleCopySnippet = async () => {
    if (!data?.embed_script_html) return;
    try {
      await navigator.clipboard.writeText(data.embed_script_html);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Could not copy snippet automatically. Select and copy the code below.");
    }
  };

  if (!canRead) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-6 text-sm text-ink-secondary">
        You do not have permission (`widget.read`) to view customer support widget settings.
      </div>
    );
  }

  if (loading && !data) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading customer support widget console...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-semibold text-ink">
            Customer Support Widget & Website Embed
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Configure your public help launcher, restrict allowed customer domains, select approved
            public knowledge collections, and copy the embed script onto your site.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <ActionButton
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadSettings()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Refresh</span>
          </ActionButton>
        </div>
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
        <div className="flex items-center gap-2 rounded-xl border border-ok/30 bg-ok/10 p-3.5 text-xs text-ok">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {/* Website Install Snippet Card */}
      {data && (
        <section className="rounded-2xl border border-line bg-surface p-5 shadow-sg-card">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Code2 className="h-4 w-4 text-accent" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-ink">Website Installation Snippet</h2>
              <span className="rounded-md border border-line bg-elevated px-2 py-0.5 font-mono text-[11px] text-ink-secondary">
                {data.widget.public_widget_key}
              </span>
              <span
                className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${
                  data.widget.enabled
                    ? "bg-ok/15 text-ok"
                    : "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                }`}
              >
                {data.widget.enabled ? "Widget Active" : "Paused"}
              </span>
            </div>

            <ActionButton
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void handleCopySnippet()}
            >
              {copied ? (
                <Check className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
              ) : (
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{copied ? "Copied Script" : "Copy Embed Script"}</span>
            </ActionButton>
          </div>

          <p className="mt-2 text-xs text-ink-secondary">
            Paste this tag just before the closing{" "}
            <code className="rounded bg-elevated px-1 py-0.5 font-mono text-[11px]">
              &lt;/body&gt;
            </code>{" "}
            tag on any allowed domain. Styles are rendered inside an isolated Shadow DOM launcher
            and iframe so host site CSS never conflicts.
          </p>

          <pre className="mt-3 overflow-x-auto rounded-xl border border-line bg-canvas p-3.5 font-mono text-xs text-ink">
            {data.embed_script_html}
          </pre>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        {/* Left: Settings Form */}
        <form onSubmit={(e) => void handleSave(e)} className="space-y-6">
          {/* Branding & Appearance */}
          <section className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-sg-card">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <div className="flex items-center gap-2">
                <Palette className="h-4 w-4 text-accent" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-ink">Branding & Appearance</h2>
              </div>
              <label className="inline-flex items-center gap-2 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={enabled}
                  onChange={(e) => setEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Enable Widget on Websites</span>
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-ink">Assistant Display Name *</span>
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
                <span className="text-xs font-medium text-ink">Company / Header Brand Name</span>
                <input
                  type="text"
                  disabled={!canManage}
                  placeholder="Acme Support"
                  value={brandName}
                  onChange={(e) => setBrandName(e.target.value)}
                  className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
                />
              </label>

              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-ink">Primary Brand Color</span>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    disabled={!canManage}
                    value={primaryColor}
                    onChange={(e) => setPrimaryColor(e.target.value.toUpperCase())}
                    aria-label="Color picker"
                    className="h-10 w-12 cursor-pointer rounded-xl border border-line-strong bg-canvas p-1"
                  />
                  <input
                    type="text"
                    required
                    disabled={!canManage}
                    value={primaryColor}
                    onChange={(e) => setPrimaryColor(e.target.value.toUpperCase())}
                    className="h-10 flex-1 rounded-xl border border-line-strong bg-canvas px-3 font-mono text-sm text-ink"
                  />
                </div>
              </label>

              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-ink">Avatar Initial (1-4 chars)</span>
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
                <span className="text-xs font-medium text-ink">Launcher Position</span>
                <select
                  disabled={!canManage}
                  value={launcherPosition}
                  onChange={(e) =>
                    setLauncherPosition(e.target.value as WidgetLauncherPosition)
                  }
                  className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
                >
                  <option value="bottom_right">Bottom Right</option>
                  <option value="bottom_left">Bottom Left</option>
                </select>
              </label>

              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-ink">Theme Appearance</span>
                <select
                  disabled={!canManage}
                  value={appearance}
                  onChange={(e) => setAppearance(e.target.value as WidgetAppearance)}
                  className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
                >
                  <option value="light">Light Surface</option>
                  <option value="dark">Dark Surface</option>
                </select>
              </label>

              <label className="block space-y-1.5 sm:col-span-2">
                <span className="text-xs font-medium text-ink">
                  Company Logo URL (HTTPS or `/path`)
                </span>
                <input
                  type="text"
                  disabled={!canManage}
                  placeholder="https://cdn.example.com/logo.png"
                  value={companyLogoUrl}
                  onChange={(e) => setCompanyLogoUrl(e.target.value)}
                  className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
                />
              </label>

              <label className="block space-y-1.5 sm:col-span-2">
                <span className="text-xs font-medium text-ink">Greeting Headline *</span>
                <input
                  type="text"
                  required
                  disabled={!canManage}
                  value={greetingMessage}
                  onChange={(e) => setGreetingMessage(e.target.value)}
                  className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
                />
              </label>

              <label className="block space-y-1.5 sm:col-span-2">
                <span className="text-xs font-medium text-ink">Welcome Message Body</span>
                <textarea
                  rows={2}
                  disabled={!canManage}
                  value={welcomeMessage}
                  onChange={(e) => setWelcomeMessage(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-canvas p-3 text-sm text-ink"
                />
              </label>

              <label className="block space-y-1.5 sm:col-span-2">
                <span className="text-xs font-medium text-ink">
                  Suggested Starter Prompts (one per line, max 5)
                </span>
                <textarea
                  rows={3}
                  disabled={!canManage}
                  placeholder={"How do I reset my password?\nWhat are your support hours?"}
                  value={suggestionsInput}
                  onChange={(e) => setSuggestionsInput(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-canvas p-3 text-xs text-ink"
                />
              </label>
            </div>
          </section>

          {/* AI Knowledge Grounding */}
          <section className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-sg-card">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-accent" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-ink">AI Grounding & Public Knowledge</h2>
              </div>
              <label className="inline-flex items-center gap-2 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={aiEnabled}
                  onChange={(e) => setAiEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Enable AI Auto-Responses</span>
              </label>
            </div>

            <p className="text-xs text-ink-secondary">
              Select which workspace knowledge collections may answer customer questions in this
              widget. Restricted internal collections are strictly excluded automatically.
            </p>

            {data?.available_collections.length ? (
              <div className="grid gap-2 sm:grid-cols-2">
                {data.available_collections.map((col) => {
                  const checked = selectedCollections.includes(col.id);
                  return (
                    <label
                      key={col.id}
                      className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-xs transition ${
                        checked
                          ? "border-accent bg-accent-soft/40"
                          : "border-line bg-canvas hover:bg-elevated"
                      }`}
                    >
                      <input
                        type="checkbox"
                        disabled={!canManage}
                        checked={checked}
                        onChange={() => toggleCollection(col.id)}
                        className="mt-0.5 h-4 w-4 rounded border-line-strong text-accent"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold text-ink">{col.name}</p>
                        <p className="mt-0.5 text-[11px] text-ink-muted">
                          {col.document_count} knowledge source(s)
                        </p>
                      </div>
                    </label>
                  );
                })}
              </div>
            ) : (
              <div className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs text-ink-secondary">
                <BookOpen className="h-4 w-4 shrink-0 text-ink-muted" aria-hidden="true" />
                <span>
                  No public workspace knowledge collections found yet. AI will safely invite
                  visitors to request human support until public docs are indexed.
                </span>
              </div>
            )}
          </section>

          {/* Human Handoff, Tickets & Business Hours */}
          <section className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-sg-card">
            <div className="flex items-center gap-2 border-b border-line pb-3">
              <Clock3 className="h-4 w-4 text-accent" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-ink">
                Human Handoff, Ticketing & Business Hours
              </h2>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={humanHandoffEnabled}
                  onChange={(e) => setHumanHandoffEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Allow visitors to request human agent</span>
              </label>

              <label className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={ticketEscalationEnabled}
                  onChange={(e) => setTicketEscalationEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Allow visitors to create support tickets</span>
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={enforceBusinessHours}
                  onChange={(e) => setEnforceBusinessHours(e.target.checked)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Show offline notice outside business hours</span>
              </label>

              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-ink">Business Hours Calendar</span>
                <select
                  disabled={!canManage}
                  value={calendarId}
                  onChange={(e) => setCalendarId(e.target.value)}
                  className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink"
                >
                  <option value="">Always open (24/7)</option>
                  {data?.available_calendars.map((cal) => (
                    <option key={cal.id} value={cal.id}>
                      {cal.name} ({cal.timezone})
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Offline Message *</span>
              <textarea
                rows={2}
                required
                disabled={!canManage}
                value={offlineMessage}
                onChange={(e) => setOfflineMessage(e.target.value)}
                className="w-full rounded-xl border border-line-strong bg-canvas p-3 text-xs text-ink"
              />
            </label>
          </section>

          {/* Visitor Identity & Allowed Domains */}
          <section className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-sg-card">
            <div className="flex items-center gap-2 border-b border-line pb-3">
              <Shield className="h-4 w-4 text-accent" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-ink">
                Visitor Capture & Allowed Website Domains
              </h2>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <label className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={collectVisitorName}
                  onChange={(e) => setCollectVisitorName(e.target.checked)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Collect name</span>
              </label>

              <label className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={collectVisitorEmail}
                  onChange={(e) => {
                    const next = e.target.checked;
                    setCollectVisitorEmail(next);
                    if (!next) setRequireVisitorEmail(false);
                  }}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Collect email</span>
              </label>

              <label className="flex items-center gap-2 rounded-xl border border-line bg-canvas p-3 text-xs font-medium text-ink">
                <input
                  type="checkbox"
                  disabled={!canManage}
                  checked={requireVisitorEmail}
                  onChange={(e) => {
                    const next = e.target.checked;
                    setRequireVisitorEmail(next);
                    if (next) setCollectVisitorEmail(true);
                  }}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span>Require email</span>
              </label>
            </div>

            <label className="block space-y-1.5">
              <span className="flex items-center gap-1.5 text-xs font-medium text-ink">
                <Globe className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                Allowed Website Domains (one per line; omit `https://`)
              </span>
              <textarea
                rows={3}
                disabled={!canManage}
                placeholder={"app.example.com\n*.example.com\nlocalhost:3000"}
                value={domainsInput}
                onChange={(e) => setDomainsInput(e.target.value)}
                className="w-full rounded-xl border border-line-strong bg-canvas p-3 font-mono text-xs text-ink"
              />
              <span className="block text-[11px] text-ink-muted">
                Leave blank for open testing or add specific domains (e.g.{" "}
                <code>example.com</code> or <code>*.example.com</code>) to block unauthorized
                sites from loading your widget.
              </span>
            </label>
          </section>

          {canManage && (
            <div className="flex justify-end">
              <ActionButton type="submit" disabled={saving}>
                {saving ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Save className="h-4 w-4" aria-hidden="true" />
                )}
                <span>{saving ? "Saving Settings..." : "Save Widget Settings"}</span>
              </ActionButton>
            </div>
          )}
        </form>

        {/* Right: Interactive Live Widget Preview */}
        <aside className="space-y-3 xl:sticky xl:top-6 xl:self-start">
          <div className="rounded-2xl border border-line bg-surface p-4 shadow-sg-card">
            <div className="mb-3 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-accent" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-ink">Interactive Live Preview</h2>
              </div>
              <label className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-secondary">
                <input
                  type="checkbox"
                  checked={previewForceOffline}
                  onChange={(e) => setPreviewForceOffline(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-line-strong text-accent"
                />
                <span>Simulate offline</span>
              </label>
            </div>

            <div className="h-[560px] overflow-hidden rounded-2xl border border-line shadow-lg">
              <EmbedWidgetApp
                widgetId={data?.widget.public_widget_key ?? "wgt_preview"}
                previewConfig={livePreviewConfig}
              />
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
