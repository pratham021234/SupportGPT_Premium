import type { Metadata } from "next";
import { CustomersDirectoryView } from "@/components/customers/customers-directory-view";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = {
  title: "Customers | SupportGPT",
  description: "Tenant-isolated customer CRM directory, profiles, and conversation history.",
};

export default function CustomersPage() {
  return (
    <AppShell>
      <CustomersDirectoryView />
    </AppShell>
  );
}
