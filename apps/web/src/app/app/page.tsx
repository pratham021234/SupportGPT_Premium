import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { DashboardView } from "@/components/dashboard/dashboard-view";

export const metadata: Metadata = {
  title: "Workspace Overview | SupportGPT",
  description: "Enterprise operational overview, support metrics, and AI resolution telemetry.",
};

export default function DashboardPage() {
  return (
    <AppShell>
      <DashboardView />
    </AppShell>
  );
}
