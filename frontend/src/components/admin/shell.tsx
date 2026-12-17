"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LanguageSwitcher } from "@/components/language-switcher";
import { OtpLoginForm } from "@/components/otp-login-form";
import { AdminProvider, useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { isLocale, type Locale } from "@/lib/i18n/config";

import { Badge, Button, Loading } from "./ui";

export function AdminApp({ children }: { children: React.ReactNode }) {
  return (
    <AdminProvider>
      <Gate loginTitle={(t) => t.admin.loginTitle} shell={Shell}>
        {children}
      </Gate>
    </AdminProvider>
  );
}

/** Login → company choice → the portal's shell. Shared by the admin and driver portals. */
export function Gate({
  children,
  loginTitle,
  noAccess = (t) => t.admin.noCompany,
  shell: PortalShell,
}: {
  children: React.ReactNode;
  loginTitle: (t: ReturnType<typeof useAdmin>["t"]) => string;
  noAccess?: (t: ReturnType<typeof useAdmin>["t"]) => string;
  shell: React.ComponentType<{ children: React.ReactNode }>;
}) {
  const { auth, memberships, company, t, lang, logout, onLoggedIn } = useAdmin();
  if (auth.status === "loading") return <Loading />;

  if (auth.status === "anonymous") {
    return (
      <Centered lang={lang}>
        <h1 className="text-2xl font-semibold">{loginTitle(t)}</h1>
        <OtpLoginForm t={t.auth} locale={lang} portal="staff" onSuccess={onLoggedIn} />
      </Centered>
    );
  }
  if (memberships.length === 0) {
    return (
      <Centered lang={lang}>
        <p className="text-zinc-600">{noAccess(t)}</p>
        <Button tone="secondary" onClick={() => void logout()}>
          {t.common.logout}
        </Button>
      </Centered>
    );
  }
  if (!company) return <CompanyPicker />;
  return <PortalShell>{children}</PortalShell>;
}

function Centered({ children, lang }: { children: React.ReactNode; lang: string }) {
  return (
    <div className="flex min-h-full flex-1 flex-col">
      <div className="flex justify-end p-4">
        <LanguageSwitcher current={(isLocale(lang) ? lang : "en") as Locale} />
      </div>
      <main className="flex flex-1 flex-col items-center justify-center gap-6 p-6">{children}</main>
    </div>
  );
}

function CompanyPicker() {
  const { memberships, selectCompany, t, lang } = useAdmin();
  return (
    <Centered lang={lang}>
      <h1 className="text-2xl font-semibold">{t.admin.selectCompany}</h1>
      <ul className="flex w-full max-w-sm flex-col gap-2">
        {memberships.map((m) => (
          <li key={m.company_slug}>
            <button
              type="button"
              onClick={() => selectCompany(m.company_slug)}
              className="flex w-full items-center justify-between rounded-lg border border-zinc-300 px-4 py-3 text-left hover:bg-zinc-50"
            >
              <span className="font-medium">{m.company_name}</span>
              <span className="flex items-center gap-2 text-sm text-zinc-500">
                {m.suspended && <Badge tone="red">{t.admin.suspended}</Badge>}
                {m.role}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Centered>
  );
}

const NAV = [
  { path: "", key: "dashboard" },
  { path: "/bookings", key: "bookings" },
  { path: "/fleet/vehicles", key: "vehicles" },
  { path: "/drivers", key: "drivers" },
  { path: "/fleet/documents", key: "documents" },
  { path: "/fleet/partners", key: "partners" },
  { path: "/settings/bookings", key: "bookingSettings" },
  { path: "/website", key: "website" },
  { path: "/reviews", key: "reviews" },
  { path: "/reports", key: "reports", adminOnly: true },
  { path: "/payroll", key: "payroll", adminOnly: true },
  { path: "/attendance", key: "attendance" },
  { path: "/payslips", key: "payslips" },
  { path: "/billing", key: "billing", adminOnly: true },
] as const;

function Shell({ children }: { children: React.ReactNode }) {
  const { t, lang, company, memberships, selectCompany, logout, me, href, isAdmin } = useAdmin();
  const pathname = usePathname();
  // The visible URL is /<lang>/...; the internal one is /admin/<lang>/...
  const current = pathname.replace(/^\/admin/, "").replace(new RegExp(`^/${lang}`), "") || "";
  const rest = current;
  // A suspended company can only reach Billing, to pay what it owes.
  const suspended = !!company?.suspended;
  const blocked = suspended && !rest.startsWith("/billing");
  const router = useRouter();
  useEffect(() => {
    if (blocked) router.replace(href("/billing"));
  }, [blocked, router, href]);

  return (
    <div lang={lang} className="flex min-h-full flex-1 flex-col bg-zinc-50">
      <header className="border-b border-zinc-200 bg-white print:hidden">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-semibold">{company?.company_name}</span>
          <nav className="flex flex-wrap gap-1 text-sm">
            {NAV.filter((item) => (suspended ? item.key === "billing" : isAdmin || !("adminOnly" in item))).map((item) => {
              const active = item.path === "" ? rest === "" : rest.startsWith(item.path);
              return (
                <Link
                  key={item.key}
                  href={href(item.path)}
                  className={`rounded-md px-3 py-1.5 ${active ? "bg-zinc-900 text-white" : "text-zinc-700 hover:bg-zinc-100"}`}
                >
                  {t.admin.nav[item.key]}
                </Link>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            {!suspended && <NotificationBell />}
            <LanguageSwitcher current={(isLocale(lang) ? lang : "en") as Locale} path={rest} />
            {memberships.length > 1 && (
              <Button tone="ghost" onClick={() => selectCompany(null)}>
                {t.admin.switchCompany}
              </Button>
            )}
            <span className="hidden text-zinc-500 sm:inline">{me?.full_name || me?.phone}</span>
            <Button tone="ghost" onClick={() => void logout()}>
              {t.common.logout}
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">{blocked ? <Loading /> : children}</main>
    </div>
  );
}

type NotificationItem = {
  id: number;
  level: "info" | "warning" | "danger";
  title: string;
  body: string;
  link: string;
  read_at: string | null;
  created_at: string;
};

export function NotificationBell() {
  const { t, request, href, lang } = useAdmin();
  const [open, setOpen] = useState(false);
  const count = useResource<{ count: number }>("/notifications/unread_count/");
  const list = useResource<Page<NotificationItem>>(open ? "/notifications/" : null);

  async function markAll() {
    await request("/notifications/read_all/", { method: "POST" });
    count.reload();
    list.reload();
  }

  async function markRead(n: NotificationItem) {
    if (!n.read_at) {
      await request(`/notifications/${n.id}/read/`, { method: "POST" });
      count.reload();
    }
    setOpen(false);
  }

  const unread = count.data?.count ?? 0;
  return (
    <div className="relative">
      <Button tone="ghost" onClick={() => setOpen((o) => !o)} aria-label={t.admin.notifications}>
        🔔 {unread > 0 && <Badge tone="red">{unread}</Badge>}
      </Button>
      {open && (
        <div className="absolute right-0 z-20 mt-2 w-80 rounded-xl border border-zinc-200 bg-white p-2 shadow-lg">
          <div className="flex items-center justify-between px-2 py-1">
            <span className="text-sm font-semibold">{t.admin.notifications}</span>
            {unread > 0 && (
              <button type="button" className="text-xs underline" onClick={() => void markAll()}>
                {t.admin.markAllRead}
              </button>
            )}
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {list.data?.results.length === 0 && <li className="px-2 py-3 text-sm text-zinc-500">{t.admin.noNotifications}</li>}
            {list.data?.results.map((n) => (
              <li key={n.id}>
                <Link
                  href={n.link ? href(n.link) : "#"}
                  onClick={() => void markRead(n)}
                  className={`block rounded-lg px-2 py-2 text-sm hover:bg-zinc-50 ${n.read_at ? "text-zinc-500" : ""}`}
                >
                  <span className="flex items-center gap-2 font-medium">
                    {n.level === "danger" ? "🔴" : n.level === "warning" ? "🟠" : "🔵"} {n.title}
                  </span>
                  <span className="block text-xs text-zinc-500">{formatDate(n.created_at, lang)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
