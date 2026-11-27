"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, CheckCircle2, Loader2, LogOut, ShieldCheck, UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PasswordInput } from "@/components/auth/password-input";
import { ActionButton, ActionLink } from "@/components/ui/button";
import {
  acceptInvitationAuthenticated,
  acceptInvitationNewUser,
  ApiClientError,
  inspectTeamInvitation,
} from "@/lib/api-client";
import { useAuth } from "@/providers/auth-provider";
import type { InvitationInspectResponse } from "@/types/onboarding";

const acceptNewUserSchema = z
  .object({
    full_name: z.string().trim().min(2, "Full name must be at least 2 characters.").max(120),
    password: z
      .string()
      .min(10, "Password must be at least 10 characters long.")
      .max(128, "Password must be 128 characters or fewer."),
    confirm_password: z.string().min(1, "Confirm your password."),
    accept_terms: z.boolean().refine((v) => v === true, {
      message: "You must accept the Terms and Privacy Policy.",
    }),
  })
  .refine((v) => v.password === v.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

type AcceptNewUserValues = z.infer<typeof acceptNewUserSchema>;

export function AcceptInviteView() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { status: authStatus, user, setAuthenticatedUser, reloadUser, signOut } = useAuth();
  const token = searchParams.get("token")?.trim() ?? "";

  const [details, setDetails] = useState<InvitationInspectResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(token));
  const [inspectError, setInspectError] = useState<string | null>(
    token ? null : "Invitation token is missing from this link.",
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const [submittingAccept, setSubmittingAccept] = useState<boolean>(false);
  const [acceptedOrg, setAcceptedOrg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const run = async () => {
      if (!token) return;
      try {
        const resp = await inspectTeamInvitation(token);
        if (!active) return;
        setDetails(resp);
      } catch (err) {
        if (!active) return;
        setInspectError(
          err instanceof ApiClientError
            ? err.message
            : "This team invitation link could not be verified.",
        );
      } finally {
        if (active) setLoading(false);
      }
    };
    void run();
    return () => {
      active = false;
    };
  }, [token, authStatus]);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AcceptNewUserValues>({
    resolver: zodResolver(acceptNewUserSchema),
    defaultValues: {
      full_name: "",
      password: "",
      confirm_password: "",
      accept_terms: false,
    },
  });

  const handleAcceptExistingUser = async () => {
    setActionError(null);
    setSubmittingAccept(true);
    try {
      const resp = await acceptInvitationAuthenticated(token);
      await reloadUser();
      setAcceptedOrg(resp.organization_name);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : "Unable to accept invitation right now.",
      );
    } finally {
      setSubmittingAccept(false);
    }
  };

  const handleNewUserSubmit = async (values: AcceptNewUserValues) => {
    setActionError(null);
    try {
      const resp = await acceptInvitationNewUser({
        token,
        full_name: values.full_name,
        password: values.password,
        confirm_password: values.confirm_password,
        accept_terms: values.accept_terms,
      });
      setAuthenticatedUser(resp.user);
      setAcceptedOrg(details?.organization_name ?? "SupportGPT Workspace");
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to create account and accept invitation.",
      );
    }
  };

  const handleSwitchAccount = async () => {
    await signOut();
    router.replace(`/sign-in?next=${encodeURIComponent(`/accept-invite?token=${token}`)}`);
  };

  if (loading) {
    return (
      <div
        role="status"
        className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-surface p-10 text-center"
      >
        <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
        <p className="text-sm text-ink-secondary">Verifying invitation link...</p>
      </div>
    );
  }

  if (acceptedOrg) {
    return (
      <div className="shadow-sg-card space-y-5 rounded-2xl border border-ok/30 bg-surface p-7 sm:p-9">
        <div className="inline-flex items-center gap-2 rounded-full bg-ok-soft px-3 py-1 text-xs font-semibold text-ok">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>Invitation Accepted</span>
        </div>
        <h2 className="text-xl font-semibold text-ink">Welcome to {acceptedOrg}</h2>
        <p className="text-sm leading-relaxed text-ink-secondary">
          Your workspace membership and assigned organization roles are now active.
        </p>
        <div className="flex flex-wrap gap-3">
          <ActionLink href="/app" size="md">
            Go to Dashboard
          </ActionLink>
          <ActionLink href="/app/settings/team" variant="outline" size="md">
            Team Members
          </ActionLink>
          <ActionLink href="/account/sessions" variant="outline" size="md">
            Active Sessions
          </ActionLink>
        </div>
      </div>
    );
  }

  if (inspectError || !details) {
    return (
      <div className="shadow-sg-card space-y-4 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9">
        <div className="flex items-start gap-2.5 text-danger">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-lg font-semibold text-ink">Invalid Invitation Link</h2>
            <p className="mt-1 text-sm text-ink-secondary">
              {inspectError ?? "The invitation could not be verified."}
            </p>
          </div>
        </div>
        <ActionLink href="/sign-in" variant="outline">
          Return to Sign In
        </ActionLink>
      </div>
    );
  }

  if (!details.valid) {
    return (
      <div className="shadow-sg-card space-y-4 rounded-2xl border border-warn/30 bg-surface p-7 sm:p-9">
        <h2 className="text-lg font-semibold text-ink">
          Invitation {details.status === "expired" ? "Expired" : details.status}
        </h2>
        <p className="text-sm text-ink-secondary">
          This invitation to join <strong className="text-ink">{details.organization_name}</strong>{" "}
          is currently marked as <strong className="text-ink">{details.status}</strong> and can no
          longer be accepted. Ask an organization owner or admin to issue a fresh invitation.
        </p>
        <ActionLink href="/sign-in" variant="outline">
          Go to Sign In
        </ActionLink>
      </div>
    );
  }

  const returnToInviteUrl = `/accept-invite?token=${encodeURIComponent(token)}`;

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9">
      <div className="space-y-2 border-b border-line pb-5">
        <p className="font-mono text-xs tracking-wider text-accent uppercase">
          Workspace Invitation
        </p>
        <h2 className="text-xl font-semibold text-ink">Join {details.organization_name}</h2>
        <p className="text-xs text-ink-secondary">
          Intended recipient: <span className="font-mono text-ink">{details.email_masked}</span>
        </p>
        <div className="flex flex-wrap gap-1.5 pt-1">
          {details.role_names.map((roleName) => (
            <span
              key={roleName}
              className="rounded-md border border-accent/25 bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent"
            >
              {roleName}
            </span>
          ))}
        </div>
      </div>

      {actionError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-sm text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionError}</span>
        </div>
      )}

      {authStatus === "authenticated" && user ? (
        details.email_matches_current_user ? (
          <div className="space-y-4">
            <div className="rounded-xl border border-ok/25 bg-ok-soft p-4 text-xs text-ink">
              Signed in as <strong>{user.email}</strong>. Accept below to join this organization
              with your verified account.
            </div>
            <ActionButton
              type="button"
              onClick={handleAcceptExistingUser}
              disabled={submittingAccept}
              className="w-full"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <span>{submittingAccept ? "Joining Workspace..." : "Accept Invitation"}</span>
            </ActionButton>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-xl border border-warn/30 bg-warn/10 p-4 text-xs leading-relaxed text-ink">
              You are currently signed in as <strong>{user.email}</strong>, which does not match
              this invitation recipient ({details.email_masked}). Sign out and sign in with the
              invited account to accept.
            </div>
            <ActionButton
              type="button"
              variant="outline"
              onClick={handleSwitchAccount}
              className="w-full"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span>Sign Out & Switch Account</span>
            </ActionButton>
          </div>
        )
      ) : (
        <div className="space-y-6">
          <div className="rounded-xl border border-line bg-canvas p-4">
            <p className="text-xs font-semibold text-ink">Already have a SupportGPT account?</p>
            <p className="mt-1 text-xs text-ink-secondary">
              Sign in with your invited email address first to bind this organization cleanly to
              your existing account.
            </p>
            <div className="mt-3">
              <ActionLink
                href={`/sign-in?next=${encodeURIComponent(returnToInviteUrl)}`}
                variant="outline"
                size="sm"
                className="w-full"
              >
                Sign In to Accept Invitation
              </ActionLink>
            </div>
          </div>

          <form onSubmit={handleSubmit(handleNewUserSubmit)} noValidate className="space-y-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-ink">
              <UserPlus className="h-4 w-4 text-accent" aria-hidden="true" />
              <span>New to SupportGPT? Create Account & Join</span>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="invite-full-name" className="block text-xs font-medium text-ink">
                Full name
              </label>
              <input
                id="invite-full-name"
                type="text"
                {...register("full_name")}
                placeholder="Jordan Taylor"
                className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink focus:border-accent focus:outline-none"
              />
              {errors.full_name && (
                <p className="text-xs text-danger">{errors.full_name.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="invite-password" className="block text-xs font-medium text-ink">
                Create password
              </label>
              <PasswordInput
                id="invite-password"
                autoComplete="new-password"
                {...register("password")}
              />
              {errors.password && <p className="text-xs text-danger">{errors.password.message}</p>}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="invite-confirm" className="block text-xs font-medium text-ink">
                Confirm password
              </label>
              <PasswordInput
                id="invite-confirm"
                autoComplete="new-password"
                {...register("confirm_password")}
              />
              {errors.confirm_password && (
                <p className="text-xs text-danger">{errors.confirm_password.message}</p>
              )}
            </div>

            <label className="flex cursor-pointer items-start gap-2.5 text-xs text-ink-secondary">
              <input
                type="checkbox"
                {...register("accept_terms")}
                className="mt-0.5 h-4 w-4 rounded border-line-strong text-accent"
              />
              <span>I accept SupportGPT&apos;s enterprise workspace terms and privacy policy.</span>
            </label>
            {errors.accept_terms && (
              <p className="text-xs text-danger">{errors.accept_terms.message}</p>
            )}

            <ActionButton type="submit" disabled={isSubmitting} className="w-full">
              {isSubmitting ? "Creating Account..." : "Create Account & Accept Invitation"}
            </ActionButton>
          </form>

          <p className="text-center text-xs text-ink-muted">
            <Link href="/" className="underline underline-offset-4">
              Return to public site
            </Link>
          </p>
        </div>
      )}
    </div>
  );
}
