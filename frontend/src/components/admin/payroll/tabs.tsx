"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAdmin } from "@/lib/admin/context";

const TABS = [
  { path: "/payroll", key: "runs" },
  { path: "/payroll/people", key: "people" },
  { path: "/payroll/settings", key: "settings" },
] as const;

export function PayrollTabs() {
  const { t, href } = useAdmin();
  const pathname = usePathname();
  const isActive = (path: string) =>
    path === "/payroll" ? !/\/payroll\/(people|settings)/.test(pathname) : pathname.includes(path);
  return (
    <div className="mb-4 flex gap-1 border-b border-zinc-200 text-sm">
      {TABS.map((tab) => (
        <Link
          key={tab.key}
          href={href(tab.path)}
          className={`-mb-px border-b-2 px-3 py-2 ${isActive(tab.path) ? "border-zinc-900 font-medium" : "border-transparent text-zinc-500"}`}
        >
          {t.payroll.tabs[tab.key]}
        </Link>
      ))}
    </div>
  );
}
