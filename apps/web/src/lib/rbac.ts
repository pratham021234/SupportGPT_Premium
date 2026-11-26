import type { UserProfile } from "@/types/auth";
import type { AccessLevel } from "@/types/rbac";

export const PERMISSION_CATEGORY_LABELS: Record<string, string> = {
  organization: "Organization",
  members: "Members",
  roles: "Roles & Delegation",
  conversations: "Conversations",
  tickets: "Tickets & Queues",
  customers: "Customers",
  knowledge: "Knowledge Base",
  ai: "AI Systems & Guardrails",
  analytics: "Analytics & Reporting",
  integrations: "Integrations",
  audit_logs: "Audit Logs",
  billing: "Billing & Plan",
  security: "Security Policies",
};

export const ACCESS_LEVEL_LABELS: Record<AccessLevel, string> = {
  read: "Read",
  write: "Write",
  manage: "Manage",
};

export function formatPermissionCategory(resource: string): string {
  return (
    PERMISSION_CATEGORY_LABELS[resource] ??
    resource
      .split("_")
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ")
  );
}

export function getUserEffectivePermissions(user: UserProfile | null): Set<string> {
  return new Set(user?.current_organization?.effective_permissions ?? []);
}

export function hasOrgPermission(user: UserProfile | null, permissionKey: string): boolean {
  return getUserEffectivePermissions(user).has(permissionKey);
}

export function hasAnyOrgPermission(user: UserProfile | null, keys: string[]): boolean {
  const effective = getUserEffectivePermissions(user);
  return keys.some((key) => effective.has(key));
}
