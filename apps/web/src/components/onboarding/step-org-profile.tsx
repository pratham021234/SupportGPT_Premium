"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  fetchOrganizationProfile,
  updateOrganizationProfile,
} from "@/lib/api-client";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

const profileSchema = z.object({
  name: z.string().trim().min(2, "Organization name is required.").max(160),
  website_url: z.string().trim().max(320).optional().or(z.literal("")),
  industry: z.string().trim().max(120).optional().or(z.literal("")),
  company_size: z.string().trim().max(64).optional().or(z.literal("")),
  country: z.string().trim().min(2, "Country is required.").max(120),
  timezone: z.string().trim().min(2, "Time zone is required.").max(64),
  default_language: z.string().trim().min(2, "Default language is required.").max(32),
  support_email: z.string().trim().email("Enter a valid support email address."),
  description: z.string().trim().max(1000).optional().or(z.literal("")),
});

type ProfileValues = z.infer<typeof profileSchema>;

export function StepOrgProfile() {
  const router = useRouter();
  const { user, reloadUser } = useAuth();
  const { refreshState } = useOnboarding();
  const canEdit = hasOrgPermission(user, "organization.update");

  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [serverError, setServerError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      name: "",
      website_url: "",
      industry: "",
      company_size: "",
      country: "",
      timezone: "UTC",
      default_language: "en",
      support_email: "",
      description: "",
    },
  });

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await fetchOrganizationProfile();
        if (!active) return;
        setVersion(data.onboarding_version);
        reset({
          name: data.name,
          website_url: data.website_url ?? "",
          industry: data.industry ?? "",
          company_size: data.company_size ?? "",
          country: data.country ?? "",
          timezone: data.timezone ?? "UTC",
          default_language: data.default_language ?? "en",
          support_email: data.support_email ?? "",
          description: data.description ?? "",
        });
      } catch (err) {
        if (!active) return;
        setServerError(
          err instanceof ApiClientError ? err.message : "Failed to load organization profile.",
        );
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [reset]);

  const onSubmit = async (values: ProfileValues) => {
    setServerError(null);
    setSavedNotice(null);
    try {
      const updated = await updateOrganizationProfile({
        name: values.name,
        website_url: values.website_url || null,
        industry: values.industry || null,
        company_size: values.company_size || null,
        country: values.country,
        timezone: values.timezone,
        default_language: values.default_language,
        support_email: values.support_email,
        description: values.description || null,
        expected_version: version,
      });
      setVersion(updated.onboarding_version);
      setSavedNotice("Organization profile saved.");
      await Promise.all([refreshState(), reloadUser()]);
      router.push("/app/onboarding/workspace");
    } catch (err) {
      setServerError(
        err instanceof ApiClientError ? err.message : "Could not save organization profile.",
      );
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Loading organization profile...</span>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8"
    >
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 2 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">Organization Profile</h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Configure official company details, regional defaults, and public support contact email.
        </p>
      </div>

      {!canEdit && (
        <div className="rounded-xl border border-warn/30 bg-warn/10 p-3.5 text-xs text-ink">
          Read-only view: permission <code className="font-mono">organization.update</code> is
          required to edit organization profile fields.
        </div>
      )}

      {serverError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{serverError}</span>
        </div>
      )}

      {savedNotice && (
        <div className="flex items-center gap-2 rounded-xl border border-ok/30 bg-ok/10 p-3 text-xs text-ok">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{savedNotice}</span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Organization Display Name *</span>
          <input
            type="text"
            disabled={!canEdit}
            {...register("name")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
          {errors.name && <p className="text-xs text-danger">{errors.name.message}</p>}
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Support Contact Email *</span>
          <input
            type="email"
            disabled={!canEdit}
            placeholder="support@company.com"
            {...register("support_email")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
          {errors.support_email && (
            <p className="text-xs text-danger">{errors.support_email.message}</p>
          )}
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Company Website</span>
          <input
            type="url"
            disabled={!canEdit}
            placeholder="https://company.com"
            {...register("website_url")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Industry</span>
          <input
            type="text"
            disabled={!canEdit}
            placeholder="SaaS / Financial Technology"
            {...register("industry")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Organization Size</span>
          <select
            disabled={!canEdit}
            {...register("company_size")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          >
            <option value="">Select size...</option>
            <option value="1-10">1–10 employees</option>
            <option value="11-50">11–50 employees</option>
            <option value="51-200">51–200 employees</option>
            <option value="201-1000">201–1,000 employees</option>
            <option value="1000+">1,000+ employees</option>
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Country *</span>
          <input
            type="text"
            disabled={!canEdit}
            placeholder="United States"
            {...register("country")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
          {errors.country && <p className="text-xs text-danger">{errors.country.message}</p>}
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Time Zone *</span>
          <input
            type="text"
            disabled={!canEdit}
            placeholder="America/New_York"
            {...register("timezone")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          />
          {errors.timezone && <p className="text-xs text-danger">{errors.timezone.message}</p>}
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Default Language *</span>
          <select
            disabled={!canEdit}
            {...register("default_language")}
            className="h-10 w-full rounded-xl border border-line-strong bg-canvas px-3 text-sm text-ink disabled:opacity-65"
          >
            <option value="en">English (en)</option>
            <option value="es">Spanish (es)</option>
            <option value="fr">French (fr)</option>
            <option value="de">German (de)</option>
            <option value="pt">Portuguese (pt)</option>
          </select>
        </label>
      </div>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-ink">Organization Description</span>
        <textarea
          rows={3}
          disabled={!canEdit}
          {...register("description")}
          placeholder="Brief overview of your products and customer support scope."
          className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink disabled:opacity-65"
        />
      </label>

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="submit" disabled={!canEdit || isSubmitting}>
          <span>{isSubmitting ? "Saving..." : "Save & Continue"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </form>
  );
}
