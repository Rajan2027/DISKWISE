import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { refreshAuthSession, type SessionUser } from "../services/api";
import { resetPreferencesCache } from "../preferences";

export type AuthUser = SessionUser;
interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  /** One-time recovery codes from a new account. Held here until the person confirms they have saved them. */
  recoveryCodes: string[] | null;
  acknowledgeRecoveryCodes: () => void;
  logout: () => Promise<void>;
  refresh: () => Promise<boolean>;
}
const AuthContext = createContext<AuthContextValue | null>(null);

async function authRequest(path: string, body?: unknown): Promise<AuthUser> {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    credentials: "include",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    let message = response.statusText;
    try { const payload = await response.json(); message = payload.detail ?? message; } catch { /* response has no JSON body */ }
    throw new Error(message);
  }
  return response.status === 204 ? (null as unknown as AuthUser) : response.json();
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const refresh = useCallback(async () => {
    const renewed = await refreshAuthSession();
    setUser(renewed);
    return renewed !== null;
  }, []);

  useEffect(() => {
    let active = true;
    refreshAuthSession().then((u) => { if (active) setUser(u); })
      .finally(() => { if (active) setLoading(false); });
    const onExpired = () => setUser(null);
    const onFocus = () => { void refresh(); };
    window.addEventListener("diskwise:auth-expired", onExpired);
    window.addEventListener("focus", onFocus);
    const timer = window.setInterval(() => { void refresh(); }, 12 * 60 * 1000);
    return () => { active = false; window.clearInterval(timer); window.removeEventListener("diskwise:auth-expired", onExpired); window.removeEventListener("focus", onFocus); };
  }, [refresh]);

  const login = useCallback(async (email: string, password: string) => {
    resetPreferencesCache();
    setUser(await authRequest("/api/auth/login", { email, password }));
  }, []);
  const register = useCallback(async (email: string, password: string) => {
    resetPreferencesCache();
    const { recovery_codes, ...account } = await authRequest("/api/auth/register", { email, password }) as AuthUser & { recovery_codes?: string[] };
    setRecoveryCodes(recovery_codes && recovery_codes.length ? recovery_codes : null);       // set together with the user, so the codes screen shows first
    setUser(account);
  }, []);
  const acknowledgeRecoveryCodes = useCallback(() => setRecoveryCodes(null), []);
  const logout = useCallback(async () => {
    try { await authRequest("/api/auth/logout", {}); } finally { resetPreferencesCache(); setRecoveryCodes(null); setUser(null); }
  }, []);
  const value = useMemo(() => ({ user, loading, login, register, recoveryCodes, acknowledgeRecoveryCodes, logout, refresh }),
    [user, loading, login, register, recoveryCodes, acknowledgeRecoveryCodes, logout, refresh]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
