import { notFound } from "next/navigation";
import { Suspense } from "react";

import {
  AboutSection,
  ContactSection,
  FaqSection,
  Hero,
  HighlightsSection,
  ReviewsSection,
  VehiclesSection,
} from "@/components/site/home-sections";
import { localInputToIso } from "@/lib/format";
import { getDictionary } from "@/lib/i18n";
import { getReviews, getSite, getVehicles } from "@/lib/server/site";

export default function SiteHome({ params, searchParams }: PageProps<"/site/[tenant]/[lang]">) {
  return (
    <Suspense>
      <Home params={params} searchParams={searchParams} />
    </Suspense>
  );
}

const LOCAL_DT = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/;

async function Home({
  params,
  searchParams,
}: {
  params: Promise<{ tenant: string; lang: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { tenant, lang } = await params;
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  // Dates come from the search form as Sri Lanka local time ("2026-12-24T09:00").
  const search = {
    start: LOCAL_DT.test(one("start")) ? one("start") : "",
    end: LOCAL_DT.test(one("end")) ? one("end") : "",
    driver: ["0", "1"].includes(one("driver")) ? one("driver") : "",
  };
  const dated = Boolean(search.start && search.end && search.end > search.start);
  const vehiclesFor = getVehicles(tenant, {
    start: dated ? localInputToIso(search.start) : undefined,
    end: dated ? localInputToIso(search.end) : undefined,
    driver: search.driver || undefined,
  }).catch(() => getVehicles(tenant));
  const [site, vehicles, reviews] = await Promise.all([getSite(tenant), vehiclesFor, getReviews(tenant)]);
  if (!site) notFound();
  const t = getDictionary(lang);
  const props = { site, lang, t };
  return (
    <>
      <Hero {...props} />
      <VehiclesSection vehicles={vehicles} lang={lang} t={t} search={search} dated={dated} />
      <HighlightsSection {...props} />
      <ReviewsSection reviews={reviews} t={t} />
      <AboutSection {...props} />
      <FaqSection {...props} />
      <ContactSection {...props} />
    </>
  );
}
