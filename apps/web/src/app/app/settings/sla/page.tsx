import type { Metadata } from "next";
import { SlaPoliciesView } from "@/components/sla/sla-policies-view";

export const metadata: Metadata = {
  title: "SLA Policies & Simulator | SupportGPT",
};

export default function SlaPoliciesPage() {
  return <SlaPoliciesView />;
}
