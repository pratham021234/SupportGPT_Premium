import type { Metadata } from "next";
import { WidgetSettingsView } from "@/components/settings/widget-settings-view";

export const metadata: Metadata = {
  title: "Support Widget Settings | SupportGPT",
};

export default function WidgetSettingsPage() {
  return <WidgetSettingsView />;
}
