import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { TicketDetailView } from "@/components/tickets/ticket-detail-view";

export const metadata: Metadata = {
  title: "Ticket Detail | SupportGPT",
};

export default async function TicketDetailPage({
  params,
}: {
  params: Promise<{ ticketId: string }>;
}) {
  const { ticketId } = await params;
  return (
    <AppShell>
      <TicketDetailView ticketId={ticketId} />
    </AppShell>
  );
}
