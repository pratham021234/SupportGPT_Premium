"use client";

import { MotionConfig } from "framer-motion";
import type { ReactNode } from "react";
import { QueryProvider } from "@/providers/query-provider";
import { ThemeProvider } from "@/providers/theme-provider";

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider>
      <QueryProvider>
        <MotionConfig reducedMotion="user">{children}</MotionConfig>
      </QueryProvider>
    </ThemeProvider>
  );
}
