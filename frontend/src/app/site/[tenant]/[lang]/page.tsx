import { Suspense } from "react";

import { VehicleCard } from "@/components/site/vehicle-card";
import { getDictionary } from "@/lib/i18n";
import { getVehicles } from "@/lib/server/site";

export default function SiteHome({ params }: PageProps<"/site/[tenant]/[lang]">) {
  return (
    <Suspense>
      <Home params={params} />
    </Suspense>
  );
}

async function Home({ params }: { params: Promise<{ tenant: string; lang: string }> }) {
  const { tenant, lang } = await params;
  const t = getDictionary(lang);
  const vehicles = await getVehicles(tenant);
  return (
    <div className="flex w-full flex-col gap-10">
      <section className="py-8 text-center">
        <h1 className="mx-auto max-w-xl text-3xl font-semibold">{t.site.hero}</h1>
      </section>
      <section id="vehicles" className="flex flex-col gap-4">
        <h2 className="text-xl font-semibold">{t.site.ourVehicles}</h2>
        {vehicles.length === 0 ? (
          <p className="text-zinc-500">{t.site.noVehicles}</p>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {vehicles.map((v) => (
              <VehicleCard key={v.id} v={v} lang={lang} t={t} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
