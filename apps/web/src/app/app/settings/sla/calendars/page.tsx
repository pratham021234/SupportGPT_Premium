import type { Metadata } from "next";
import { SlaCalendarsView } from "@/components/sla/sla-calendars-view";

export const metadata: Metadata = {
  title: "Business Hours Calendars & Holidays | SupportGPT",
};

export default function SlaCalendarsPage() {
  return <SlaCalendarsView />;
}
