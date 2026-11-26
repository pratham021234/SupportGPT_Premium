"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, CheckCircle2, Info, Loader2, Send } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { ActionButton } from "@/components/ui/button";
import { ApiClientError, submitContactEnquiry } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import type { ContactSubmissionResponse, EnquiryType } from "@/types/api";

const ENQUIRY_OPTIONS: readonly {
  value: EnquiryType;
  title: string;
  description: string;
}[] = [
  {
    value: "sales",
    title: "Sales enquiry",
    description: "Discuss pilot onboarding, workspace sizing, or custom enterprise terms.",
  },
  {
    value: "product",
    title: "Product enquiry",
    description: "Ask about AI verification, knowledge indexing, or support workflows.",
  },
  {
    value: "partnership",
    title: "Partnership enquiry",
    description: "Explore integration, implementation, or technology partnerships.",
  },
  {
    value: "general",
    title: "General enquiry",
    description: "Send any other question to the SupportGPT team.",
  },
] as const;

const contactFormSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(2, "Please enter your full name (at least 2 characters).")
    .max(120, "Full name must be 120 characters or fewer."),
  work_email: z
    .string()
    .trim()
    .min(1, "Work email is required.")
    .email("Please enter a valid work email address."),
  company: z
    .string()
    .trim()
    .min(1, "Company or organization name is required.")
    .max(160, "Company name must be 160 characters or fewer."),
  enquiry_type: z.enum(["sales", "product", "partnership", "general"]),
  subject: z
    .string()
    .trim()
    .min(3, "Subject must be at least 3 characters.")
    .max(200, "Subject must be 200 characters or fewer."),
  message: z
    .string()
    .trim()
    .min(15, "Please share at least 15 characters describing your enquiry.")
    .max(5000, "Message must be 5,000 characters or fewer."),
  website: z.string().max(200).optional(),
});

type ContactFormValues = z.infer<typeof contactFormSchema>;

function resolveInitialEnquiry(param: string | null): EnquiryType {
  if (param === "sales" || param === "product" || param === "partnership" || param === "general") {
    return param;
  }
  return "sales";
}

function buildPayloadKey(values: ContactFormValues): string {
  return [
    values.work_email.trim().toLowerCase(),
    values.enquiry_type,
    values.subject.trim().toLowerCase(),
    values.message.trim().toLowerCase(),
  ].join("|");
}

