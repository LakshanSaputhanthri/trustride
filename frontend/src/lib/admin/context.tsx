"use client";

import { useParams } from "next/navigation";
import { createContext, useCallback, useContext, useMemo, useRef } from "react";

import { api, ApiError, type AuthResponse, type Membership } from "@/lib/api";
import { getDictionary, type Dictionary } from "@/lib/i18n";
import { clearSession, parseSession, saveSession, setStored, useStored } from "@/lib/session";

const AREA = "admin";
const COMPANY_KEY = "admin.company";
const OFFICE_ROLES = new Set(["owner", "manager", "staff"]);

type RequestOptions = Omit<Parameters<typeof api>[1] & object, "token" | "tenant" | "locale">;

type AdminContextValue = {
  lang: string;
  t: Dictionary;
  auth: AuthResponse | null;
  memberships: Membership[];
  company: Membership | null;
  isAdmin: boolean;
  selectCompany: (slug: string | null) => void;
  logout: () => void;
  request: <T>(path: string, opts?: RequestOptions) => Promise<T>;
  openFile: (url: string) => Promise<void>;
  href: (path: string) => string;
};

const AdminContext = createContext<AdminContextValue | null>(null);

export function useAdmin() {
  const ctx = useContext(AdminContext);
  if (!ctx) throw new Error("useAdmin must be used inside <AdminProvider>");
  return ctx;
}

export function AdminProvider({ children }: { children: React.ReactNode }) {
  const { lang = "en" } = useParams<{ lang: string }>();
  const t = getDictionary(lang);
  const rawSession = useStored(`session.${AREA}`);
  const auth = useMemo(() => parseSession(rawSession), [rawSession]);
  const selectedSlug = useStored(COMPANY_KEY);
  const refreshing = useRef<Promise<string> | null>(null);

  const memberships = useMemo(
    () => (auth?.user.memberships ?? []).filter((m) => OFFICE_ROLES.has(m.role)),
    [auth],
  );
  const company =
    memberships.find((m) => m.company_slug === selectedSlug) ??
    (memberships.length === 1 ? memberships[0] : null);

  const logout = useCallback(() => {
    clearSession(AREA);
    setStored(COMPANY_KEY, null);
  }, []);

  const selectCompany = useCallback((slug: string | null) => setStored(COMPANY_KEY, slug), []);

  /** Exchange the refresh token for a new access token (one refresh at a time). */
  const refreshAccess = useCallback(async (): Promise<string> => {
    if (!refreshing.current) {
      const current = auth;
      refreshing.current = (async () => {
        if (!current) throw new ApiError(401, {});
        const res = await api<{ access: string; refresh?: string }>("/auth/refresh/", {
          body: { refresh: current.refresh },
        });
        saveSession(AREA, { ...current, access: res.access, refresh: res.refresh ?? current.refresh });
        return res.access;
      })().finally(() => {
        refreshing.current = null;
      });
    }
    return refreshing.current;
  }, [auth]);

  const request = useCallback(
    async <T,>(path: string, opts: RequestOptions = {}): Promise<T> => {
      const base = { ...opts, tenant: company?.company_slug, locale: lang };
      try {
        return await api<T>(path, { ...base, token: auth?.access });
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 401 || !auth) throw err;
        let token: string;
        try {
          token = await refreshAccess();
        } catch {
          logout();
          throw err;
        }
        return api<T>(path, { ...base, token });
      }
    },
    [auth, company?.company_slug, lang, refreshAccess, logout],
  );

  /** Private files need the auth header, so fetch them and open as a blob. */
  const openFile = useCallback(
    async (url: string) => {
      const win = window.open("", "_blank");
      const go = (token?: string) =>
        fetch(url, {
          headers: {
            Authorization: `Bearer ${token ?? auth?.access}`,
            "X-Tenant": company?.company_slug ?? "",
          },
        });
      let res = await go();
      if (res.status === 401) res = await go(await refreshAccess());
      if (!res.ok) {
        win?.close();
        throw new ApiError(res.status, {});
      }
      const blobUrl = URL.createObjectURL(await res.blob());
      if (win) win.location.href = blobUrl;
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    },
    [auth?.access, company?.company_slug, refreshAccess],
  );

  const value: AdminContextValue = {
    lang,
    t,
    auth,
    memberships,
    company,
    isAdmin: company?.role === "owner" || company?.role === "manager",
    selectCompany,
    logout,
    request,
    openFile,
    href: (path: string) => `/${lang}${path}`,
  };

  return <AdminContext.Provider value={value}>{children}</AdminContext.Provider>;
}
