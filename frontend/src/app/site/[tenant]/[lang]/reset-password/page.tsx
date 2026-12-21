import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ResetPasswordForm } from "@/components/site/account-forms";
import { PageContainer } from "@/components/site/page-container";
import { getDictionary } from "@/lib/i18n";
import { getSite } from "@/lib/server/site";

export const metadata = { robots: { index: false, follow: false } };

export default function ResetPassword({ params, searchParams }: PageProps<"/site/[tenant]/[lang]/reset-password">) {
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
  const str = (v: unknown) => (typeof v === "string" ? v : "");
  return <ResetPasswordForm lang={lang} t={t} uid={str(q.uid)} token={str(q.token)} />;
}
