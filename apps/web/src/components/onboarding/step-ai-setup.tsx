"use client";

import { AlertCircle, ArrowRight, Bot, CheckCircle2, Loader2, ShieldAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  fetchAiAgentConfig,
  fetchKnowledgeSources,
  updateAiAgentConfig,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { KnowledgeSource, ProviderCapability } from "@/types/onboarding";

export function StepAiSetup() {
  const router = useRouter();
  const { user } = useAuth();
  const { refreshState } = useOnboarding();
  const canConfigure = hasOrgPermission(user, "ai.configure");
  const canReadKnowledge = hasOrgPermission(user, "knowledge.read");

  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [capabilities, setCapabilities] = useState<ProviderCapability[]>([]);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);

  const [agentName, setAgentName] = useState("SupportGPT Assistant");
  const [agentDescription, setAgentDescription] = useState(
    "Answers customer inquiries strictly from verified workspace documentation.",
  );
  const [welcomeMessage, setWelcomeMessage] = useState(
    "Hello! Ask any question about our workspace documentation or support policies.",
  );
  const [tone, setTone] = useState<"professional" | "concise" | "empathetic" | "technical">(
    "professional",
  );
  const [supportedLanguage, setSupportedLanguage] = useState("en");
  const [provider, setProvider] = useState<"gemini" | "openai" | "anthropic">("gemini");
  const [modelName, setModelName] = useState("gemini-2.5-flash");
  const [selectedSourceIds, setSelectedSourceIds] = useState<Set<string>>(new Set());
  const [responseBehavior, setResponseBehavior] = useState<
    "strict_grounded" | "balanced_conservative"
  >("strict_grounded");
  const [insufficientBehavior, setInsufficientBehavior] = useState<
    "refuse_and_clarify" | "escalate_to_human"
  >("refuse_and_clarify");
  const [fallbackMessage, setFallbackMessage] = useState(
    "I do not have enough verified documentation to answer that reliably. Would you like me to connect you with a human support specialist?",
  );
  const [humanEscalationEnabled, setHumanEscalationEnabled] = useState(true);
  const [escalationMode, setEscalationMode] = useState<
    "low_confidence" | "explicit_request" | "both"
  >("both");

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [aiResp, ksResp] = await Promise.all([
          fetchAiAgentConfig(),
          canReadKnowledge ? fetchKnowledgeSources() : Promise.resolve(null),
        ]);
        if (!active) return;
        setVersion(aiResp.onboarding_version);
        setCapabilities(aiResp.provider_capabilities);
        if (ksResp) {
          setSources(ksResp.sources);
        }
        if (aiResp.config) {
          const cfg = aiResp.config;
          setAgentName(cfg.agent_name);
          setAgentDescription(cfg.agent_description);
          setWelcomeMessage(cfg.welcome_message);
          setTone(cfg.tone);
          setSupportedLanguage(cfg.supported_language);
          setProvider(cfg.provider);
          setModelName(cfg.model_name);
          setSelectedSourceIds(new Set(cfg.selected_source_ids));
          setResponseBehavior(cfg.response_behavior);
          setInsufficientBehavior(cfg.insufficient_evidence_behavior);
          setFallbackMessage(cfg.fallback_message);
          setHumanEscalationEnabled(cfg.human_escalation_enabled);
          setEscalationMode(cfg.escalation_trigger_mode);
        }
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load AI configuration.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [canReadKnowledge]);

  const currentProviderCap = capabilities.find((c) => c.name === provider);
  const availableModels = currentProviderCap?.supported_models ?? [];

  const handleProviderChange = (nextProvider: "gemini" | "openai" | "anthropic") => {
    setProvider(nextProvider);
    const cap = capabilities.find((c) => c.name === nextProvider);
    if (cap && cap.supported_models.length > 0 && cap.supported_models[0]) {
      setModelName(cap.supported_models[0]);
    }
  };

  const toggleSource = (id: string) => {
    setSelectedSourceIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSaving(true);
    try {
      const resp = await updateAiAgentConfig({
        agent_name: agentName,
        agent_description: agentDescription,
        welcome_message: welcomeMessage,
        tone,
        supported_language: supportedLanguage,
        provider,
        model_name: modelName,
        selected_source_ids: Array.from(selectedSourceIds),
        response_behavior: responseBehavior,
        insufficient_evidence_behavior: insufficientBehavior,
        fallback_message: fallbackMessage,
        human_escalation_enabled: humanEscalationEnabled,
        escalation_trigger_mode: escalationMode,
        expected_version: version,
      });
      setVersion(resp.onboarding_version);
      setNotice("AI agent configuration persisted.");
      await refreshState();
      router.push("/app/onboarding/human-support");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Could not save AI agent configuration.",
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading AI provider boundaries and agent configuration...</span>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8"
    >
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 7 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          AI Agent Initial Configuration
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Configure conservative, evidence-grounded behavior and select from validated backend AI
          provider slots.
        </p>
      </div>

      {!canConfigure && (
        <div className="rounded-xl border border-warn/30 bg-warn/10 p-3.5 text-xs text-ink">
          Read-only view: permission <code className="font-mono">ai.configure</code> is required to
          edit AI agent configuration.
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

      <div className="space-y-2.5">
        <h2 className="text-xs font-semibold tracking-wider text-ink uppercase">
          Backend Provider Connectivity Status (Secrets Stay Server-Side)
        </h2>
        <div className="grid gap-3 sm:grid-cols-3">
          {capabilities.map((cap) => {
            const selected = provider === cap.name;
            const ready = cap.configured && cap.adapter_available;
            return (
              <button
                key={cap.name}
                type="button"
                disabled={!canConfigure}
                onClick={() => handleProviderChange(cap.name as "gemini" | "openai" | "anthropic")}
                className={cn(
                  "rounded-xl border p-3.5 text-left transition-colors",
                  selected ? "border-accent bg-accent-soft/45" : "border-line bg-canvas",
                  !canConfigure && "cursor-not-allowed opacity-70",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink capitalize">{cap.name}</span>
                  <span
                    className={cn(
                      "rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold",
                      ready ? "bg-ok/15 text-ok" : "bg-warn/15 text-warn",
                    )}
                  >
                    {ready
                      ? "Connected"
                      : cap.adapter_available
                        ? "Key Unconfigured"
                        : "Adapter Uninstalled"}
                  </span>
                </div>
                <p className="mt-1.5 text-[11px] leading-snug text-ink-secondary">{cap.detail}</p>
              </button>
            );
          })}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Agent Name *</span>
          <input
            type="text"
            required
            disabled={!canConfigure}
            value={agentName}
            onChange={(e) => setAgentName(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Model *</span>
          <select
            disabled={!canConfigure}
            value={modelName}
            onChange={(e) => setModelName(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 font-mono text-xs text-ink disabled:opacity-65"
          >
            {availableModels.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Response Tone</span>
          <select
            disabled={!canConfigure}
            value={tone}
            onChange={(e) =>
              setTone(e.target.value as "professional" | "concise" | "empathetic" | "technical")
            }
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          >
            <option value="professional">Professional & Clear</option>
            <option value="concise">Concise & Direct</option>
            <option value="empathetic">Empathetic & Supportive</option>
            <option value="technical">Technical & Precise</option>
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Supported Language</span>
          <select
            disabled={!canConfigure}
            value={supportedLanguage}
            onChange={(e) => setSupportedLanguage(e.target.value)}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          >
            <option value="en">English (en)</option>
            <option value="es">Spanish (es)</option>
            <option value="fr">French (fr)</option>
            <option value="de">German (de)</option>
          </select>
        </label>
      </div>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Agent Identity & Scope</span>
        <textarea
          rows={2}
          disabled={!canConfigure}
          value={agentDescription}
          onChange={(e) => setAgentDescription(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Welcome Message *</span>
        <textarea
          rows={2}
          required
          disabled={!canConfigure}
          value={welcomeMessage}
          onChange={(e) => setWelcomeMessage(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      {sources.length > 0 && (
        <div className="space-y-2 rounded-xl border border-line bg-canvas p-4">
          <p className="text-xs font-semibold text-ink">Authorized Knowledge Sources</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {sources.map((src) => (
              <label key={src.id} className="flex items-center gap-2 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  disabled={!canConfigure}
                  checked={selectedSourceIds.has(src.id)}
                  onChange={() => toggleSource(src.id)}
                  className="h-4 w-4 rounded border-line-strong text-accent"
                />
                <span className="truncate">{src.name}</span>
                <span className="font-mono text-[10px] text-ink-muted">({src.status})</span>
              </label>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-4 rounded-xl border border-line bg-canvas p-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Grounding Policy</span>
          <select
            disabled={!canConfigure}
            value={responseBehavior}
            onChange={(e) =>
              setResponseBehavior(e.target.value as "strict_grounded" | "balanced_conservative")
            }
            className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
          >
            <option value="strict_grounded">
              Strict Grounded — refuse or escalate if unverified
            </option>
            <option value="balanced_conservative">
              Balanced Conservative — acknowledge gaps carefully
            </option>
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Insufficient Evidence Action</span>
          <select
            disabled={!canConfigure}
            value={insufficientBehavior}
            onChange={(e) =>
              setInsufficientBehavior(e.target.value as "refuse_and_clarify" | "escalate_to_human")
            }
            className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
          >
            <option value="refuse_and_clarify">Refuse & ask clarifying question</option>
            <option value="escalate_to_human">Escalate to human support</option>
          </select>
        </label>
      </div>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Fallback Response When Unverified *</span>
        <textarea
          rows={2}
          required
          disabled={!canConfigure}
          value={fallbackMessage}
          onChange={(e) => setFallbackMessage(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-canvas p-4">
        <label className="flex items-center gap-2.5 text-xs font-medium text-ink">
          <input
            type="checkbox"
            disabled={!canConfigure}
            checked={humanEscalationEnabled}
            onChange={(e) => setHumanEscalationEnabled(e.target.checked)}
            className="h-4 w-4 rounded border-line-strong text-accent"
          />
          <span>Enable automatic handoff escalation to human team</span>
        </label>
        <select
          disabled={!canConfigure || !humanEscalationEnabled}
          value={escalationMode}
          onChange={(e) =>
            setEscalationMode(e.target.value as "low_confidence" | "explicit_request" | "both")
          }
          className="h-9 rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink disabled:opacity-50"
        >
          <option value="both">Low evidence or explicit customer request</option>
          <option value="low_confidence">Low evidence only</option>
          <option value="explicit_request">Explicit customer request only</option>
        </select>
      </div>

      {!currentProviderCap?.configured && (
        <div className="flex items-start gap-2 rounded-xl border border-line bg-elevated/70 p-3.5 text-xs text-ink-secondary">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            You can save this AI configuration now and configure server environment provider keys
            (e.g.
            <code className="font-mono text-ink"> GEMINI_API_KEY</code>) prior to live agent
            testing.
          </span>
        </div>
      )}

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="submit" disabled={!canConfigure || saving}>
          <Bot className="h-4 w-4" aria-hidden="true" />
          <span>{saving ? "Saving..." : "Save & Continue"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </form>
  );
}
