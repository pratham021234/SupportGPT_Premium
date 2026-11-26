"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiClientError, fetchOnboardingState } from "@/lib/api-client";
import { useAuth } from "@/providers/auth-provider";
import type { OnboardingStateResponse } from "@/types/onboarding";

export interface OnboardingContextValue {
  state: OnboardingStateResponse | null;
  loading: boolean;
  restricted: boolean;
  error: string | null;
  refreshState: () => Promise<OnboardingStateResponse | null>;
  updateLocalState: (next: OnboardingStateResponse) => void;
}

const OnboardingContext = createContext<OnboardingContextValue | null>(null);

export function OnboardingProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { clearAuth } = useAuth();
  const [state, setState] = useState<OnboardingStateResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [restricted, setRestricted] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const refreshState = useCallback(async (): Promise<OnboardingStateResponse | null> => {
    setError(null);
    try {
      const next = await fetchOnboardingState();
      setState(next);
      setRestricted(false);
      return next;
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 401) {
          clearAuth();
          router.replace("/sign-in?next=/app/onboarding");
          return null;
        }
        if (err.status === 403) {
          setRestricted(true);
          return null;
        }
        setError(err.message);
        return null;
      }
      setError("Unable to load organization onboarding progress.");
      return null;
    } finally {
      setLoading(false);
    }
  }, [clearAuth, router]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        const next = await fetchOnboardingState();
        if (!active) return;
        setState(next);
        setRestricted(false);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiClientError) {
          if (err.status === 401) {
            clearAuth();
            router.replace("/sign-in?next=/app/onboarding");
            return;
          }
          if (err.status === 403) {
            setRestricted(true);
            return;
          }
          setError(err.message);
        } else {
          setError("Unable to load organization onboarding progress.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [clearAuth, router]);

  const updateLocalState = useCallback((next: OnboardingStateResponse) => {
    setState(next);
  }, []);

  return (
    <OnboardingContext.Provider
      value={{ state, loading, restricted, error, refreshState, updateLocalState }}
    >
      {children}
    </OnboardingContext.Provider>
  );
}

export function useOnboarding(): OnboardingContextValue {
  const ctx = useContext(OnboardingContext);
  if (!ctx) {
    throw new Error("useOnboarding must be used inside OnboardingProvider.");
  }
  return ctx;
}
