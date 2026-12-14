"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { LanguageSwitcher } from "@/components/language-switcher";
import { Gate, NotificationBell } from "@/components/admin/shell";
import { AdminProvider, DRIVER_ROLES, useAdmin } from "@/lib/admin/context";
import { isLocale, type Locale } from "@/lib/i18n/config";

export function DriverApp({ children }: { children: React.ReactNode }) {
  return (
    <AdminProvider roles={DRIVER_ROLES} storageKey="driver.company">
      <Gate loginTitle={(t) => t.driver.loginTitle} noAccess={(t) => t.driver.noAccess} shell={DriverShell}>
        {children}
      </Gate>
    </AdminProvider>
  );
}

const TABS = [
  { path: "", key: "trips", icon: "🚗" },
  { path: "/leave", key: "leave", icon: "🗓️" },
  { path: "/payslips", key: "payslips", icon: "🧾" },
  { path: "/profile", key: "profile", icon: "👤" },
] as const;

function DriverShell({ children }: { children: React.ReactNode }) {
  const { t, lang, company, memberships, selectCompany, href } = useAdmin();
  const pathname = usePathname();
  const rest = pathname.replace(/^\/driver/, "").replace(new RegExp(`^/${lang}`), "");
  const active = (path: string) => (path === "" ? rest === "" || rest.startsWith("/trips") : rest.startsWith(path));

  return (
    <div lang={lang} className="flex min-h-full flex-1 flex-col bg-zinc-50">
      <header className="sticky top-0 z-10 border-b border-zinc-200 bg-white print:hidden">
        <div className="mx-auto flex max-w-lg items-center justify-between gap-2 px-4 py-3">
          <div className="min-w-0">
            <p className="truncate font-semibold">{company?.company_name}</p>
            {memberships.length > 1 && (
              <button type="button" className="text-xs text-zinc-500 underline" onClick={() => selectCompany(null)}>
                ⇄
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <NotificationBell />
            <LanguageSwitcher current={(isLocale(lang) ? lang : "en") as Locale} path={rest} />
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-lg flex-1 px-4 pb-24 pt-4 print:max-w-none print:p-0">{children}</main>
      <nav className="fixed inset-x-0 bottom-0 z-10 border-t print:hidden border-zinc-200 bg-white pb-[env(safe-area-inset-bottom)]">
        <div className="mx-auto grid max-w-lg grid-cols-4">
          {TABS.map((tab) => (
            <Link
              key={tab.key}
              href={href(tab.path)}
              className={`flex flex-col items-center gap-0.5 py-2.5 text-xs font-medium ${active(tab.path) ? "text-zinc-900" : "text-zinc-400"}`}
            >
              <span className="text-lg" aria-hidden>
                {tab.icon}
              </span>
              {t.driver.nav[tab.key]}
            </Link>
          ))}
        </div>
      </nav>
    </div>
  );
}
