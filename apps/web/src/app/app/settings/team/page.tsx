import type { Metadata } from "next";
import { TeamManagement } from "@/components/rbac/team-management";

export const metadata: Metadata = {
  title: "Team & Members",
};

export default function TeamSettingsPage() {
  return <TeamManagement />;
}
