import { notFound } from "next/navigation";
import { Suspense } from "react";

import { LanguageSwitcher } from "@/components/language-switcher";
import { PortalLogin } from "@/components/portal-login";
import { getDictionary } from "@/lib/i18n";
import { isLocale } from "@/lib/i18n/config";

export default function Page({ params }: PageProps<"/driver/[lang]">) {
  return (
    <Suspense>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = getDictionary(lang);
  return (
    <div lang={lang} className="flex min-h-full flex-1 flex-col">
      <header className="flex items-center justify-between border-b px-6 py-4">
        <span className="text-lg font-semibold">{t.driver.title}</span>
        <LanguageSwitcher current={lang} />
      </header>
      <main className="flex flex-1 flex-col items-center justify-center gap-3 p-6">
        <PortalLogin title={t.driver.loginTitle} t={t.auth} locale={lang} portal="staff" area="driver" />
        <p className="text-sm text-zinc-500">{t.driver.welcome}</p>
      </main>
    </div>
  );
}
