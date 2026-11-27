"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarDays, ShieldAlert, Timer } from "lucide-react";

const TABS = [
  { href: "/app/settings/sla", label: "SLA Policies & Preview", icon: Timer },
  { href: "/app/settings/sla/calendars", label: "Business Calendars & Holidays", icon: CalendarDays },
  { href: "/app/settings/sla/escalations", label: "Escalations & Execution Logs", icon: ShieldAlert },
];

export function SlaSubnav() {
  const pathname = usePathname();

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
      <div>
        <h1 className="text-xl font-bold text-ink">SLA Policies, Calendars & Escalations</h1>
        <p className="text-xs text-ink-muted mt-0.5">
          Timezone-aware response and resolution guarantees with idempotent escalation rules.
        </p>
      </div>
      <nav aria-label="SLA configuration tabs" className="flex flex-wrap gap-1.5">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          const active = pathname === tab.href;
          return (
            <Link
              key={tab.href}
              href={tab.href}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-accent text-white shadow-sg-xs"
                  : "border border-line bg-surface text-ink-secondary hover:text-ink hover:bg-elevated"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{tab.label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
