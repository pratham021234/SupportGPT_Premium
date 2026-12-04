"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, ArrowRight, CheckCircle2, Info, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, forgotPasswordRequest } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import type { GenericActionResponse } from "@/types/auth";

const forgotSchema = z.object({
  email: z.string().trim().min(1, "Email is required.").email("Enter a valid email address."),
});

type ForgotValues = z.infer<typeof forgotSchema>;

export function ForgotPasswordForm() {
  const [response, setResponse] = useState<GenericActionResponse | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: { email: "" },
  });

  const onSubmit = async (values: ForgotValues) => {
    setServerError(null);
    try {
      const result = await forgotPasswordRequest(values.email);
      setResponse(result);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.message);
      } else {
        setServerError("Unable to reach the SupportGPT API server.");
      }
    }
  };

  if (response) {
    const isDeliveryFailed = response.delivery_status === "delivery_failed";
    return (
      <div
        role={isDeliveryFailed ? "alert" : "status"}
        aria-live="polite"
        className="shadow-sg-card space-y-5 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9"
      >
        <div className="flex items-start gap-3">
          <div
            className={cn(
              "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl",
              isDeliveryFailed ? "bg-danger-soft text-danger" : "bg-ok-soft text-ok",
            )}
          >
            {isDeliveryFailed ? (
              <AlertCircle className="h-5 w-5" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            )}
          </div>
          <div className="space-y-1">
            <p
              className={cn(
                "font-mono text-xs font-medium uppercase",
                isDeliveryFailed ? "text-danger" : "text-ok",
              )}
            >
              {isDeliveryFailed ? "Delivery Failed" : "Request Processed"}
            </p>
            <h2 className="text-xl font-semibold text-ink">
              {isDeliveryFailed
                ? "Could not deliver password reset email"
                : "Check your email instructions"}
            </h2>
          </div>
        </div>

        <p className="text-sm leading-relaxed text-ink-secondary">
          {isDeliveryFailed
            ? "We could not deliver the password reset email right now. Please try again shortly."
            : response.message}
        </p>

        {(response.email_delivery_configured === false ||
          response.delivery_status === "provider_unconfigured" ||
          response.delivery_status === "smtp_unconfigured") && (
          <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn-soft p-4 text-xs leading-relaxed text-ink">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
            <span>
              Outbound email delivery is not configured in this environment, so no external email
              was sent.
            </span>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-line pt-4">
          <Link href="/sign-in" className="text-sm font-semibold text-accent hover:underline">
            Return to sign in
          </Link>
          {isDeliveryFailed && (
            <button
              type="button"
              onClick={() => setResponse(null)}
              className="text-sm font-semibold text-ink-secondary hover:text-ink hover:underline"
            >
              Try again
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="shadow-sg-card space-y-5 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9"
    >
      <div className="space-y-1.5">
        <h2 className="text-xl font-semibold text-ink">Reset your password</h2>
        <p className="text-sm text-ink-secondary">
          Enter your work email address to receive a single-use password reset link.
        </p>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="forgot-email" className="block text-sm font-medium text-ink">
          Work email <span className="text-danger">*</span>
        </label>
        <input
          id="forgot-email"
          type="email"
          autoComplete="email"
          required
          aria-invalid={Boolean(errors.email)}
          aria-describedby={errors.email ? "forgot-email-error" : undefined}
          {...register("email")}
          placeholder="alex@company.com"
          className={cn(
            "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
            errors.email && "border-danger",
          )}
        />
        {errors.email && (
          <p id="forgot-email-error" className="text-xs text-danger">
            {errors.email.message}
          </p>
        )}
      </div>

      {serverError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{serverError}</span>
        </div>
      )}

      <ActionButton type="submit" size="lg" disabled={isSubmitting} className="w-full">
        {isSubmitting ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Submitting...</span>
          </>
        ) : (
          <>
            <span>Send Reset Instructions</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </>
        )}
      </ActionButton>

      <p className="border-t border-line pt-4 text-center text-sm text-ink-secondary">
        Remembered your password?{" "}
        <Link href="/sign-in" className="font-semibold text-accent hover:underline">
          Return to sign in
        </Link>
      </p>
    </form>
  );
}
