"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PasswordInput } from "@/components/auth/password-input";
import { ActionButton, ActionLink } from "@/components/ui/button";
import { ApiClientError, resetPasswordConfirm } from "@/lib/api-client";

const resetSchema = z
  .object({
    new_password: z
      .string()
      .refine((val) => val.trim().length > 0, "Password cannot be empty.")
      .refine((val) => val.length >= 10, "Password must be at least 10 characters long.")
      .refine((val) => val.length <= 128, "Password must be 128 characters or fewer."),
    confirm_password: z.string().min(1, "Please confirm your new password."),
  })
  .refine((data) => data.new_password === data.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

type ResetValues = z.infer<typeof resetSchema>;

export function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const token = searchParams.get("token")?.trim() ?? "";

  const [completed, setCompleted] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ResetValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: { new_password: "", confirm_password: "" },
  });

  if (!token) {
    return (
      <div className="shadow-sg-card space-y-5 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9">
        <h2 className="text-xl font-semibold text-ink">Invalid reset link</h2>
        <p className="text-sm leading-relaxed text-ink-secondary">
          This password reset link is missing a token. Request a fresh password reset email.
        </p>
        <div className="flex flex-col gap-3 sm:flex-row">
          <ActionLink href="/forgot-password" className="flex-1">
            Request Password Reset
          </ActionLink>
          <ActionLink href="/sign-in" variant="outline" className="flex-1">
            Return to Sign In
          </ActionLink>
        </div>
      </div>
    );
  }

  if (completed) {
    return (
      <div
        role="status"
        className="shadow-sg-card space-y-5 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9"
      >
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-ok-soft text-ok">
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-xl font-semibold text-ink">Password updated</h2>
            <p className="mt-1 text-sm text-ink-secondary">
              All previous sessions have been signed out for security. Redirecting to sign in...
            </p>
          </div>
        </div>
        <ActionLink href="/sign-in?reset=success" className="w-full">
          Continue to Sign In
        </ActionLink>
      </div>
    );
  }

  const onSubmit = async (values: ResetValues) => {
    setServerError(null);
    try {
      await resetPasswordConfirm({
        token,
        new_password: values.new_password,
        confirm_password: values.confirm_password,
      });
      setCompleted(true);
      router.replace("/sign-in?reset=success");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.message);
      } else {
        setServerError("Unable to reach the SupportGPT API server.");
      }
    }
  };

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="shadow-sg-card space-y-5 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9"
    >
      <div className="space-y-1.5">
        <h2 className="text-xl font-semibold text-ink">Choose a new password</h2>
        <p className="text-sm text-ink-secondary">
          Use 10–128 characters. Updating your password revokes all existing sessions.
        </p>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="reset-password" className="block text-sm font-medium text-ink">
          New password <span className="text-danger">*</span>
        </label>
        <PasswordInput
          id="reset-password"
          autoComplete="new-password"
          required
          hasError={Boolean(errors.new_password)}
          aria-invalid={Boolean(errors.new_password)}
          aria-describedby={errors.new_password ? "reset-password-error" : undefined}
          {...register("new_password")}
          placeholder="At least 10 characters"
        />
        {errors.new_password && (
          <p id="reset-password-error" className="text-xs text-danger">
            {errors.new_password.message}
          </p>
        )}
      </div>

      <div className="space-y-1.5">
        <label htmlFor="reset-confirm-password" className="block text-sm font-medium text-ink">
          Confirm new password <span className="text-danger">*</span>
        </label>
        <PasswordInput
          id="reset-confirm-password"
          autoComplete="new-password"
          required
          hasError={Boolean(errors.confirm_password)}
          aria-invalid={Boolean(errors.confirm_password)}
          aria-describedby={errors.confirm_password ? "reset-confirm-error" : undefined}
          {...register("confirm_password")}
          placeholder="Re-enter new password"
        />
        {errors.confirm_password && (
          <p id="reset-confirm-error" className="text-xs text-danger">
            {errors.confirm_password.message}
          </p>
        )}
      </div>

      {serverError && (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{serverError}</span>
          </div>
          <p className="pl-6.5 text-xs">
            <Link href="/forgot-password" className="font-semibold underline underline-offset-4">
              Request a fresh reset link
            </Link>
          </p>
        </div>
      )}

      <ActionButton type="submit" size="lg" disabled={isSubmitting} className="w-full">
        {isSubmitting ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Updating password...</span>
          </>
        ) : (
          <>
            <span>Reset Password</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </>
        )}
      </ActionButton>
    </form>
  );
}
