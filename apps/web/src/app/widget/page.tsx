import { Suspense } from "react";
import type { Metadata } from "next";
import { WidgetFrameClient } from "@/components/widget/widget-frame-client";

export const metadata: Metadata = {
  title: "Support Chat",
};

export default function PublicWidgetPage() {
  return (
    <main className="h-dvh w-full overflow-hidden bg-transparent">
      <Suspense
        fallback={
          <div className="flex h-dvh w-full items-center justify-center bg-white text-xs text-slate-500">
            Loading support chat...
          </div>
        }
      >
        <WidgetFrameClient />
      </Suspense>
    </main>
  );
}
