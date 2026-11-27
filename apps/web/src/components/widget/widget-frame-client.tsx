"use client";

import { useMemo } from "react";
import { useSearchParams } from "next/navigation";
import { EmbedWidgetApp } from "@/components/widget/embed-widget-app";

function normalizeHttpOrigin(raw: string | null): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed || trimmed === "null") return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    if (parsed.username || parsed.password) {
      return null;
    }
    return parsed.origin;
  } catch {
    return null;
  }
}

export function WidgetFrameClient() {
  const searchParams = useSearchParams();
  const widgetId = (searchParams.get("widgetId") ?? "").trim();
  const rawHostOrigin = searchParams.get("hostOrigin");
  const hostOrigin = useMemo(() => normalizeHttpOrigin(rawHostOrigin), [rawHostOrigin]);

  const frameViolation = useMemo(() => {
    if (typeof window === "undefined" || window.parent === window) {
      return false;
    }
    if (!hostOrigin) {
      return Boolean(rawHostOrigin && rawHostOrigin.trim());
    }
    const ancestorList = (
      window.location as Location & { ancestorOrigins?: DOMStringList }
    ).ancestorOrigins;
    if (ancestorList && ancestorList.length > 0) {
      const topAncestor = normalizeHttpOrigin(ancestorList[0] ?? null);
      if (topAncestor && topAncestor !== window.location.origin && topAncestor !== hostOrigin) {
        return true;
      }
    }
    const refOrigin = normalizeHttpOrigin(document.referrer || null);
    if (refOrigin && refOrigin !== window.location.origin && refOrigin !== hostOrigin) {
      return true;
    }
    return false;
  }, [hostOrigin, rawHostOrigin]);

  if (frameViolation) {
    return (
      <div className="flex h-full min-h-[420px] flex-col items-center justify-center bg-white p-6 text-center text-slate-900">
        <p className="text-sm font-semibold">Embed Origin Verification Failed</p>
        <p className="mt-1 text-xs text-slate-500">
          This widget frame could not verify the embedding website origin.
        </p>
      </div>
    );
  }

  return <EmbedWidgetApp widgetId={widgetId} hostOrigin={hostOrigin} />;
}
