import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { SiteFooter, SiteHeader, WhatsAppButton } from "@/components/site/site-chrome";
import { getDictionary } from "@/lib/i18n";
import { isLocale } from "@/lib/i18n/config";
import { getSite } from "@/lib/server/site";
import { brandStyle, pick } from "@/lib/site-theme";

export async function generateMetadata({ params }: LayoutProps<"/site/[tenant]/[lang]">): Promise<Metadata> {
  const { tenant, lang } = await params;
  const site = await getSite(tenant);
  if (!site) return {};
  return {
    title: { default: site.company.name, template: `%s · ${site.company.name}` },
    description: pick(site, "meta_description", lang) || pick(site, "hero_subtitle", lang) || undefined,
    icons: site.logo_url ? { icon: site.logo_url } : undefined,
  };
}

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
  const site = await getSite(tenant);
  if (!site) notFound();
  const t = getDictionary(lang);

  return (
    <div lang={lang} style={brandStyle(site.brand_color)} className="flex min-h-full flex-1 flex-col bg-white">
      <SiteHeader site={site} lang={lang} t={t} />
      <main className="flex flex-1 flex-col">{children}</main>
      <SiteFooter site={site} lang={lang} t={t} />
      <WhatsAppButton site={site} t={t} />
    </div>
  );
}
