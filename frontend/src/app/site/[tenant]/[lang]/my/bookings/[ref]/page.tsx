import { Suspense } from "react";

import { BookingDetail } from "@/components/site/booking-detail";
import { getDictionary } from "@/lib/i18n";

export default function BookingPage({ params }: PageProps<"/site/[tenant]/[lang]/my/bookings/[ref]">) {
  return (
    <Suspense>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; ref: string }> }) {
  const { lang, ref } = await params;
  return <BookingDetail reference={ref} lang={lang} t={getDictionary(lang)} />;
}
