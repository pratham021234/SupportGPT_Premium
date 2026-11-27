import type { Metadata } from "next";
import { EscalationsView } from "@/components/sla/escalations-view";

export const metadata: Metadata = {
  title: "Escalation Rules & Execution Ledger | SupportGPT",
};

export default function SlaEscalationsPage() {
  return <EscalationsView />;
}
