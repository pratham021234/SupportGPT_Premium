import type { Metadata } from "next";
import { CustomerProfileView } from "@/components/customers/customer-profile-view";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = {
  title: "Customer Profile | SupportGPT",
  description: "Detailed CRM customer profile, conversation history, and activity timeline.",
};

export default async function CustomerDetailPage({
  params,
}: {
  params: Promise<{ customerId: string }>;
}) {
  const { customerId } = await params;
  return (
    <AppShell>
      <CustomerProfileView customerId={customerId} />
    </AppShell>
  );
}
