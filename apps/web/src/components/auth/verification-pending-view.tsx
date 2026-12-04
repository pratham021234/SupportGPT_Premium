"use client";

import { AlertCircle, CheckCircle2, Info, Loader2, Mail, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, resendVerificationEmail } from "@/lib/api-client";

export function VerificationPendingView() {
  const searchParams = useSearchParams();
  const initialEmail = searchParams.get("email") ?? "";
  const sentParam = searchParams.get("sent");
  const deliveryStatus = searchParams.get("status");
  const initialStatus = deliveryStatus ?? (sentParam === "true" ? "sent" : null);

  const [email, setEmail] = useState(initialEmail);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [currentStatus, setCurrentStatus] = useState<string | null>(initialStatus);
  const [emailDeliveryConfigured, setEmailDeliveryConfigured] = useState<boolean | null>(
    sentParam === "true"
      ? true
      : deliveryStatus === "smtp_unconfigured" || deliveryStatus === "provider_unconfigured"
        ? false
        : null,
  );
  const [error, setError] = useState<string | null>(null);

  const handleResend = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setFeedback(null);

    const trimmed = email.trim();
    if (!trimmed) {
      setError("Enter the work email address you registered with.");
      return;
    }

    setLoading(true);
    try {
      const resp = await resendVerificationEmail(trimmed);
      if (typeof resp.email_delivery_configured === "boolean") {
        setEmailDeliveryConfigured(resp.email_delivery_configured);
      }
      if (resp.delivery_status) {
        setCurrentStatus(resp.delivery_status);
      }

      if (resp.delivery_status === "sent") {
        setFeedback(
          "Verification email was accepted by our email provider. Check your inbox and spam folder for the link.",
        );
      } else if (resp.delivery_status === "delivery_failed") {
        setError(
          "We could not deliver the verification email right now. Please try again shortly or contact support.",
        );
      } else if (
        resp.email_delivery_configured === false ||
        resp.delivery_status === "provider_unconfigured" ||
        resp.delivery_status === "smtp_unconfigured"
      ) {
        setError("Email delivery is not configured in this environment, so no email was sent.");
      } else {
        setFeedback(resp.message);
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Unable to reach the SupportGPT API server.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9">
      <div className="flex items-start gap-3.5">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent">
          <Mail className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="space-y-1">
          <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
            Email Verification Required
          </p>
          <h2 className="text-xl font-semibold text-ink">Verify your email to continue</h2>
        </div>
      </div>

      {currentStatus === "sent" ? (
        <p className="text-sm leading-relaxed text-ink-secondary">
          We sent a verification link{initialEmail ? ` to ${initialEmail}` : ""}. Open the message
          and click the verification button to activate your workspace.
        </p>
      ) : currentStatus === "dev_outbox" ? (
        <div className="flex items-start gap-2.5 rounded-xl border border-line bg-elevated/60 p-4 text-xs leading-relaxed text-ink-secondary sm:text-sm">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
          <span>
            Your account was created. Outbound email is not configured, and development preview mode
            wrote the verification message to{" "}
            <code className="font-mono">apps/api/.dev_outbox</code>.
          </span>
        </div>
      ) : currentStatus === "delivery_failed" ? (
        <div className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger-soft p-4 text-xs leading-relaxed text-danger sm:text-sm">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Your account and workspace were saved,{" "}
            <strong>but the verification email delivery request failed</strong>. Please try
            resending below or contact support if the issue persists.
          </span>
        </div>
      ) : currentStatus === "provider_unconfigured" ||
        (emailDeliveryConfigured === false && currentStatus !== "smtp_unconfigured") ? (
        <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn-soft p-4 text-xs leading-relaxed text-ink sm:text-sm">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            Your account and workspace were saved,{" "}
            <strong>
              but outbound email provider configuration is missing in this environment
            </strong>
            , so no verification email could be sent. Configure your email provider credentials and
            resend below.
          </span>
        </div>
      ) : currentStatus === "smtp_unconfigured" ? (
        <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn-soft p-4 text-xs leading-relaxed text-ink sm:text-sm">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            Your account and workspace were saved,{" "}
            <strong>but outbound SMTP email delivery is not configured in this environment</strong>,
            so no verification email could be sent. Configure{" "}
            <code className="font-mono">SMTP_HOST</code> and{" "}
            <code className="font-mono">SMTP_FROM_EMAIL</code> (or Mailpit in local dev) and resend
            below.
          </span>
        </div>
      ) : (
        <p className="text-sm leading-relaxed text-ink-secondary">
          Check your inbox for a single-use verification link, or request another link below.
        </p>
      )}

      <form onSubmit={handleResend} className="space-y-4 border-t border-line pt-5">
        <div className="space-y-1.5">
          <label htmlFor="resend-email" className="block text-sm font-medium text-ink">
            Work email
          </label>
          <input
            id="resend-email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="alex@company.com"
            required
            className="h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
          />
        </div>

        {feedback && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-xl border border-ok/30 bg-ok-soft p-3.5 text-xs text-ok sm:text-sm"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{feedback}</span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger-soft p-3.5 text-xs text-danger sm:text-sm"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <ActionButton type="submit" variant="outline" disabled={loading} className="w-full">
          {loading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Sending request...</span>
            </>
          ) : (
            <>
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              <span>Resend Verification Email</span>
            </>
          )}
        </ActionButton>
      </form>

      <p className="border-t border-line pt-4 text-center text-sm text-ink-secondary">
        Already verified?{" "}
        <Link href="/sign-in" className="font-semibold text-accent hover:underline">
          Proceed to sign in
        </Link>
      </p>
    </div>
  );
}