export function ContactForm() {
  const searchParams = useSearchParams();
  const initialEnquiry = resolveInitialEnquiry(searchParams.get("enquiry"));
  const initialPlan = searchParams.get("plan");
  const initialSubject = initialPlan
    ? `SupportGPT ${initialPlan.charAt(0).toUpperCase() + initialPlan.slice(1)} tier enquiry`
    : "";

  const [submissionResult, setSubmissionResult] = useState<ContactSubmissionResponse | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [lastSubmittedKey, setLastSubmittedKey] = useState<string | null>(null);

  const {
    register,
    control,
    handleSubmit,
    setValue,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ContactFormValues>({
    resolver: zodResolver(contactFormSchema),
    defaultValues: {
      full_name: "",
      work_email: "",
      company: "",
      enquiry_type: initialEnquiry,
      subject: initialSubject,
      message: "",
      website: "",
    },
  });

  const selectedEnquiry = useWatch({ control, name: "enquiry_type" });

  const onSubmit = async (values: ContactFormValues) => {
    setServerError(null);
    const payloadKey = buildPayloadKey(values);
    if (lastSubmittedKey === payloadKey) {
      setServerError(
        "This exact enquiry was already submitted. Modify your message before sending a new enquiry.",
      );
      return;
    }

    try {
      const response = await submitContactEnquiry({
        full_name: values.full_name,
        work_email: values.work_email,
        company: values.company,
        enquiry_type: values.enquiry_type,
        subject: values.subject,
        message: values.message,
        website: values.website ?? "",
      });
      setLastSubmittedKey(payloadKey);
      setSubmissionResult(response);
      reset({
        full_name: "",
        work_email: "",
        company: "",
        enquiry_type: values.enquiry_type,
        subject: "",
        message: "",
        website: "",
      });
    } catch (error) {
      if (error instanceof ApiClientError) {
        setServerError(error.message);
      } else {
        setServerError(
          "Could not reach the SupportGPT API server to store your enquiry. Please verify the backend service is running and try again.",
        );
      }
    }
  };

  if (submissionResult) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9"
      >
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-ok-soft text-ok">
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="font-mono text-xs font-medium tracking-wider text-ok uppercase">
              Enquiry Recorded
            </p>
            <h2 className="text-xl font-semibold text-ink">Thank you — your message was saved</h2>
          </div>
        </div>

        <p className="text-sm leading-relaxed text-ink-secondary">{submissionResult.message}</p>

        <dl className="divide-y divide-line rounded-xl border border-line bg-canvas text-xs">
          <div className="flex flex-wrap justify-between gap-2 px-4 py-3">
            <dt className="font-medium text-ink-muted">Reference ID</dt>
            <dd className="font-mono text-ink">{submissionResult.id}</dd>
          </div>
          <div className="flex flex-wrap justify-between gap-2 px-4 py-3">
            <dt className="font-medium text-ink-muted">Persistence Status</dt>
            <dd className="font-mono text-ink">{submissionResult.delivery_status}</dd>
          </div>
          <div className="flex flex-wrap justify-between gap-2 px-4 py-3">
            <dt className="font-medium text-ink-muted">Email Notification</dt>
            <dd className="font-medium text-ink">
              {submissionResult.email_delivery_configured
                ? "Configured & queued"
                : "Not configured in this environment"}
            </dd>
          </div>
        </dl>

        {!submissionResult.email_delivery_configured && (
          <div className="flex items-start gap-2.5 rounded-xl border border-line bg-elevated/60 p-4 text-xs leading-relaxed text-ink-secondary">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
            <span>
              Your enquiry is persisted in the backend database. Configure{" "}
              <code className="font-mono">SMTP_HOST</code> and{" "}
              <code className="font-mono">CONTACT_NOTIFICATION_EMAIL</code> in backend environment
              settings to enable outbound email notifications.
            </span>
          </div>
        )}

        <div>
          <ActionButton type="button" variant="outline" onClick={() => setSubmissionResult(null)}>
            Submit another enquiry
          </ActionButton>
        </div>
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-6 sm:p-9"
    >
      <div className="space-y-2">
        <h2 className="text-xl font-semibold text-ink">Send an enquiry</h2>
        <p className="text-sm text-ink-secondary">
          Fields marked with <span className="font-semibold text-danger">*</span> are required.
        </p>
      </div>

      {/* Enquiry Type Selector */}
      <fieldset className="space-y-2.5">
        <legend className="text-sm font-medium text-ink">
          Enquiry type <span className="text-danger">*</span>
        </legend>
        <div className="grid gap-2.5 sm:grid-cols-2">
          {ENQUIRY_OPTIONS.map((option) => {
            const active = selectedEnquiry === option.value;
            return (
              <button
                key={option.value}
                type="button"
                onClick={() =>
                  setValue("enquiry_type", option.value, {
                    shouldValidate: true,
                    shouldDirty: true,
                  })
                }
                aria-pressed={active}
                className={cn(
                  "rounded-xl border p-3.5 text-left transition-all",
                  active
                    ? "shadow-sg-xs border-accent bg-accent-soft/50"
                    : "border-line bg-canvas hover:border-line-strong",
                )}
              >
                <span className="block text-sm font-semibold text-ink">{option.title}</span>
                <span className="mt-0.5 block text-xs leading-snug text-ink-secondary">
                  {option.description}
                </span>
              </button>
            );
          })}
        </div>
      </fieldset>

      <div className="grid gap-5 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label htmlFor="contact-full-name" className="block text-sm font-medium text-ink">
            Full name <span className="text-danger">*</span>
          </label>
          <input
            id="contact-full-name"
            type="text"
            autoComplete="name"
            required
            aria-invalid={Boolean(errors.full_name)}
            aria-describedby={errors.full_name ? "contact-full-name-error" : undefined}
            {...register("full_name")}
            placeholder="Alex Rivera"
            className={cn(
              "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
              errors.full_name && "border-danger",
            )}
          />
          {errors.full_name && (
            <p id="contact-full-name-error" className="text-xs text-danger">
              {errors.full_name.message}
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <label htmlFor="contact-work-email" className="block text-sm font-medium text-ink">
            Work email <span className="text-danger">*</span>
          </label>
          <input
            id="contact-work-email"
            type="email"
            autoComplete="email"
            required
            aria-invalid={Boolean(errors.work_email)}
            aria-describedby={errors.work_email ? "contact-work-email-error" : undefined}
            {...register("work_email")}
            placeholder="alex@company.com"
            className={cn(
              "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
              errors.work_email && "border-danger",
            )}
          />
          {errors.work_email && (
            <p id="contact-work-email-error" className="text-xs text-danger">
              {errors.work_email.message}
            </p>
          )}
        </div>
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label htmlFor="contact-company" className="block text-sm font-medium text-ink">
            Company <span className="text-danger">*</span>
          </label>
          <input
            id="contact-company"
            type="text"
            autoComplete="organization"
            required
            aria-invalid={Boolean(errors.company)}
            aria-describedby={errors.company ? "contact-company-error" : undefined}
            {...register("company")}
            placeholder="Northstar Systems"
            className={cn(
              "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
              errors.company && "border-danger",
            )}
          />
          {errors.company && (
            <p id="contact-company-error" className="text-xs text-danger">
              {errors.company.message}
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <label htmlFor="contact-subject" className="block text-sm font-medium text-ink">
            Subject <span className="text-danger">*</span>
          </label>
          <input
            id="contact-subject"
            type="text"
            required
            aria-invalid={Boolean(errors.subject)}
            aria-describedby={errors.subject ? "contact-subject-error" : undefined}
            {...register("subject")}
            placeholder="Support workflow & verification overview"
            className={cn(
              "h-11 w-full rounded-xl border border-line bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
              errors.subject && "border-danger",
            )}
          />
          {errors.subject && (
            <p id="contact-subject-error" className="text-xs text-danger">
              {errors.subject.message}
            </p>
          )}
        </div>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="contact-message" className="block text-sm font-medium text-ink">
          Message <span className="text-danger">*</span>
        </label>
        <textarea
          id="contact-message"
          rows={5}
          required
          aria-invalid={Boolean(errors.message)}
          aria-describedby={errors.message ? "contact-message-error" : undefined}
          {...register("message")}
          placeholder="Tell us about your support channels, knowledge sources, and what you want to evaluate with SupportGPT..."
          className={cn(
            "w-full rounded-xl border border-line bg-canvas p-3.5 text-sm leading-relaxed text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none",
            errors.message && "border-danger",
          )}
        />
        {errors.message && (
          <p id="contact-message-error" className="text-xs text-danger">
            {errors.message.message}
          </p>
        )}
      </div>

      {/* Honeypot trap hidden from assistive tech and human visitors */}
      <div className="sr-only" aria-hidden="true">
        <label htmlFor="contact-website">Leave this field empty</label>
        <input
          id="contact-website"
          type="text"
          tabIndex={-1}
          autoComplete="off"
          {...register("website")}
        />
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

      <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
        <p className="text-xs text-ink-muted">
          Protected by backend validation, rate limiting, and duplicate detection.
        </p>

        <ActionButton type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Submitting...</span>
            </>
          ) : (
            <>
              <Send className="h-4 w-4" aria-hidden="true" />
              <span>Submit Enquiry</span>
            </>
          )}
        </ActionButton>
      </div>
    </form>
  );
}
