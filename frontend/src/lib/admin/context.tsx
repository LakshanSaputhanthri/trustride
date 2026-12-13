"use client";

import { useParams } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { ApiError, type Me, type Membership } from "@/lib/api";
import { bff, bffLink } from "@/lib/bff";
import { getDictionary, type Dictionary } from "@/lib/i18n";
import { setStored, useStored } from "@/lib/session";

export const OFFICE_ROLES = ["owner", "manager", "staff"];
export const DRIVER_ROLES = ["driver"];

type RequestOptions = Omit<Parameters<typeof bff>[1] & object, "tenant" | "locale">;
type AuthState = { status: "loading" } | { status: "anonymous" } | { status: "ok"; me: Me };

type AdminContextValue = {
  lang: string;
  t: Dictionary;
  auth: AuthState;
  me: Me | null;
  memberships: Membership[];
  company: Membership | null;
  isAdmin: boolean;
  onLoggedIn: (me: Me) => void;
  selectCompany: (slug: string | null) => void;
  logout: () => Promise<void>;
  request: <T>(path: string, opts?: RequestOptions) => Promise<T>;
  openFile: (apiUrl: string) => void;
  href: (path: string) => string;
};

const AdminContext = createContext<AdminContextValue | null>(null);

export function useAdmin() {
  const ctx = useContext(AdminContext);
  if (!ctx) throw new Error("useAdmin must be used inside <AdminProvider>");
  return ctx;
}

/** Session and company context for a portal. `roles` decides which of the user's
 * memberships count (office roles for the admin portal, driver for the driver portal). */
export function AdminProvider({
  children,
  roles = OFFICE_ROLES,
  storageKey = "admin.company",
}: {
  children: React.ReactNode;
  roles?: string[];
  storageKey?: string;
}) {
  const { lang = "en" } = useParams<{ lang: string }>();
  const t = getDictionary(lang);
  const [auth, setAuth] = useState<AuthState>({ status: "loading" });
  const selectedSlug = useStored(storageKey);

  // Who is logged in? (The session itself is an httpOnly cookie.)
  useEffect(() => {
    let cancelled = false;
    bff<Me>("/auth/me/").then(
      (me) => !cancelled && setAuth({ status: "ok", me }),
      () => !cancelled && setAuth({ status: "anonymous" }),
    );
    return () => {
      cancelled = true;
    };
  }, []);

  const me = auth.status === "ok" ? auth.me : null;
  const roleKey = roles.join(",");
  const memberships = useMemo(() => (me?.memberships ?? []).filter((m) => roleKey.split(",").includes(m.role)), [me, roleKey]);
  const company =
    memberships.find((m) => m.company_slug === selectedSlug) ?? (memberships.length === 1 ? memberships[0] : null);
  const tenant = company?.company_slug ?? null;

  const logout = useCallback(async () => {
    await bff("/auth/logout/", { method: "POST" }).catch(() => {});
    setStored(storageKey, null);
    setAuth({ status: "anonymous" });
  }, [storageKey]);

  const request = useCallback(
    async <T,>(path: string, opts: RequestOptions = {}): Promise<T> => {
      try {
        return await bff<T>(path, { ...opts, tenant, locale: lang });
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) setAuth({ status: "anonymous" });
        throw err;
      }
    },
    [tenant, lang],
  );

  const value: AdminContextValue = {
    lang,
    t,
    auth,
    me,
    memberships,
    company,
    isAdmin: company?.role === "owner" || company?.role === "manager",
    onLoggedIn: (user: Me) => setAuth({ status: "ok", me: user }),
    selectCompany: (slug) => setStored(storageKey, slug),
    logout,
    request,
    // Private files are served through /bff, which adds the auth cookie.
    openFile: (apiUrl: string) => window.open(bffLink(apiUrl, tenant), "_blank", "noopener"),
    href: (path: string) => `/${lang}${path}`,
  };

  return <AdminContext.Provider value={value}>{children}</AdminContext.Provider>;
}
