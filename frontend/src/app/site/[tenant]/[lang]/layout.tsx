import { notFound } from "next/navigation";
import { Suspense } from "react";

import { LanguageSwitcher } from "@/components/language-switcher";
import { getCompany } from "@/lib/company";
import { isLocale } from "@/lib/i18n/config";

export default function SiteLayout({ children, params }: LayoutProps<"/site/[tenant]/[lang]">) {
  return (
    <Suspense fallback={<div className="p-8 text-zinc-500">…</div>}>
      <SiteShell params={params}>{children}</SiteShell>
    </Suspense>
  );
}

async function SiteShell({
  params,
  children,
}: {
  params: Promise<{ tenant: string; lang: string }>;
  children: React.ReactNode;
}) {
  const { tenant, lang } = await params;
  if (!isLocale(lang)) notFound();
  const company = await getCompany(tenant);
  if (!company) notFound();

  return (
    <div lang={lang} className="flex min-h-full flex-1 flex-col">
      <header className="flex items-center justify-between border-b px-6 py-4">
        <a href={`/${lang}`} className="text-lg font-semibold">
          {company.name}
        </a>
        <LanguageSwitcher current={lang} />
      </header>
      <main className="flex flex-1 flex-col items-center justify-center p-6">{children}</main>
      <footer className="border-t px-6 py-4 text-sm text-zinc-500">
        {[company.phone, company.email].filter(Boolean).join(" · ")}
      </footer>
    </div>
  );
}
