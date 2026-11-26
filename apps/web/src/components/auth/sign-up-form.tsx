"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, ArrowRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PasswordInput } from "@/components/auth/password-input";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, registerOwner } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { useAuth } from "@/providers/auth-provider";

const signUpSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(2, "Full name must be at least 2 characters.")
      .max(120, "Full name must be 120 characters or fewer."),
    work_email: z
      .string()
      .trim()
      .min(1, "Work email is required.")
      .email("Enter a valid work email address."),
    organization_name: z
      .string()
      .trim()
      .min(2, "Organization name must be at least 2 characters.")
      .max(160, "Organization name must be 160 characters or fewer."),
    password: z
      .string()
      .refine((val) => val.trim().length > 0, "Password cannot be empty.")
      .refine((val) => val.length >= 10, "Password must be at least 10 characters long.")
      .refine((val) => val.length <= 128, "Password must be 128 characters or fewer."),
    confirm_password: z.string().min(1, "Please confirm your password."),
    accept_terms: z.boolean().refine((val) => val === true, {
      message: "You must accept the Terms and Privacy Policy.",
    }),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

type SignUpValues = z.infer<typeof signUpSchema>;

export function SignUpForm() {
  const router = useRouter();
  const { status } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);

  useEffect(() => {
    if (status === "authenticated") {
      router.replace("/account/sessions");
    }
  }, [status, router]);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignUpValues>({
    resolver: zodResolver(signUpSchema),
    defaultValues: {
      full_name: "",
      work_email: "",
      organization_name: "",
      password: "",
      confirm_password: "",
      accept_terms: false,
    },
  });

  const onSubmit = async (values: SignUpValues) => {
    setServerError(null);
    try {
      const response = await registerOwner(values);
      const params = new URLSearchParams({
        email: response.email,
        sent: response.verification_email_sent ? "true" : "false",
        status: response.delivery_status,
      });
      router.push(`/verification-pending?${params.toString()}`);
    } catch (error) {
      if (error instanceof ApiClientError) {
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
        <h2 className="text-xl font-semibold text-ink">Create your workspace</h2>
        <p className="text-sm text-ink-secondary">
          Register as an Organization Owner. Email verification is required before signing in.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label htmlFor="signup-full-name" className="block text-sm font-medium text-ink">
            Full name <span className="text-danger">*</span>
          </label>
          <input
            id="signup-full-name"
            type="text"
            autoComplete="name"
            required
            aria-invalid={Boolean(errors.full_name)}
            aria-describedby={errors.full_name ? "signup-full-name-error" : undefined}
            {...register("full_name")}
            placeholder="Alex Rivera"
            className={cn(
              "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
              errors.full_name && "border-danger",
            )}
          />
          {errors.full_name && (
            <p id="signup-full-name-error" className="text-xs text-danger">
              {errors.full_name.message}
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <label htmlFor="signup-work-email" className="block text-sm font-medium text-ink">
            Work email <span className="text-danger">*</span>
          </label>
          <input
            id="signup-work-email"
            type="email"
            autoComplete="email"
            required
            aria-invalid={Boolean(errors.work_email)}
            aria-describedby={errors.work_email ? "signup-work-email-error" : undefined}
            {...register("work_email")}
            placeholder="alex@company.com"
            className={cn(
              "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
              errors.work_email && "border-danger",
            )}
          />
          {errors.work_email && (
            <p id="signup-work-email-error" className="text-xs text-danger">
              {errors.work_email.message}
            </p>
          )}
        </div>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="signup-org-name" className="block text-sm font-medium text-ink">
          Organization name <span className="text-danger">*</span>
        </label>
        <input
          id="signup-org-name"
          type="text"
          autoComplete="organization"
          required
          aria-invalid={Boolean(errors.organization_name)}
          aria-describedby={errors.organization_name ? "signup-org-name-error" : undefined}
          {...register("organization_name")}
          placeholder="Acme Support Operations"
          className={cn(
            "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
            errors.organization_name && "border-danger",
          )}
        />
        {errors.organization_name && (
          <p id="signup-org-name-error" className="text-xs text-danger">
            {errors.organization_name.message}
          </p>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label htmlFor="signup-password" className="block text-sm font-medium text-ink">
            Password <span className="text-danger">*</span>
          </label>
          <PasswordInput
            id="signup-password"
            autoComplete="new-password"
            required
            hasError={Boolean(errors.password)}
            aria-invalid={Boolean(errors.password)}
            aria-describedby={errors.password ? "signup-password-error" : "signup-password-hint"}
            {...register("password")}
            placeholder="At least 10 characters"
          />
          {errors.password ? (
            <p id="signup-password-error" className="text-xs text-danger">
              {errors.password.message}
            </p>
          ) : (
            <p id="signup-password-hint" className="text-xs text-ink-muted">
              10–128 characters. Passphrases supported.
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <label htmlFor="signup-confirm-password" className="block text-sm font-medium text-ink">
            Confirm password <span className="text-danger">*</span>
          </label>
          <PasswordInput
            id="signup-confirm-password"
            autoComplete="new-password"
            required
            hasError={Boolean(errors.confirm_password)}
            aria-invalid={Boolean(errors.confirm_password)}
            aria-describedby={errors.confirm_password ? "signup-confirm-password-error" : undefined}
            {...register("confirm_password")}
            placeholder="Re-enter password"
          />
          {errors.confirm_password && (
            <p id="signup-confirm-password-error" className="text-xs text-danger">
              {errors.confirm_password.message}
            </p>
          )}
        </div>
      </div>

      <div className="space-y-1.5">
        <label className="flex items-start gap-2.5 text-sm">
          <input
            type="checkbox"
            {...register("accept_terms")}
            aria-invalid={Boolean(errors.accept_terms)}
            aria-describedby={errors.accept_terms ? "signup-terms-error" : undefined}
            className="mt-1 h-4 w-4 rounded border-line-strong text-accent focus:ring-accent"
          />
          <span className="text-xs leading-relaxed text-ink-secondary sm:text-sm">
            I accept the{" "}
            <Link
              href="/about#trust"
              className="font-medium text-accent underline underline-offset-4 hover:opacity-85"
            >
              Trust &amp; Accountability terms
            </Link>{" "}
            and{" "}
            <Link
              href="/faq?category=security"
              className="font-medium text-accent underline underline-offset-4 hover:opacity-85"
            >
              Security &amp; Privacy practices
            </Link>
            . <span className="text-danger">*</span>
          </span>
        </label>
        {errors.accept_terms && (
          <p id="signup-terms-error" className="text-xs text-danger">
            {errors.accept_terms.message}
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
            <span>Creating workspace...</span>
          </>
        ) : (
          <>
            <span>Create Organization Account</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </>
        )}
      </ActionButton>

      <p className="border-t border-line pt-4 text-center text-sm text-ink-secondary">
        Already have an account?{" "}
        <Link href="/sign-in" className="font-semibold text-accent hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  );
}
