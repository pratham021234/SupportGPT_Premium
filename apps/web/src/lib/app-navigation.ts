import type { LucideIcon } from "lucide-react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  CheckSquare,
  Code2,
  Cpu,
  CreditCard,
  Database,
  FileSearch,
  FileText,
  FolderKanban,
  Gauge,
  HelpCircle,
  Inbox,
  KeyRound,
  LayoutDashboard,
  Link2,
  MessageSquareHeart,
  Plug,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Ticket,
  Timer,
  Users,
  Webhook,
  Workflow,
} from "lucide-react";
import { hasAnyOrgPermission } from "@/lib/rbac";
import type { UserProfile } from "@/types/auth";

export type NavItemAvailability = "live" | "setup" | "planned";

export interface AppNavItem {
  key: string;
  label: string;
  href?: string;
  icon: LucideIcon;
  availability: NavItemAvailability;
  requiredAnyPermissions: string[];
  exactMatch?: boolean;
  plannedPhaseNote?: string;
}

export interface AppNavGroup {
  id: string;
  label: string;
  items: AppNavItem[];
}

export const APP_NAV_GROUPS: readonly AppNavGroup[] = [
  {
    id: "workspace",
    label: "Workspace",
    items: [
      {
        key: "overview",
        label: "Overview",
        href: "/app",
        icon: LayoutDashboard,
        availability: "live",
        exactMatch: true,
        requiredAnyPermissions: [
          "organization.read",
          "analytics.read",
          "conversations.read",
          "conversations.read_all",
          "conversations.read_assigned",
          "tickets.read",
          "knowledge.read",
          "ai.evaluations.read",
          "members.read",
          "roles.read",
          "audit_logs.read",
        ],
      },
      {
        key: "onboarding",
        label: "Setup Wizard",
        href: "/app/onboarding",
        icon: Sparkles,
        availability: "setup",
        requiredAnyPermissions: [
          "organization.settings.manage",
          "organization.update",
          "members.manage",
          "knowledge.create",
          "ai.configure",
          "integrations.read",
        ],
      },
      {
        key: "inbox",
        label: "Inbox",
        href: "/app/inbox",
        icon: Inbox,
        availability: "live",
        requiredAnyPermissions: [
          "conversations.read",
          "conversations.read_all",
          "conversations.read_assigned",
        ],
      },
      {
        key: "tickets",
        label: "Tickets",
        href: "/app/tickets",
        icon: Ticket,
        availability: "live",
        requiredAnyPermissions: ["tickets.read", "tickets.read_all", "tickets.read_assigned"],
      },
      {
        key: "customers",
        label: "Customers",
        href: "/app/customers",
        icon: Users,
        availability: "live",
        requiredAnyPermissions: ["customers.read", "customers.read_all"],
      },
    ],
  },
  {
    id: "knowledge",
    label: "Knowledge",
    items: [
      {
        key: "knowledge-overview",
        label: "Knowledge Overview",
        href: "/app/knowledge",
        exactMatch: true,
        icon: BookOpen,
        availability: "live",
        requiredAnyPermissions: ["knowledge.read"],
      },
      {
        key: "knowledge-sources",
        label: "Sources",
        href: "/app/knowledge/sources",
        icon: Database,
        availability: "live",
        requiredAnyPermissions: ["knowledge.read", "knowledge.upload", "knowledge.manage_sources"],
      },
      {
        key: "knowledge-collections",
        label: "Collections",
        href: "/app/knowledge/collections",
        icon: FolderKanban,
        availability: "live",
        requiredAnyPermissions: ["knowledge.read", "knowledge.manage_collections"],
      },
      {
        key: "knowledge-chunks",
        label: "Chunks Explorer",
        href: "/app/knowledge/chunks",
        icon: FileText,
        availability: "live",
        requiredAnyPermissions: ["knowledge.inspect_chunks"],
      },
      {
        key: "knowledge-playground",
        label: "Search Playground",
        href: "/app/knowledge/playground",
        icon: FileSearch,
        availability: "live",
        requiredAnyPermissions: ["knowledge.search"],
      },
      {
        key: "knowledge-gaps",
        label: "Knowledge Gaps",
        href: "/app/knowledge/gaps",
        icon: HelpCircle,
        availability: "live",
        requiredAnyPermissions: ["knowledge.read", "ai.investigations.read"],
      },
    ],
  },
  {
    id: "ai-agent",
    label: "AI Agent",
    items: [
      {
        key: "ai-overview",
        label: "AI Overview",
        icon: Bot,
        availability: "planned",
        plannedPhaseNote: "AI Operations phase",
        requiredAnyPermissions: ["ai.configure", "ai.evaluations.read"],
      },
      {
        key: "ai-configuration",
        label: "Configuration",
        href: "/app/onboarding/ai-setup",
        icon: Cpu,
        availability: "setup",
        requiredAnyPermissions: ["ai.configure"],
      },
      {
        key: "ai-playground",
        label: "Playground",
        href: "/app/onboarding/test-agent",
        icon: Sparkles,
        availability: "setup",
        requiredAnyPermissions: ["ai.playground.use", "ai.configure"],
      },
      {
        key: "ai-guardrails",
        label: "Guardrails",
        icon: ShieldAlert,
        availability: "planned",
        plannedPhaseNote: "AI Guardrails phase",
        requiredAnyPermissions: ["ai.guardrails.manage"],
      },
      {
        key: "human-handoff",
        label: "Human Handoff",
        href: "/app/onboarding/human-support",
        icon: Link2,
        availability: "setup",
        requiredAnyPermissions: ["organization.settings.manage", "ai.configure"],
      },
      {
        key: "ai-actions",
        label: "AI Actions",
        icon: CheckSquare,
        availability: "planned",
        plannedPhaseNote: "AI Actions phase",
        requiredAnyPermissions: ["ai.actions.approve"],
      },
    ],
  },
  {
    id: "quality",
    label: "Quality",
    items: [
      {
        key: "evaluations",
        label: "Evaluations",
        icon: ShieldCheck,
        availability: "planned",
        plannedPhaseNote: "Evaluations phase",
        requiredAnyPermissions: ["ai.evaluations.read"],
      },
      {
        key: "quality-monitoring",
        label: "Quality Monitoring",
        icon: Activity,
        availability: "planned",
        plannedPhaseNote: "Evaluations phase",
        requiredAnyPermissions: ["ai.evaluations.read", "analytics.read"],
      },
      {
        key: "response-verification",
        label: "Response Verification",
        icon: CheckSquare,
        availability: "planned",
        plannedPhaseNote: "Evaluations phase",
        requiredAnyPermissions: ["ai.investigations.read", "ai.evaluations.read"],
      },
      {
        key: "investigations",
        label: "Investigations",
        icon: FileSearch,
        availability: "planned",
        plannedPhaseNote: "Investigations phase",
        requiredAnyPermissions: ["ai.investigations.read"],
      },
      {
        key: "feedback",
        label: "Feedback",
        icon: MessageSquareHeart,
        availability: "planned",
        plannedPhaseNote: "Feedback & CSAT phase",
        requiredAnyPermissions: ["analytics.read", "conversations.read_all"],
      },
    ],
  },
  {
    id: "insights",
    label: "Insights",
    items: [
      {
        key: "analytics",
        label: "Analytics",
        href: "/app/analytics",
        icon: BarChart3,
        availability: "live",
        requiredAnyPermissions: ["analytics.view", "analytics.read"],
      },
      {
        key: "automation",
        label: "Automation",
        icon: Workflow,
        availability: "planned",
        plannedPhaseNote: "Automation phase",
        requiredAnyPermissions: ["organization.settings.manage", "tickets.assign"],
      },
      {
        key: "reports",
        label: "Reports",
        href: "/app/analytics?tab=exports",
        icon: Gauge,
        availability: "live",
        requiredAnyPermissions: ["analytics.export", "analytics.view", "analytics.read"],
      },
    ],
  },
  {
    id: "developer",
    label: "Developer",
    items: [
      {
        key: "widget",
        label: "Support Widget",
        href: "/app/settings/widget",
        icon: Code2,
        availability: "live",
        requiredAnyPermissions: ["widget.read", "widget.manage", "organization.settings.read"],
      },
      {
        key: "installation",
        label: "Installation",
        href: "/app/onboarding/install",
        icon: Link2,
        availability: "setup",
        requiredAnyPermissions: [
          "integrations.read",
          "integrations.manage",
          "organization.settings.manage",
        ],
      },
      {
        key: "integrations",
        label: "Integrations",
        icon: Plug,
        availability: "planned",
        plannedPhaseNote: "Developer Integrations phase",
        requiredAnyPermissions: ["integrations.read"],
      },
      {
        key: "api-webhooks",
        label: "API & Webhooks",
        icon: Webhook,
        availability: "planned",
        plannedPhaseNote: "Developer API phase",
        requiredAnyPermissions: ["integrations.manage"],
      },
    ],
  },
  {
    id: "administration",
    label: "Administration",
    items: [
      {
        key: "team",
        label: "Team",
        href: "/app/settings/team",
        icon: Users,
        availability: "live",
        requiredAnyPermissions: ["members.read", "members.manage"],
      },
      {
        key: "roles",
        label: "Roles",
        href: "/app/settings/roles",
        icon: KeyRound,
        availability: "live",
        requiredAnyPermissions: ["roles.read"],
      },
      {
        key: "sla-escalations",
        label: "SLA & Escalations",
        href: "/app/settings/sla",
        icon: Timer,
        availability: "live",
        requiredAnyPermissions: ["sla.read", "sla.manage", "escalations.read", "escalations.manage"],
      },
      {
        key: "audit-logs",
        label: "Audit Logs",
        icon: ShieldCheck,
        availability: "planned",
        plannedPhaseNote: "Dedicated Audit Console phase",
        requiredAnyPermissions: ["audit_logs.read"],
      },
      {
        key: "settings",
        label: "Settings",
        href: "/app/onboarding/organization",
        icon: Settings,
        availability: "setup",
        requiredAnyPermissions: ["organization.settings.manage", "organization.update"],
      },
      {
        key: "billing",
        label: "Billing & Usage",
        icon: CreditCard,
        availability: "planned",
        plannedPhaseNote: "Billing phase",
        requiredAnyPermissions: ["billing.read", "billing.manage"],
      },
    ],
  },
];

export function filterNavigationGroups(user: UserProfile | null): AppNavGroup[] {
  return APP_NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => hasAnyOrgPermission(user, item.requiredAnyPermissions)),
  })).filter((group) => group.items.length > 0);
}

export function isNavItemActive(pathname: string, item: AppNavItem): boolean {
  if (!item.href) return false;
  if (item.exactMatch) {
    return pathname === item.href;
  }
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}
