"use client";

import { useSearchParams } from "next/navigation";
import { EmbedWidgetApp } from "@/components/widget/embed-widget-app";

export function WidgetFrameClient() {
  const searchParams = useSearchParams();
  const widgetId = (searchParams.get("widgetId") ?? "").trim();
  const hostOrigin = searchParams.get("hostOrigin")?.trim() || null;

  return <EmbedWidgetApp widgetId={widgetId} hostOrigin={hostOrigin} />;
}
