import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PortalLogin } from "@/components/portal-login";
import { getCompany } from "@/lib/company";
import { fill, getDictionary } from "@/lib/i18n";

export default function SiteLogin({ params }: PageProps<"/site/[tenant]/[lang]/login">) {
  return (
    <Suspense>
      <Login params={params} />
    </Suspense>
  );
}

async function Login({ params }: { params: Promise<{ tenant: string; lang: string }> }) {
  const { tenant, lang } = await params;
  const company = await getCompany(tenant);
  if (!company) notFound();
  const t = getDictionary(lang);
  return (
    <PortalLogin
      title={fill(t.site.loginTitle, { company: company.name })}
      t={t.auth}
      locale={lang}
      portal="site"
      area={tenant}
      tenant={tenant}
    />
  );
}
