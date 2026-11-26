"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ActionLink } from "@/components/ui/button";
import { ApiClientError, verifyEmailToken } from "@/lib/api-client";

export function VerifyEmailView() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const token = searchParams.get("token")?.trim() ?? "";

  const attemptedRef = useRef(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(
    token ? null : "Verification token is missing from this link.",
  );

  useEffect(() => {
    if (!token || attemptedRef.current) {
      return;
    }
    attemptedRef.current = true;

    const run = async () => {
      try {
        const result = await verifyEmailToken(token);
        const params = new URLSearchParams();
        if (result.email) params.set("email", result.email);
        router.replace(`/verification-success?${params.toString()}`);
      } catch (err) {
        const message =
          err instanceof ApiClientError
            ? err.message
            : "Could not verify email right now. Please try again.";
        setErrorMessage(message);
        const params = new URLSearchParams({ reason: message });
        if (err instanceof ApiClientError) {
          params.set("code", err.code);
        }
        router.replace(`/verification-error?${params.toString()}`);
      }
    };

    void run();
  }, [token, router]);

  if (errorMessage) {
    return (
      <div className="shadow-sg-card space-y-5 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9">
        <h2 className="text-xl font-semibold text-ink">Verification link issue</h2>
        <p className="text-sm leading-relaxed text-ink-secondary">{errorMessage}</p>
        <div className="flex flex-col gap-3 sm:flex-row">
          <ActionLink href="/verification-pending" className="flex-1">
            Request New Link
          </ActionLink>
          <ActionLink href="/sign-in" variant="outline" className="flex-1">
            Back to Sign In
          </ActionLink>
        </div>
      </div>
    );
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className="shadow-sg-card flex flex-col items-center justify-center gap-4 rounded-2xl border border-line-strong bg-surface p-10 text-center"
    >
      <Loader2 className="h-7 w-7 animate-spin text-accent" aria-hidden="true" />
      <div className="space-y-1">
        <h2 className="text-lg font-semibold text-ink">Verifying your email address...</h2>
        <p className="text-sm text-ink-secondary">
          Validating single-use verification token with SupportGPT.
        </p>
      </div>
      <Link href="/sign-in" className="text-xs text-ink-muted underline underline-offset-4">
        Cancel and return to sign in
      </Link>
    </div>
  );
}
