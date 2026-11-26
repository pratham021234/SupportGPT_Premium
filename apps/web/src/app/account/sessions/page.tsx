import type { Metadata } from "next";
import { SessionsManager } from "@/components/auth/sessions-manager";

export const metadata: Metadata = {
  title: "Active Sessions",
  description: "Inspect and manage active authentication sessions for your SupportGPT account.",
  robots: { index: false, follow: false },
};

export default function AccountSessionsPage() {
  return <SessionsManager />;
}
