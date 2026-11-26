"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { BrandLogo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { ActionLink } from "@/components/ui/button";
import { cn } from "@/lib/cn";
import { PRIMARY_NAV_LINKS } from "@/lib/navigation";

export function SiteHeader() {
  const pathname = usePathname();
  const prefersReduced = useReducedMotion();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [prevPathname, setPrevPathname] = useState(pathname);
  const [scrolled, setScrolled] = useState(false);

  if (pathname !== prevPathname) {
    setPrevPathname(pathname);
    if (mobileOpen) {
      setMobileOpen(false);
    }
  }

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  return (
    <header
      className={cn(
        "sticky top-0 z-50 w-full transition-all duration-200",
        scrolled
          ? "border-b border-line bg-canvas/90 backdrop-blur-md"
          : "border-b border-transparent bg-canvas/75 backdrop-blur-xs",
      )}
    >
      <div className="container-sg flex h-16 items-center justify-between gap-4 sm:h-18">
        <Link
          href="/"
          aria-label="SupportGPT Home"
          className="rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4"
        >
          <BrandLogo />
        </Link>

        <nav
          aria-label="Primary navigation"
          className="shadow-sg-xs hidden items-center gap-0.5 rounded-full border border-line bg-surface/85 px-2 py-1 lg:flex"
        >
          {PRIMARY_NAV_LINKS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "rounded-full px-3 py-1.5 text-[13px] font-medium whitespace-nowrap transition-colors",
                  active
                    ? "bg-ink text-canvas"
                    : "text-ink-secondary hover:bg-elevated hover:text-ink",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-2 lg:flex">
          <ThemeToggle compact />
          <Link
            href="/sign-in"
            className={cn(
              "rounded-lg px-3 py-2 text-[13px] font-semibold whitespace-nowrap transition-colors",
              pathname === "/sign-in"
                ? "bg-elevated text-ink"
                : "text-ink-secondary hover:bg-elevated hover:text-ink",
            )}
          >
            Sign In
          </Link>
          <ActionLink href="/contact?enquiry=sales" size="sm" className="px-4">
            <span>Get Started</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </ActionLink>
        </div>

        <div className="flex items-center gap-2 lg:hidden">
          <ThemeToggle compact />
          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-expanded={mobileOpen}
            aria-controls="mobile-navigation-drawer"
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-surface text-ink transition-colors hover:bg-elevated"
          >
            {mobileOpen ? (
              <X className="h-4.5 w-4.5" aria-hidden="true" />
            ) : (
              <Menu className="h-4.5 w-4.5" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            id="mobile-navigation-drawer"
            initial={prefersReduced ? { opacity: 1 } : { opacity: 0, height: 0 }}
            animate={prefersReduced ? { opacity: 1 } : { opacity: 1, height: "auto" }}
            exit={prefersReduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
            transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden border-t border-line bg-surface lg:hidden"
          >
            <nav aria-label="Mobile navigation" className="container-sg flex flex-col gap-1 py-4">
              <Link
                href="/"
                onClick={() => setMobileOpen(false)}
                aria-current={pathname === "/" ? "page" : undefined}
                className={cn(
                  "rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                  pathname === "/"
                    ? "bg-ink text-canvas"
                    : "text-ink-secondary hover:bg-elevated hover:text-ink",
                )}
              >
                Home
              </Link>
              {PRIMARY_NAV_LINKS.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                      active
                        ? "bg-ink text-canvas"
                        : "text-ink-secondary hover:bg-elevated hover:text-ink",
                    )}
                  >
                    {item.label}
                  </Link>
                );
              })}

              <div className="mt-3 flex flex-col gap-2 border-t border-line pt-3">
                <ActionLink
                  href="/sign-in"
                  variant="outline"
                  onClick={() => setMobileOpen(false)}
                  className="w-full"
                >
                  Sign In
                </ActionLink>
                <ActionLink
                  href="/contact?enquiry=sales"
                  onClick={() => setMobileOpen(false)}
                  className="w-full"
                >
                  <span>Get Started</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </ActionLink>
              </div>
            </nav>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
