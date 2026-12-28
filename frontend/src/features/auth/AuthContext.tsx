import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  apiRequest,
  registerAccessTokenGetter,
  registerUnauthorizedHandler,
} from "@/lib/api-client";
import type { AuthenticatedUser, TokenPair } from "@/types/api";

interface AuthContextValue {
  user: AuthenticatedUser | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  sessionExpired: boolean;
  hasPermission: (permission: string) => boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  clearSessionExpired: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Keeps short-lived access tokens strictly in memory (never localStorage).
 * Refresh tokens are managed via HttpOnly cookies with X-CSRF-Token double-submit.
 * UI permission checks are convenience-only; backend independently enforces all RBAC.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [user, setUser] = useState<AuthenticatedUser | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);

  const tokenRef = useRef<string | null>(null);
  tokenRef.current = accessToken;

  useEffect(() => {
    registerAccessTokenGetter(() => tokenRef.current);
    registerUnauthorizedHandler(() => {
      if (tokenRef.current) {
        tokenRef.current = null;
        setAccessToken(null);
        setUser(null);
        setSessionExpired(true);
      }
    });
    return () => {
      registerUnauthorizedHandler(null);
    };
  }, []);

  const hasPermission = useCallback(
    (permission: string) => Boolean(user?.permissions.includes(permission)),
    [user],
  );

  const login = useCallback(async (email: string, password: string) => {
    setIsLoading(true);
    setSessionExpired(false);
    try {
      const loginRes = await apiRequest<TokenPair>("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: { email, password },
      });
      const token = loginRes.data.access_token;
      tokenRef.current = token;
      setAccessToken(token);

      const meRes = await apiRequest<AuthenticatedUser>("/auth/me", { method: "GET" });
      setUser(meRes.data);
    } catch (error) {
      tokenRef.current = null;
      setAccessToken(null);
      setUser(null);
      throw error;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      if (tokenRef.current) {
        await apiRequest<{ status: string }>("/auth/logout", {
          method: "POST",
          includeCsrf: true,
        });
      }
    } finally {
      tokenRef.current = null;
      setAccessToken(null);
      setUser(null);
      setSessionExpired(false);
    }
  }, []);

  const clearSessionExpired = useCallback(() => setSessionExpired(false), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      isAuthenticated: Boolean(user && accessToken),
      isLoading,
      sessionExpired,
      hasPermission,
      login,
      logout,
      clearSessionExpired,
    }),
    [
      user,
      accessToken,
      isLoading,
      sessionExpired,
      hasPermission,
      login,
      logout,
      clearSessionExpired,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return ctx;
}
