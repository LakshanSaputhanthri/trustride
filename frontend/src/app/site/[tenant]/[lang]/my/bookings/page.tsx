import { Suspense } from "react";

import { PageContainer } from "@/components/site/page-container";

import { MyBookings } from "@/components/site/my-bookings";
import { getDictionary } from "@/lib/i18n";

export default function MyBookingsPage({ params }: PageProps<"/site/[tenant]/[lang]/my/bookings">) {
  return (
    <PageContainer>
      <Suspense>
        <Content params={params} />
      </Suspense>
    </PageContainer>
  );
}

async function Content({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const t = getDictionary(lang);
  return (
    <div className="flex w-full max-w-3xl flex-col gap-5">
      <h1 className="text-2xl font-semibold">{t.site.myBookings}</h1>
      <MyBookings lang={lang} t={t} />
    </div>
  );
}
