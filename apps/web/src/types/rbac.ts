export type AccessLevel = "read" | "write" | "manage";

export interface PermissionDefinition {
  id?: string | null;
  key: string;
  resource: string;
  action: string;
  access_level: AccessLevel;
  description: string;
  delegatable: boolean;
}

export interface PermissionCatalogResponse {
  permissions: PermissionDefinition[];
  categories: string[];
}

export interface RoleSummary {
  id: string;
  organization_id: string | null;
  slug: string;
  name: string;
  description: string;
  is_system: boolean;
  permission_count: number;
  member_count: number;
  delegatable: boolean;
  can_edit: boolean;
  can_delete: boolean;
  permissions: string[];
}

export interface RoleDetail extends RoleSummary {
  permission_details: PermissionDefinition[];
  created_at?: string | null;
  updated_at?: string | null;
}

export interface RolesListResponse {
  roles: RoleSummary[];
  actor_permissions: string[];
}

export interface CreateCustomRolePayload {
  name: string;
  slug?: string;
  description: string;
  permissions: string[];
}

export interface UpdateCustomRolePayload {
  name?: string;
  description?: string;
  permissions?: string[];
}

export interface AssignedRoleBadge {
  id: string;
  slug: string;
  name: string;
  is_system: boolean;
  assigned_at?: string | null;
}

export interface OrganizationMember {
  membership_id: string;
  user_id: string;
  full_name: string;
  email: string;
  user_status: string;
  membership_status: string;
  is_email_verified: boolean;
  is_default: boolean;
  roles: AssignedRoleBadge[];
  effective_permissions: string[];
  created_at: string;
  updated_at: string;
}

export interface OrganizationMembersListResponse {
  organization_id: string;
  organization_name: string;
  members: OrganizationMember[];
  total: number;
  delegatable_role_ids: string[];
}

export interface RbacAuditEvent {
  id: string;
  organization_id: string;
  actor_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string | null;
  request_id: string | null;
  event_metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface RbacAuditLogsListResponse {
  events: RbacAuditEvent[];
  total: number;
}
