"use client";

import { Loader2 } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/providers/auth-provider";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status === "unauthenticated") {
      const target = pathname ? `?next=${encodeURIComponent(pathname)}` : "";
      router.replace(`/sign-in${target}`);
    } else if (status === "authenticated" && user && !user.is_email_verified) {
      router.replace(`/verification-pending?email=${encodeURIComponent(user.email)}`);
    }
  }, [status, user, router, pathname]);

  if (status === "loading") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex min-h-[60vh] flex-col items-center justify-center gap-3 px-6 py-20"
      >
        <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
        <p className="text-sm text-ink-secondary">Verifying active session...</p>
      </div>
    );
  }

  if (status !== "authenticated" || !user || !user.is_email_verified) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center px-6 py-16">
        <p className="text-sm text-ink-secondary">Redirecting to sign in...</p>
      </div>
    );
  }

  return <>{children}</>;
}
