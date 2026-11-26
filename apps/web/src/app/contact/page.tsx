import type { Metadata } from "next";
import { Building2, Handshake, HelpCircle, Mail, MessageSquareText, Sparkles } from "lucide-react";
import { Suspense } from "react";
import { ContactForm } from "@/components/marketing/contact-form";
import { PageHero } from "@/components/marketing/page-hero";
import { env } from "@/lib/env";

export const metadata: Metadata = {
  title: "Contact Us",
  description:
    "Reach the SupportGPT team for sales, product architecture, partnership, or general enquiries.",
};

const ENQUIRY_CHANNELS = [
  {
    icon: Sparkles,
    title: "Sales enquiries",
    detail: "Scope pilot deployments, volume sizing, and upcoming enterprise plan structures.",
  },
  {
    icon: MessageSquareText,
    title: "Product enquiries",
    detail:
      "Discuss AI verification, retrieval architecture, human handoff, or evaluation workflows.",
  },
  {
    icon: Handshake,
    title: "Partnership enquiries",
    detail: "Connect regarding CRM, helpdesk, channel, or implementation ecosystem collaborations.",
  },
  {
    icon: HelpCircle,
    title: "General enquiries",
    detail: "Share feedback or ask questions about the SupportGPT public preview roadmap.",
  },
] as const;

export default function ContactPage() {
  return (
    <>
      <PageHero
        eyebrow="Contact SupportGPT"
        title="Start a conversation with"
        editorialAccent="our team."
        description="Submit a sales, product, partnership, or general enquiry below. Submissions are validated and recorded directly by our backend API."
      />

      <section className="py-16 sm:py-22">
        <div className="container-sg">
          <div className="grid gap-10 lg:grid-cols-12 lg:gap-12">
            <aside className="space-y-6 lg:col-span-5">
              <div className="space-y-2">
                <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
                  How We Can Help
                </p>
                <h2 className="text-2xl font-semibold tracking-tight text-ink">
                  Choose the track that fits your enquiry
                </h2>
              </div>

              <div className="space-y-3">
                {ENQUIRY_CHANNELS.map((item) => (
                  <div
                    key={item.title}
                    className="flex items-start gap-3.5 rounded-xl border border-line bg-surface p-4"
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-elevated text-accent">
                      <item.icon className="h-4.5 w-4.5" aria-hidden="true" />
                    </div>
                    <div className="space-y-0.5">
                      <h3 className="text-sm font-semibold text-ink">{item.title}</h3>
                      <p className="text-xs leading-relaxed text-ink-secondary sm:text-sm">
                        {item.detail}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              <div className="space-y-2 rounded-xl border border-line bg-elevated/60 p-5">
                <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Building2 className="h-4 w-4 text-accent" aria-hidden="true" />
                  <span>Direct Submission Status</span>
                </div>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  Your enquiry is saved directly to the SupportGPT backend database upon validation.
                  If outbound email notification is not enabled in your deployment environment, the
                  confirmation screen will state that transparently.
                </p>
                {env.NEXT_PUBLIC_CONTACT_EMAIL ? (
                  <p className="pt-1 text-xs">
                    <a
                      href={`mailto:${env.NEXT_PUBLIC_CONTACT_EMAIL}`}
                      className="inline-flex items-center gap-1.5 font-medium text-accent hover:underline"
                    >
                      <Mail className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{env.NEXT_PUBLIC_CONTACT_EMAIL}</span>
                    </a>
                  </p>
                ) : null}
              </div>
            </aside>

            <div className="lg:col-span-7">
              <Suspense
                fallback={
                  <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
                    Loading contact form...
                  </div>
                }
              >
                <ContactForm />
              </Suspense>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
