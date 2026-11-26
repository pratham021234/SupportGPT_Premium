import type { Metadata } from "next";
import type { ReactNode } from "react";
import { ProtectedRoute } from "@/components/auth/protected-route";
import { WorkspaceSettingsShell } from "@/components/rbac/workspace-settings-shell";

export const metadata: Metadata = {
  title: "Workspace Access Control",
  robots: { index: false, follow: false },
};

export default function WorkspaceAppLayout({ children }: { children: ReactNode }) {
  return (
    <ProtectedRoute>
      <WorkspaceSettingsShell>{children}</WorkspaceSettingsShell>
    </ProtectedRoute>
  );
}
