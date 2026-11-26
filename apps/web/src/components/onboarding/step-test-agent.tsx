"use client";

import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FlaskConical,
  Loader2,
  Send,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  executeOnboardingTestAgent,
  fetchOnboardingReadiness,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { ReadinessEvaluationResponse, TestAgentResponse } from "@/types/onboarding";

export function StepTestAgent() {
  const router = useRouter();
  const { user } = useAuth();
  const { refreshState } = useOnboarding();
  const canTest = hasAnyOrgPermission(user, ["ai.playground.use", "ai.configure"]);

  const [readiness, setReadiness] = useState<ReadinessEvaluationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [question, setQuestion] = useState("What is your customer support escalation policy?");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<TestAgentResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const resp = await fetchOnboardingReadiness();
        if (!active) return;
        setReadiness(resp);
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load readiness checks.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, []);

  const handleRunTest = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setRunning(true);
    try {
      const resp = await executeOnboardingTestAgent(question.trim());
      setResult(resp);
      const nextReadiness = await fetchOnboardingReadiness();
      setReadiness(nextReadiness);
      await refreshState();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to invoke test endpoint.");
    } finally {
      setRunning(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Inspecting AI and retrieval readiness...</span>
      </div>
    );
  }

  const allChecklist = [
    ...(readiness?.setup_checks ?? []),
    ...(readiness?.live_dependencies ?? []),
  ];

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 10 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          AI Testing & Readiness Checks
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Execute a real test question against your saved AI configuration and backend retrieval
          dependencies. No simulated responses or synthetic citations are generated.
        </p>
      </div>

      {readiness && (
        <div className="space-y-2.5 rounded-xl border border-line bg-canvas p-4">
          <h2 className="text-xs font-semibold tracking-wider text-ink uppercase">
            Pre-Test Readiness Checklist
          </h2>
          <div className="grid gap-2 sm:grid-cols-2">
            {allChecklist.map((item) => (
              <Link
                key={item.key}
                href={item.action_route}
                className="flex items-start gap-2.5 rounded-lg border border-line bg-surface p-3 text-xs transition-colors hover:border-line-strong"
              >
                {item.passed ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden="true" />
                ) : (
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
                )}
                <div>
                  <p className="font-semibold text-ink">{item.label}</p>
                  <p className="mt-0.5 text-[11px] text-ink-secondary">{item.detail}</p>
                </div>
              </Link>
            ))}
          </div>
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

      <form
        onSubmit={handleRunTest}
        className="space-y-3 rounded-xl border border-line bg-canvas p-5"
      >
        <label htmlFor="test-agent-question" className="block text-xs font-semibold text-ink">
          Customer Test Question
        </label>
        <textarea
          id="test-agent-question"
          rows={2}
          required
          disabled={!canTest || running}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          className="w-full rounded-xl border border-line-strong bg-surface px-3 py-2 text-sm text-ink"
        />
        <div className="flex items-center justify-between">
          <span className="text-[11px] text-ink-muted">
            Executes live backend `POST /api/v1/onboarding/test-agent`.
          </span>
          <ActionButton type="submit" size="sm" disabled={!canTest || running}>
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{running ? "Executing..." : "Run Agent Test"}</span>
          </ActionButton>
        </div>
      </form>

      {result && (
        <div
          className={cn(
            "space-y-3 rounded-2xl border p-5",
            result.executed ? "border-ok/30 bg-ok-soft/45" : "border-warn/30 bg-warn/10",
          )}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-ink">
              <FlaskConical className="h-4 w-4 text-accent" aria-hidden="true" />
              <span>
                Execution Result ({result.provider}/{result.model_name})
              </span>
            </div>
            <span className="font-mono text-[11px] text-ink-secondary">
              retrieval: {result.retrieval_status}
            </span>
          </div>

          {result.error && (
            <div className="rounded-lg border border-warn/30 bg-surface p-3 text-xs text-ink">
              <strong>Dependency / Execution Notice:</strong> {result.error}
            </div>
          )}

          {result.answer && (
            <div className="rounded-xl border border-line bg-surface p-4 text-sm leading-relaxed text-ink">
              {result.answer}
            </div>
          )}

          <div className="flex flex-wrap gap-2 font-mono text-[11px]">
            <span className="rounded border border-line bg-surface px-2 py-0.5">
              refused_due_to_insufficient_evidence:{" "}
              {result.refused_due_to_insufficient_evidence ? "true" : "false"}
            </span>
            <span className="rounded border border-line bg-surface px-2 py-0.5">
              escalated: {result.escalated ? "true" : "false"}
            </span>
            <span className="rounded border border-line bg-surface px-2 py-0.5">
              evidence_count: {result.retrieved_evidence.length}
            </span>
          </div>

          {result.retrieved_evidence.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-semibold text-ink">Retrieved Knowledge Evidence</p>
              {result.retrieved_evidence.map((ev) => (
                <div
                  key={`${ev.source_id}-${ev.chunk_index}`}
                  className="rounded-lg border border-line bg-surface p-3 text-xs"
                >
                  <p className="font-mono text-[11px] text-accent">
                    {ev.source_name} ({ev.source_type} · chunk #{ev.chunk_index})
                  </p>
                  <p className="mt-1 text-ink-secondary">{ev.excerpt}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="button" onClick={() => router.push("/app/onboarding/install")}>
          <span>Continue to Install Preparation</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </div>
  );
}
