"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

interface Crumb {
  label: string;
  href?: string;
}

const ROUTE_CRUMBS: Record<string, Crumb[]> = {
  "/app": [{ label: "Workspace" }, { label: "Overview" }],
  "/app/inbox": [
    { label: "Workspace", href: "/app" },
    { label: "Support Operations" },
    { label: "Inbox" },
  ],
  "/app/tickets": [
    { label: "Workspace", href: "/app" },
    { label: "Support Operations" },
    { label: "Tickets" },
  ],
  "/app/customers": [
    { label: "Workspace", href: "/app" },
    { label: "Support Operations" },
    { label: "Customers" },
  ],
  "/app/knowledge": [
    { label: "Workspace", href: "/app" },
    { label: "Knowledge" },
    { label: "Overview" },
  ],
  "/app/knowledge/sources": [
    { label: "Workspace", href: "/app" },
    { label: "Knowledge", href: "/app/knowledge" },
    { label: "Sources & Documents" },
  ],
  "/app/knowledge/collections": [
    { label: "Workspace", href: "/app" },
    { label: "Knowledge", href: "/app/knowledge" },
    { label: "Collections" },
  ],
  "/app/knowledge/chunks": [
    { label: "Workspace", href: "/app" },
    { label: "Knowledge", href: "/app/knowledge" },
    { label: "Chunks Explorer" },
  ],
  "/app/knowledge/playground": [
    { label: "Workspace", href: "/app" },
    { label: "Knowledge", href: "/app/knowledge" },
    { label: "Search Playground" },
  ],
  "/app/knowledge/gaps": [
    { label: "Workspace", href: "/app" },
    { label: "Knowledge", href: "/app/knowledge" },
    { label: "Knowledge Gaps" },
  ],
  "/app/settings/team": [
    { label: "Workspace", href: "/app" },
    { label: "Administration" },
    { label: "Team" },
  ],
  "/app/settings/roles": [
    { label: "Workspace", href: "/app" },
    { label: "Administration" },
    { label: "Roles & Permissions" },
  ],
  "/app/settings/sla": [
    { label: "Workspace", href: "/app" },
    { label: "Administration" },
    { label: "SLA Policies" },
  ],
  "/app/settings/sla/calendars": [
    { label: "Workspace", href: "/app" },
    { label: "Administration" },
    { label: "SLA Policies", href: "/app/settings/sla" },
    { label: "Business Calendars" },
  ],
  "/app/settings/sla/escalations": [
    { label: "Workspace", href: "/app" },
    { label: "Administration" },
    { label: "SLA Policies", href: "/app/settings/sla" },
    { label: "Escalation Rules" },
  ],
  "/app/settings/widget": [
    { label: "Workspace", href: "/app" },
    { label: "Administration" },
    { label: "Support Widget" },
  ],
  "/app/analytics": [
    { label: "Workspace", href: "/app" },
    { label: "Insights" },
    { label: "Enterprise Analytics" },
  ],
};

export function AppBreadcrumbs() {
  const pathname = usePathname();

  let crumbs: Crumb[];
  if (ROUTE_CRUMBS[pathname]) {
    crumbs = ROUTE_CRUMBS[pathname]!;
  } else if (pathname.startsWith("/app/tickets/")) {
    crumbs = [
      { label: "Workspace", href: "/app" },
      { label: "Support Operations" },
      { label: "Tickets", href: "/app/tickets" },
      { label: "Ticket Detail" },
    ];
  } else if (pathname.startsWith("/app/knowledge/documents/")) {
    crumbs = [
      { label: "Workspace", href: "/app" },
      { label: "Knowledge", href: "/app/knowledge" },
      { label: "Sources", href: "/app/knowledge/sources" },
      { label: "Document Detail" },
    ];
  } else if (pathname.startsWith("/app/customers/")) {
    crumbs = [
      { label: "Workspace", href: "/app" },
      { label: "Support Operations" },
      { label: "Customers", href: "/app/customers" },
      { label: "Customer Profile" },
    ];
  } else if (pathname.startsWith("/app/settings/roles/")) {
    crumbs = [
      { label: "Workspace", href: "/app" },
      { label: "Administration" },
      { label: "Roles", href: "/app/settings/roles" },
      { label: "Role Permissions" },
    ];
  } else {
    crumbs = [{ label: "Workspace", href: "/app" }];
  }

  return (
    <nav aria-label="Breadcrumb" className="hidden items-center gap-1.5 text-xs md:flex">
      {crumbs.map((crumb, idx) => {
        const isLast = idx === crumbs.length - 1;
        return (
          <span key={`${crumb.label}-${idx}`} className="flex items-center gap-1.5">
            {idx > 0 && <ChevronRight className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />}
            {crumb.href && !isLast ? (
              <Link
                href={crumb.href}
                className="font-medium text-ink-secondary transition-colors hover:text-ink"
              >
                {crumb.label}
              </Link>
            ) : (
              <span className={isLast ? "font-semibold text-ink" : "text-ink-muted"}>
                {crumb.label}
              </span>
            )}
          </span>
        );
      })}
    </nav>
  );
}
