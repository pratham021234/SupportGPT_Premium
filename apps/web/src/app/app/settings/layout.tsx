import type { Metadata } from "next";
import type { ReactNode } from "react";
import { WorkspaceSettingsShell } from "@/components/rbac/workspace-settings-shell";

export const metadata: Metadata = {
  title: "Workspace Access Control",
};

export default function WorkspaceSettingsLayout({ children }: { children: ReactNode }) {
  return <WorkspaceSettingsShell>{children}</WorkspaceSettingsShell>;
}
