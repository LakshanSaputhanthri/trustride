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
import { getDictionary } from "@/lib/i18n";
import { getReviews, getSite, getVehicles } from "@/lib/server/site";

export default function SiteHome({ params }: PageProps<"/site/[tenant]/[lang]">) {
  return (
    <Suspense>
      <Home params={params} />
    </Suspense>
  );
}

async function Home({ params }: { params: Promise<{ tenant: string; lang: string }> }) {
  const { tenant, lang } = await params;
  const [site, vehicles, reviews] = await Promise.all([getSite(tenant), getVehicles(tenant), getReviews(tenant)]);
  if (!site) notFound();
  const t = getDictionary(lang);
  const props = { site, lang, t };
  return (
    <>
      <Hero {...props} />
      <VehiclesSection vehicles={vehicles} lang={lang} t={t} />
      <HighlightsSection {...props} />
      <ReviewsSection reviews={reviews} t={t} />
      <AboutSection {...props} />
      <FaqSection {...props} />
      <ContactSection {...props} />
    </>
  );
}
