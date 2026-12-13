import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PortalLogin } from "@/components/portal-login";
import { getCompany } from "@/lib/company";
import { fill, getDictionary } from "@/lib/i18n";

export default function SiteLogin({ params, searchParams }: PageProps<"/site/[tenant]/[lang]/login">) {
  return (
    <Suspense>
      <Login params={params} searchParams={searchParams} />
    </Suspense>
  );
}

async function Login({
  params,
  searchParams,
}: {
  params: Promise<{ tenant: string; lang: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { tenant, lang } = await params;
  const raw = (await searchParams).next;
  // Only allow same-site paths, never an external URL.
  const next = typeof raw === "string" && raw.startsWith("/") && !raw.startsWith("//") ? raw : `/${lang}/my/bookings`;
  const company = await getCompany(tenant);
  if (!company) notFound();
  const t = getDictionary(lang);
  return (
    <PortalLogin
      title={fill(t.site.loginTitle, { company: company.name })}
      t={t.auth}
      locale={lang}
      portal="site"
      next={next}
    />
  );
}
