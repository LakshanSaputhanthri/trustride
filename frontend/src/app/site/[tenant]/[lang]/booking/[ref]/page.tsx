import { Suspense } from "react";

import { BookingDetail } from "@/components/site/booking-detail";
import { PageContainer } from "@/components/site/page-container";
import { getDictionary } from "@/lib/i18n";

// Private page: keep it (and its key) out of search engines.
export const metadata = { robots: { index: false, follow: false } };

/** A booking, opened with its private link (?key=...). Customers don't log in. */
export default function GuestBookingPage({ params, searchParams }: PageProps<"/site/[tenant]/[lang]/booking/[ref]">) {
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
  params: Promise<{ lang: string; ref: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { lang, ref } = await params;
  const key = (await searchParams).key;
  return <BookingDetail reference={ref} lang={lang} t={getDictionary(lang)} guestKey={typeof key === "string" ? key : ""} />;
}
