"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import {
  ApiClientError,
  fetchCurrentUser,
  logoutCurrentSession,
  refreshAuthSession,
  setActiveOrganizationId,
  setInMemoryCsrfToken,
} from "@/lib/api-client";
import type { UserProfile } from "@/types/auth";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

export interface AuthContextValue {
  status: AuthStatus;
  user: UserProfile | null;
  reloadUser: () => Promise<UserProfile | null>;
  switchOrganization?: (organizationId: string) => Promise<UserProfile | null>;
  setAuthenticatedUser: (user: UserProfile) => void;
  clearAuth: () => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<UserProfile | null>(null);

  const reloadUser = useCallback(async (): Promise<UserProfile | null> => {
    try {
      const profile = await fetchCurrentUser();
      setUser(profile);
      setStatus("authenticated");
      return profile;
    } catch (error) {
      if (error instanceof ApiClientError && error.status === 401) {
        try {
          const refreshed = await refreshAuthSession();
          setUser(refreshed.user);
          setStatus("authenticated");
          return refreshed.user;
        } catch {
          // Refresh missing, expired, or revoked.
        }
      }
      setUser(null);
      setStatus("unauthenticated");
      return null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    const bootstrap = async () => {
      try {
        const profile = await fetchCurrentUser();
        if (!active) return;
        setUser(profile);
        setStatus("authenticated");
      } catch (error) {
        if (!active) return;
        if (error instanceof ApiClientError && error.status === 401) {
          try {
            const refreshed = await refreshAuthSession();
            if (!active) return;
            setUser(refreshed.user);
            setStatus("authenticated");
            return;
          } catch {
            // Unauthenticated state expected for public visitors.
          }
        }
        if (!active) return;
        setUser(null);
        setStatus("unauthenticated");
      }
    };

    void bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const setAuthenticatedUser = useCallback((nextUser: UserProfile) => {
    setUser(nextUser);
    setStatus("authenticated");
  }, []);

  const clearAuth = useCallback(() => {
    setInMemoryCsrfToken(null);
    setActiveOrganizationId(null);
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  const switchOrganization = useCallback(
    async (organizationId: string): Promise<UserProfile | null> => {
      setActiveOrganizationId(organizationId);
      try {
        const profile = await fetchCurrentUser();
        setUser(profile);
        setStatus("authenticated");
        return profile;
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 403) {
          setActiveOrganizationId(null);
        }
        return reloadUser();
      }
    },
    [reloadUser],
  );

  const signOut = useCallback(async () => {
    try {
      await logoutCurrentSession();
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        reloadUser,
        switchOrganization,
        setAuthenticatedUser,
        clearAuth,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
