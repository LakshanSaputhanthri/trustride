import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ForgotPasswordForm } from "@/components/site/account-forms";
import { PageContainer } from "@/components/site/page-container";
import { safeNext } from "@/lib/safe-next";
import { getDictionary } from "@/lib/i18n";
import { getSite } from "@/lib/server/site";

export const metadata = { robots: { index: false, follow: false } };

export default function ForgotPassword({ params, searchParams }: PageProps<"/site/[tenant]/[lang]/forgot-password">) {
  return (
    <PageContainer>
      <Suspense>
        <Content params={params} searchParams={searchParams} />
      </Suspense>
    </PageContainer>
  );
}

async function Content({
  params,
  searchParams,
}: {
  params: Promise<{ tenant: string; lang: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { tenant, lang } = await params;
  const site = await getSite(tenant);
  if (!site) notFound();
  const t = getDictionary(lang);
  const q = await searchParams;
  return <ForgotPasswordForm lang={lang} t={t} next={safeNext(q.next, lang)} />;
}
