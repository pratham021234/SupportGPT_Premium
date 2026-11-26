import { Mail } from "lucide-react";
import Link from "next/link";
import { BrandLogo } from "@/components/brand/logo";
import { env } from "@/lib/env";
import { FOOTER_SECTIONS } from "@/lib/navigation";

export function SiteFooter() {
  const configuredSocials = [
    env.NEXT_PUBLIC_GITHUB_URL ? { label: "GitHub", href: env.NEXT_PUBLIC_GITHUB_URL } : null,
    env.NEXT_PUBLIC_LINKEDIN_URL ? { label: "LinkedIn", href: env.NEXT_PUBLIC_LINKEDIN_URL } : null,
    env.NEXT_PUBLIC_X_URL ? { label: "X", href: env.NEXT_PUBLIC_X_URL } : null,
  ].filter((item): item is { label: string; href: string } => item !== null);

  return (
    <footer className="border-t border-line-contrast bg-contrast text-on-contrast">
      <div className="container-sg py-14 sm:py-16">
        <div className="grid gap-10 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-4">
            <Link href="/" className="inline-flex rounded-lg">
              <BrandLogo onContrast />
            </Link>
            <p className="max-w-sm text-sm leading-relaxed text-on-contrast-muted">
              Reliable AI-powered customer support, built for real businesses. Knowledge-grounded
              answers, evidence verification, human handoff, and continuous quality monitoring.
            </p>

            {env.NEXT_PUBLIC_CONTACT_EMAIL ? (
              <p className="pt-1 text-sm">
                <a
                  href={`mailto:${env.NEXT_PUBLIC_CONTACT_EMAIL}`}
                  className="inline-flex items-center gap-2 text-on-contrast transition-colors hover:text-accent-hover"
                >
                  <Mail className="h-4 w-4" aria-hidden="true" />
                  <span>{env.NEXT_PUBLIC_CONTACT_EMAIL}</span>
                </a>
              </p>
            ) : (
              <p className="text-xs leading-relaxed text-on-contrast-muted">
                Direct enquiries are handled through our{" "}
                <Link
                  href="/contact"
                  className="text-on-contrast underline underline-offset-4 hover:opacity-80"
                >
                  Contact page
                </Link>
                .
              </p>
            )}

            {configuredSocials.length > 0 && (
              <div className="flex flex-wrap gap-3 pt-1">
                {configuredSocials.map((social) => (
                  <a
                    key={social.label}
                    href={social.href}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="rounded-md border border-line-contrast px-2.5 py-1 text-xs font-medium text-on-contrast-muted transition-colors hover:text-on-contrast"
                  >
                    {social.label}
                  </a>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-8 sm:grid-cols-4 lg:col-span-8">
            <FooterColumn title="Product" items={FOOTER_SECTIONS.product} />
            <FooterColumn title="Company" items={FOOTER_SECTIONS.company} />
            <FooterColumn title="Resources" items={FOOTER_SECTIONS.resources} />
            <FooterColumn title="Legal & Trust" items={FOOTER_SECTIONS.trust} />
          </div>
        </div>

        <div className="mt-12 flex flex-col justify-between gap-4 border-t border-line-contrast pt-6 text-xs text-on-contrast-muted sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} SupportGPT. All rights reserved.</p>
          <p>Enterprise multi-tenant AI customer support platform · Public product preview</p>
        </div>
      </div>
    </footer>
  );
}

function FooterColumn({
  title,
  items,
}: {
  title: string;
  items: readonly { label: string; href: string }[];
}) {
  return (
    <div className="space-y-3">
      <h3 className="font-mono text-xs font-medium tracking-wider text-on-contrast uppercase">
        {title}
      </h3>
      <ul className="space-y-2.5">
        {items.map((item) => (
          <li key={item.href + item.label}>
            <Link
              href={item.href}
              className="text-sm text-on-contrast-muted transition-colors hover:text-on-contrast"
            >
              {item.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
