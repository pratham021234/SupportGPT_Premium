import type { Metadata } from "next";
import type { ReactNode } from "react";
import { ProtectedRoute } from "@/components/auth/protected-route";

export const metadata: Metadata = {
  title: "SupportGPT Workspace",
  robots: { index: false, follow: false },
};

export default function WorkspaceAppLayout({ children }: { children: ReactNode }) {
  return <ProtectedRoute>{children}</ProtectedRoute>;
}
