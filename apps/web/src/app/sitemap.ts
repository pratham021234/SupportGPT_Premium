import type { MetadataRoute } from "next";
import { env } from "@/lib/env";

const PUBLIC_ROUTES = [
  { path: "", priority: 1.0 },
  { path: "/features", priority: 0.9 },
  { path: "/solutions", priority: 0.9 },
  { path: "/how-it-works", priority: 0.85 },
  { path: "/pricing", priority: 0.85 },
  { path: "/about", priority: 0.8 },
  { path: "/faq", priority: 0.8 },
  { path: "/contact", priority: 0.8 },
] as const;

export default function sitemap(): MetadataRoute.Sitemap {
  const baseUrl = env.NEXT_PUBLIC_APP_URL.replace(/\/$/, "");
  const lastModified = new Date();

  return PUBLIC_ROUTES.map((route) => ({
    url: `${baseUrl}${route.path || "/"}`,
    lastModified,
    changeFrequency: "weekly",
    priority: route.priority,
  }));
}
