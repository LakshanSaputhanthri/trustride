"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LanguageSwitcher } from "@/components/language-switcher";
import { PasswordLoginForm } from "@/components/password-login-form";
import { AdminProvider, useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { fill } from "@/lib/i18n";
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
        <PasswordLoginForm t={t.auth} locale={lang} onSuccess={onLoggedIn} />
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

type NavKey = keyof ReturnType<typeof useAdmin>["t"]["admin"]["nav"];
type NavItem = { path: string; key: NavKey; icon: keyof typeof ICONS; adminOnly?: boolean };
type NavGroup = { key: keyof ReturnType<typeof useAdmin>["t"]["admin"]["navGroups"] | null; items: NavItem[] };

const NAV: NavGroup[] = [
  { key: null, items: [{ path: "", key: "dashboard", icon: "home" }] },
  {
    key: "operations",
    items: [
      { path: "/bookings", key: "bookings", icon: "calendar" },
      { path: "/drivers", key: "drivers", icon: "user" },
    ],
  },
  {
    key: "fleet",
    items: [
      { path: "/fleet/vehicles", key: "vehicles", icon: "car" },
      { path: "/fleet/documents", key: "documents", icon: "doc" },
      { path: "/fleet/partners", key: "partners", icon: "users" },
    ],
  },
  {
    key: "website",
    items: [
      { path: "/website", key: "website", icon: "globe" },
      { path: "/reviews", key: "reviews", icon: "star" },
      { path: "/settings/bookings", key: "bookingSettings", icon: "cog" },
    ],
  },
  {
    key: "team",
    items: [
      { path: "/attendance", key: "attendance", icon: "clock" },
      { path: "/payroll", key: "payroll", icon: "cash", adminOnly: true },
      { path: "/payslips", key: "payslips", icon: "receipt" },
    ],
  },
  {
    key: "business",
    items: [
      { path: "/payouts", key: "payouts", icon: "wallet", adminOnly: true },
      { path: "/reports", key: "reports", icon: "chart", adminOnly: true },
      { path: "/billing", key: "billing", icon: "card", adminOnly: true },
    ],
  },
];

// Outline icons (24×24, stroke), drawn inline so no icon package is needed.
const ICONS = {
  home: "M3 10.5 12 3l9 7.5M5 9v11h5v-6h4v6h5V9",
  calendar: "M7 3v3m10-3v3M4 8h16M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 9a7 7 0 0 1 14 0",
  users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-6 9a6 6 0 0 1 12 0m1-9a3 3 0 1 0 0-6m2 15h3a5 5 0 0 0-4-4.9",
  car: "M5 16h14M6.5 16.5v2M17.5 16.5v2M3 13l2-5.5A2 2 0 0 1 6.9 6h10.2a2 2 0 0 1 1.9 1.5L21 13v3H3v-3Zm0 0h18M7 13.01h.01M17 13.01h.01",
  doc: "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8l-5-5Zm0 0v5h5M9 13h6M9 17h6",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0 0c2.5-2.5 3.5-5.5 3.5-9S14.5 5.5 12 3m0 18c-2.5-2.5-3.5-5.5-3.5-9S9.5 5.5 12 3M3.5 9h17M3.5 15h17",
  star: "m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9L12 3Z",
  cog: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm7.4-3a7.4 7.4 0 0 0-.1-1.3l2-1.6-2-3.4-2.4 1a7.5 7.5 0 0 0-2.2-1.3L14.3 3h-4l-.4 2.4a7.5 7.5 0 0 0-2.2 1.3l-2.4-1-2 3.4 2 1.6a7.4 7.4 0 0 0 0 2.6l-2 1.6 2 3.4 2.4-1a7.5 7.5 0 0 0 2.2 1.3l.4 2.4h4l.4-2.4a7.5 7.5 0 0 0 2.2-1.3l2.4 1 2-3.4-2-1.6c.1-.4.1-.9.1-1.3Z",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v4l3 2",
  cash: "M3 7h18v10H3V7Zm9 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM6 10v.01M18 14v.01",
  receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2V3Zm3 5h6m-6 4h6m-6 4h3",
  chart: "M4 20V4m0 16h16M8 16v-4m4 4V8m4 8v-6",
  card: "M3 6h18v12H3V6Zm0 4h18M7 15h3",
  wallet: "M4 7h15a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a2 2 0 0 1 2-2h11v3M16 13.5h.01",
  menu: "M4 6h16M4 12h16M4 18h16",
  close: "M6 6l12 12M18 6 6 18",
} as const;

function Icon({ name, className = "h-5 w-5" }: { name: keyof typeof ICONS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>
      <path d={ICONS[name]} />
    </svg>
  );
}

const POLL_MS = 60_000;

/** Number of customer bookings made since this browser last opened Bookings.
 * Opening Bookings resets it; it refreshes every minute and when the tab regains focus. */
function useNewBookings(onBookings: boolean, off: boolean) {
  const { request, company } = useAdmin();
  const [count, setCount] = useState(0);
  const storeKey = `trustride:bookings-seen:${company?.company_slug}`;

  useEffect(() => {
    if (off || !company) return;
    let cancelled = false;
    const seen = () => {
      const value = new Date().toISOString();
      localStorage.setItem(storeKey, value);
      return value;
    };
    async function check() {
      if (onBookings) {
        seen();
        if (!cancelled) setCount(0);
        return;
      }
      const since = localStorage.getItem(storeKey) ?? seen();
      try {
        const res = await request<{ count: number }>(`/bookings/new_count/?since=${encodeURIComponent(since)}`);
        if (!cancelled) setCount(res.count);
      } catch {
        // Keep the last count; the next poll tries again.
      }
    }
    void check();
    const timer = setInterval(() => void check(), POLL_MS);
    const onFocus = () => void check();
    window.addEventListener("focus", onFocus);
    return () => {
      cancelled = true;
      clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [onBookings, off, company, request, storeKey]);

  return onBookings ? 0 : count;
}

function Shell({ children }: { children: React.ReactNode }) {
  const { t, lang, company, memberships, selectCompany, logout, me, href, isAdmin } = useAdmin();
  const pathname = usePathname();
  // The visible URL is /<lang>/...; the internal one is /admin/<lang>/...
  const rest = pathname.replace(/^\/admin/, "").replace(new RegExp(`^/${lang}`), "") || "";
  // A suspended company can only reach Billing, to pay what it owes.
  const suspended = !!company?.suspended;
  const blocked = suspended && !rest.startsWith("/billing");
  const router = useRouter();
  useEffect(() => {
    if (blocked) router.replace(href("/billing"));
  }, [blocked, router, href]);

  // On small screens the sidebar slides in over the page; any link in it closes it.
  const [menuOpen, setMenuOpen] = useState(false);
  const newBookings = useNewBookings(rest.startsWith("/bookings"), suspended);

  const groups = NAV.map((g) => ({
    ...g,
    items: g.items.filter((item) => (suspended ? item.key === "billing" : isAdmin || !item.adminOnly)),
  })).filter((g) => g.items.length > 0);

  const sidebar = (
    <div className="flex h-full flex-col" onClick={(e) => (e.target as HTMLElement).closest("a") && setMenuOpen(false)}>
      <div className="flex items-center gap-3 border-b border-zinc-800 px-5 py-4">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white">
          {(company?.company_name || "T").slice(0, 1).toUpperCase()}
        </span>
        <div className="min-w-0">
          <p className="truncate font-semibold text-white">{company?.company_name}</p>
          <p className="truncate text-xs text-zinc-400">{company?.role}</p>
        </div>
        <button
          type="button"
          onClick={() => setMenuOpen(false)}
          className="ml-auto rounded-md p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white lg:hidden"
          aria-label={t.admin.closeMenu}
        >
          <Icon name="close" />
        </button>
      </div>
      <nav className="flex-1 overflow-y-auto px-3 py-4 text-sm">
        {groups.map((g) => (
          <div key={g.key ?? "top"} className="mb-4">
            {g.key && (
              <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                {t.admin.navGroups[g.key]}
              </p>
            )}
            <ul className="flex flex-col gap-0.5">
              {g.items.map((item) => {
                const active = item.path === "" ? rest === "" : rest.startsWith(item.path);
                return (
                  <li key={item.key}>
                    <Link
                      href={href(item.path)}
                      aria-current={active ? "page" : undefined}
                      className={`flex items-center gap-3 rounded-lg px-3 py-2 transition-colors ${
                        active ? "bg-blue-600 text-white" : "text-zinc-300 hover:bg-zinc-800 hover:text-white"
                      }`}
                    >
                      <Icon name={item.icon} />
                      <span className="flex-1">{t.admin.nav[item.key]}</span>
                      {item.key === "bookings" && newBookings > 0 && (
                        <span
                          className="min-w-5 rounded-full bg-red-500 px-1.5 text-center text-xs font-semibold leading-5 text-white"
                          aria-label={fill(t.admin.newBookings, { n: newBookings })}
                          title={fill(t.admin.newBookings, { n: newBookings })}
                        >
                          {newBookings > 99 ? "99+" : newBookings}
                        </span>
                      )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
      <div className="border-t border-zinc-800 p-3 text-sm">
        <Link
          href={href("/account")}
          className={`flex items-center gap-3 rounded-lg px-3 py-2 ${
            rest.startsWith("/account") ? "bg-zinc-800 text-white" : "text-zinc-300 hover:bg-zinc-800 hover:text-white"
          }`}
        >
          <Icon name="user" />
          <span className="min-w-0">
            <span className="block truncate">{me?.full_name || me?.email || me?.phone}</span>
            <span className="block truncate text-xs text-zinc-500">{t.auth.myAccount}</span>
          </span>
        </Link>
        {memberships.length > 1 && (
          <button
            type="button"
            onClick={() => selectCompany(null)}
            className="mt-1 w-full rounded-lg px-3 py-2 text-left text-zinc-300 hover:bg-zinc-800 hover:text-white"
          >
            {t.admin.switchCompany}
          </button>
        )}
        <button
          type="button"
          onClick={() => void logout()}
          className="mt-1 w-full rounded-lg px-3 py-2 text-left text-zinc-300 hover:bg-zinc-800 hover:text-white"
        >
          {t.common.logout}
        </button>
      </div>
    </div>
  );

  return (
    <div lang={lang} className="flex min-h-full flex-1 bg-zinc-50">
      {/* Desktop: fixed sidebar. Mobile: slide-in panel with a backdrop. */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 bg-zinc-900 lg:block print:hidden">{sidebar}</aside>
      {menuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden print:hidden">
          <button type="button" className="absolute inset-0 bg-black/40" onClick={() => setMenuOpen(false)} aria-label={t.admin.closeMenu} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-zinc-900 shadow-xl">{sidebar}</aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64 print:pl-0">
        <header className="sticky top-0 z-20 border-b border-zinc-200 bg-white/90 backdrop-blur print:hidden">
          <div className="flex items-center gap-3 px-4 py-3 sm:px-6">
            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              className="rounded-md p-1.5 text-zinc-700 hover:bg-zinc-100 lg:hidden"
              aria-label={t.admin.openMenu}
            >
              <Icon name="menu" />
            </button>
            <span className="truncate font-semibold lg:hidden">{company?.company_name}</span>
            <div className="ml-auto flex items-center gap-3 text-sm">
              {!suspended && <NotificationBell />}
              <LanguageSwitcher current={(isLocale(lang) ? lang : "en") as Locale} path={rest} />
            </div>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">{blocked ? <Loading /> : children}</main>
      </div>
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
