import { connection } from "next/server";
import { Suspense } from "react";

import { BookingDetail } from "@/components/site/booking-detail";
import { PageContainer } from "@/components/site/page-container";
import { getDictionary } from "@/lib/i18n";

export const metadata = { robots: { index: false, follow: false } };

/** A logged-in customer's booking. */
export default function MyBookingPage({ params }: PageProps<"/site/[tenant]/[lang]/my/bookings/[ref]">) {
  return (
    <PageContainer>
      <Suspense>
        <Content params={params} />
      </Suspense>
    </PageContainer>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; ref: string }> }) {
  await connection(); // per-customer page: always render at request time
  const { lang, ref } = await params;
  return <BookingDetail reference={ref} lang={lang} t={getDictionary(lang)} />;
}
