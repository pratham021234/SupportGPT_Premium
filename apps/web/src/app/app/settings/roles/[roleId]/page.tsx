import type { Metadata } from "next";
import { RoleEditor } from "@/components/rbac/role-editor";

export const metadata: Metadata = {
  title: "Role Permission Matrix",
};

export default async function RoleDetailPage({ params }: { params: Promise<{ roleId: string }> }) {
  const { roleId } = await params;
  return <RoleEditor roleId={roleId} />;
}
