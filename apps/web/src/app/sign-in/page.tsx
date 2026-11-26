import type { Metadata } from "next";
import { ArrowRight, Lock } from "lucide-react";
import { ActionLink } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Workspace Access",
  description:
    "Workspace authentication status for SupportGPT. Authenticated workspaces and RBAC sign-in will launch in an upcoming release.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function WorkspaceAccessPage() {
  return (
    <section className="py-20 sm:py-28">
      <div className="container-sg max-w-xl">
        <div className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-8 sm:p-10">
          <div className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-elevated text-accent">
            <Lock className="h-5 w-5" aria-hidden="true" />
          </div>

          <div className="space-y-2.5">
            <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
              Workspace Sign-In · Upcoming Release
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
              Authenticated workspaces are not yet open
            </h1>
            <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">
              SupportGPT is currently in public website preview. Multi-tenant authentication,
              organization workspaces, and RBAC consoles are scheduled for the next platform
              milestone.
            </p>
          </div>

          <div className="rounded-xl border border-line bg-canvas p-4 text-xs leading-relaxed text-ink-secondary">
            To request early workspace access or notify our team of your organization&apos;s
            requirements, submit a sales or product enquiry below.
          </div>

          <div className="flex flex-col gap-3 sm:flex-row">
            <ActionLink href="/contact?enquiry=sales" className="flex-1">
              <span>Request Early Access</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </ActionLink>
            <ActionLink href="/how-it-works" variant="outline" className="flex-1">
              See How It Works
            </ActionLink>
          </div>
        </div>
      </div>
    </section>
  );
}
