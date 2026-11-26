"use client";

import { AlertCircle, ArrowRight, Check, Code2, Copy, Loader2, ShieldAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton, ActionLink } from "@/components/ui/button";
import {
  ApiClientError,
  fetchInstallPreparation,
  updateOnboardingProgress,
} from "@/lib/api-client";
import type { InstallPreparationResponse } from "@/types/onboarding";

export function StepInstall() {
  const router = useRouter();
  const { state, updateLocalState } = useOnboarding();
  const [data, setData] = useState<InstallPreparationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const resp = await fetchInstallPreparation();
        if (!active) return;
        setData(resp);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Failed to load installation preparation details.",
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

  const handleCopy = async () => {
    if (!data?.snippet || typeof navigator === "undefined" || !navigator.clipboard) return;
    await navigator.clipboard.writeText(data.snippet);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleContinue = async () => {
    try {
      const next = await updateOnboardingProgress({
        current_step: "install_prep",
        mark_reviewed: true,
        expected_version: state?.version,
      });
      updateLocalState(next);
    } catch {
      // Safe read-only pass
    }
    router.push("/app/onboarding/review");
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading workspace and widget installation identifiers...</span>
      </div>
    );
  }

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 11 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          Installation Preparation
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Review your public workspace and widget configuration snippet. No secret API keys are ever
          embedded in frontend snippets.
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

      {data && (
        <div className="space-y-5">
          <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn/10 p-4 text-xs text-ink">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
            <div>
              <p className="font-semibold">Installation Status: Pending Widget Runtime</p>
              <p className="mt-1 text-ink-secondary">{data.widget_runtime_detail}</p>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-line bg-canvas p-3.5">
              <p className="font-mono text-[10px] text-ink-muted uppercase">Organization ID</p>
              <p className="mt-1 truncate font-mono text-xs text-ink">{data.organization_id}</p>
            </div>
            <div className="rounded-xl border border-line bg-canvas p-3.5">
              <p className="font-mono text-[10px] text-ink-muted uppercase">Workspace ID</p>
              <p className="mt-1 truncate font-mono text-xs text-ink">
                {data.workspace_id ?? "Not initialized"}
              </p>
            </div>
            <div className="rounded-xl border border-line bg-canvas p-3.5">
              <p className="font-mono text-[10px] text-ink-muted uppercase">Public Widget Key</p>
              <p className="mt-1 truncate font-mono text-xs text-ink">
                {data.public_widget_key ?? "Save widget customization first"}
              </p>
            </div>
          </div>

          {data.snippet ? (
            <div className="space-y-2 rounded-xl border border-line bg-contrast p-4 text-on-contrast">
              <div className="flex items-center justify-between border-b border-line-contrast pb-2">
                <div className="flex items-center gap-2 font-mono text-xs">
                  <Code2 className="h-4 w-4 text-accent" aria-hidden="true" />
                  <span>Configuration Snippet</span>
                </div>
                <ActionButton type="button" variant="outline" size="sm" onClick={handleCopy}>
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                      <span>Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Copy Snippet</span>
                    </>
                  )}
                </ActionButton>
              </div>
              <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-on-contrast-muted">
                {data.snippet}
              </pre>
            </div>
          ) : (
            <div className="rounded-xl border border-line bg-canvas p-5 text-xs text-ink-secondary">
              Save your Chat Widget Customization step first to generate a public widget identifier
              and embed configuration snippet.
              <div className="mt-3">
                <ActionLink href="/app/onboarding/widget" variant="outline" size="sm">
                  Configure Widget
                </ActionLink>
              </div>
            </div>
          )}

          <div className="space-y-2 rounded-xl border border-line bg-canvas p-4">
            <p className="text-xs font-semibold text-ink">Allowed Domains & Installation Notes</p>
            <p className="font-mono text-xs text-ink-secondary">
              Allowed domains:{" "}
              {data.allowed_domains.length > 0 ? data.allowed_domains.join(", ") : "None specified"}
            </p>
            <ul className="list-disc space-y-1 pl-5 text-xs text-ink-secondary">
              {data.instructions.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="button" onClick={handleContinue}>
          <span>Continue to Go-Live Review</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </div>
  );
}
