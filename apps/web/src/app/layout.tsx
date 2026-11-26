import type { Metadata, Viewport } from "next";
import { JetBrains_Mono, Newsreader, Plus_Jakarta_Sans } from "next/font/google";
import type { ReactNode } from "react";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { env } from "@/lib/env";
import { AppProviders } from "@/providers/app-providers";
import "@/styles/globals.css";

const sansFont = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans-loaded",
  display: "swap",
});

const displayFont = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-display-loaded",
  display: "swap",
});

const monoFont = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono-loaded",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(env.NEXT_PUBLIC_APP_URL),
  title: {
    default: `${env.NEXT_PUBLIC_APP_NAME} — Reliable AI Customer Support Platform`,
    template: `%s | ${env.NEXT_PUBLIC_APP_NAME}`,
  },
  description:
    "Reliable AI-powered customer support, built for real businesses. Knowledge-grounded answers, evidence verification, human handoff, and continuous AI quality monitoring.",
  openGraph: {
    type: "website",
    siteName: env.NEXT_PUBLIC_APP_NAME,
    title: `${env.NEXT_PUBLIC_APP_NAME} — Reliable AI Customer Support Platform`,
    description:
      "Automate customer support with knowledge-grounded AI, verified responses, human-agent collaboration, and continuous quality monitoring.",
  },
  twitter: {
    card: "summary_large_image",
    title: `${env.NEXT_PUBLIC_APP_NAME} — Reliable AI Customer Support Platform`,
    description: "Reliable AI-powered customer support, built for real businesses.",
  },
  robots: {
    index: true,
    follow: true,
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf9f6" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0d12" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${sansFont.variable} ${displayFont.variable} ${monoFont.variable}`}
    >
      <body className="flex min-h-dvh flex-col antialiased">
        <a
          href="#main-content"
          className="fixed top-3 left-3 z-50 -translate-y-20 rounded-md bg-ink px-3.5 py-2 text-xs font-semibold text-canvas transition-transform focus:translate-y-0"
        >
          Skip to main content
        </a>
        <AppProviders>
          <SiteHeader />
          <main id="main-content" className="flex-1">
            {children}
          </main>
          <SiteFooter />
        </AppProviders>
      </body>
    </html>
  );
}
