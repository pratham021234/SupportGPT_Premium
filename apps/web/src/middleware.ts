import { NextResponse, type NextRequest } from "next/server";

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

export async function middleware(request: NextRequest) {
  const response = NextResponse.next();
  response.headers.set("X-Content-Type-Options", "nosniff");
  response.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");

  const widgetId = request.nextUrl.searchParams.get("widgetId")?.trim() ?? "";
  const candidateHostOrigin = normalizeHttpOrigin(
    request.nextUrl.searchParams.get("hostOrigin"),
  );
  const refererOrigin = normalizeHttpOrigin(request.headers.get("referer"));
  const selfOrigin = request.nextUrl.origin;

  // Reject inconsistent parent Referer vs declared hostOrigin immediately at CSP frame layer
  if (
    refererOrigin &&
    refererOrigin !== selfOrigin &&
    candidateHostOrigin &&
    refererOrigin !== candidateHostOrigin
  ) {
    response.headers.set("Content-Security-Policy", "frame-ancestors 'self';");
    return response;
  }

  if (!widgetId) {
    response.headers.set("Content-Security-Policy", "frame-ancestors 'self';");
    return response;
  }

  const effectiveOrigin = candidateHostOrigin ?? refererOrigin;
  const apiBase = (
    process.env.API_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    "http://127.0.0.1:8000"
  ).replace(/\/$/, "");

  try {
    const qs = new URLSearchParams();
    if (effectiveOrigin) {
      qs.set("origin", effectiveOrigin);
    }
    const querySuffix = qs.toString();
    const bootstrapResp = await fetch(
      `${apiBase}/api/v1/widget/bootstrap/${encodeURIComponent(widgetId)}${
        querySuffix ? `?${querySuffix}` : ""
      }`,
      {
        method: "GET",
        cache: "no-store",
        headers: {
          Accept: "application/json",
          ...(effectiveOrigin ? { Origin: effectiveOrigin } : {}),
        },
        signal: AbortSignal.timeout(2500),
      },
    );

    if (bootstrapResp.ok) {
      const ancestor = effectiveOrigin ? `'self' ${effectiveOrigin}` : "'self'";
      response.headers.set("Content-Security-Policy", `frame-ancestors ${ancestor};`);
    } else {
      response.headers.set("Content-Security-Policy", "frame-ancestors 'self';");
    }
  } catch {
    // If API cannot be reached during middleware check, fail closed to self-only framing
    response.headers.set("Content-Security-Policy", "frame-ancestors 'self';");
  }

  return response;
}

export const config = {
  matcher: ["/widget", "/widget/:path*"],
};
