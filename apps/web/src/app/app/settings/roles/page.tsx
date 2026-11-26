import type { Metadata } from "next";
import { RolesDirectory } from "@/components/rbac/roles-directory";

export const metadata: Metadata = {
  title: "Roles & Permissions",
};

export default function RolesDirectoryPage() {
  return <RolesDirectory />;
}
