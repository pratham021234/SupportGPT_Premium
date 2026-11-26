"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PasswordInput } from "@/components/auth/password-input";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, loginWithPassword } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { useAuth } from "@/providers/auth-provider";

const signInSchema = z.object({
  email: z.string().trim().min(1, "Email is required.").email("Enter a valid email address."),
  password: z.string().min(1, "Password is required.").max(128),
  remember_me: z.boolean(),
});

type SignInValues = z.infer<typeof signInSchema>;

function safeRedirectPath(rawNext: string | null): string {
  if (!rawNext || !rawNext.startsWith("/") || rawNext.startsWith("//")) {
    return "/account/sessions";
  }
  return rawNext;
}

export function SignInForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeRedirectPath(searchParams.get("next"));
  const resetSucceeded = searchParams.get("reset") === "success";

  const { status, setAuthenticatedUser } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null);

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(nextPath);
    }
  }, [status, router, nextPath]);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignInValues>({
    resolver: zodResolver(signInSchema),
    defaultValues: {
      email: "",
      password: "",
      remember_me: false,
    },
  });

  const onSubmit = async (values: SignInValues) => {
    setServerError(null);
    setUnverifiedEmail(null);
    try {
      const resp = await loginWithPassword(values);
      setAuthenticatedUser(resp.user);
      router.replace(nextPath);
    } catch (error) {
      if (error instanceof ApiClientError) {
        if (error.code === "email_not_verified") {
          setUnverifiedEmail(values.email.trim().toLowerCase());
        }
        setServerError(error.message);
      } else {
        setServerError(
          "Could not reach the SupportGPT API server. Please ensure the backend is running.",
        );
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
        <h2 className="text-xl font-semibold text-ink">Sign in to SupportGPT</h2>
        <p className="text-sm text-ink-secondary">
          Access your organization profile and active security sessions.
        </p>
      </div>

      {resetSucceeded && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-ok/30 bg-ok-soft p-4 text-sm text-ok"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Password updated. Sign in with your new credentials.</span>
        </div>
      )}

      <div className="space-y-1.5">
        <label htmlFor="signin-email" className="block text-sm font-medium text-ink">
          Work email <span className="text-danger">*</span>
        </label>
        <input
          id="signin-email"
          type="email"
          autoComplete="email"
          required
          aria-invalid={Boolean(errors.email)}
          aria-describedby={errors.email ? "signin-email-error" : undefined}
          {...register("email")}
          placeholder="alex@company.com"
          className={cn(
            "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
            errors.email && "border-danger",
          )}
        />
        {errors.email && (
          <p id="signin-email-error" className="text-xs text-danger">
            {errors.email.message}
          </p>
        )}
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <label htmlFor="signin-password" className="block text-sm font-medium text-ink">
            Password <span className="text-danger">*</span>
          </label>
          <Link href="/forgot-password" className="text-xs font-medium text-accent hover:underline">
            Forgot password?
          </Link>
        </div>
        <PasswordInput
          id="signin-password"
          autoComplete="current-password"
          required
          hasError={Boolean(errors.password)}
          aria-invalid={Boolean(errors.password)}
          aria-describedby={errors.password ? "signin-password-error" : undefined}
          {...register("password")}
          placeholder="Enter your password"
        />
        {errors.password && (
          <p id="signin-password-error" className="text-xs text-danger">
            {errors.password.message}
          </p>
        )}
      </div>

      <label className="flex items-center gap-2.5 text-sm">
        <input
          type="checkbox"
          {...register("remember_me")}
          className="h-4 w-4 rounded border-line-strong text-accent focus:ring-accent"
        />
        <span className="text-xs text-ink-secondary sm:text-sm">
          Keep me signed in for 30 days on this trusted browser
        </span>
      </label>

      {serverError && (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{serverError}</span>
          </div>
          {unverifiedEmail && (
            <p className="pl-6.5 text-xs">
              <Link
                href={`/verification-pending?email=${encodeURIComponent(unverifiedEmail)}`}
                className="font-semibold underline underline-offset-4"
              >
                Go to email verification &amp; resend link
              </Link>
            </p>
          )}
        </div>
      )}

      <ActionButton type="submit" size="lg" disabled={isSubmitting} className="w-full">
        {isSubmitting ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Signing in...</span>
          </>
        ) : (
          <>
            <span>Sign In</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </>
        )}
      </ActionButton>

      <p className="border-t border-line pt-4 text-center text-sm text-ink-secondary">
        New organization?{" "}
        <Link href="/sign-up" className="font-semibold text-accent hover:underline">
          Create an account
        </Link>
      </p>
    </form>
  );
}
